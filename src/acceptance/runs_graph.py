"""One run's whole graph, from task text to tests (#486).

`Runs.graph` returns a `RunGraph`: every piece of task text, claim, obligation,
defect and test the run holds, the links between them, and the output of each
step that turned one kind of node into the next. The Graph tab (#487, #488)
draws it, and `acceptance run <id> --graph --json` prints the same model.

Every link is a stored field, never inferred:

- task text to claim: `Claim.unit_id` (unit classification);
- claim to obligation: `Obligation.claims`, on the run's final obligations;
- obligation to defect: `Defect.obligation_id` (defect enumeration);
- defect to test: a `PairVerdict` whose `kills` is true (the execution tier
  and the pair judgement).

Statuses are read from what the run stored, never recomputed: an obligation's
from its coverage status, evidence class and required evidence; a defect's from
its verdicts and unjudged pairs, by the rule the Obligation screen uses.

Like every reader in `acceptance.runs`, this writes nothing.
"""

from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from acceptance.call_subjects import SubjectKind, subjects_of
from acceptance.defects.pair_mapping import JEV_STAGE as JEV_CALLS
from acceptance.evidence.discovery import TestDiscoveryResult
from acceptance.requirement.ledger import obligation_fingerprint
from acceptance.review_state import (
    Claim,
    ClaimSet,
    DefectSet,
    MandateUnit,
    Obligation,
    PairVerdict,
    RequiredEvidence,
    UncitedClaim,
    UnjudgedPair,
)
from acceptance.run_record import RunRecord
from acceptance.runs import (
    DefectState,
    _all_obligations,
    _questions_about,
    defect_state,
    read_calls,
    read_stage_output,
    run_status,
)
from acceptance.stage_outputs import (
    DefectEnumerationOutput,
    DefectTrace,
    ExecutionTierOutput,
    LinkingOutput,
    OpenQuestionOutput,
    SynthesisOutput,
)

# How long a short label may be before it is cut at a word.
LABEL_LENGTH = 60

UNIT_STAGE = "unit classification"
SYNTHESIS_STAGE = "synthesis"
LINKING_STAGE = "obligation linking"
ENUMERATION_STAGE = "defect enumeration"
DISCOVERY_STAGE = "test discovery"
EXECUTION_STAGE = "execution tier"
PAIR_STAGE = "defect-to-test pair mapping"


class GraphNodeKind(str, Enum):
    TASK_TEXT = "task_text"
    CLAIM = "claim"
    OBLIGATION = "obligation"
    DEFECT = "defect"
    TEST = "test"


class ObligationStatus(str, Enum):
    SUPPORTED = "supported"
    WEAK_EVIDENCE = "weak_evidence"
    NOT_ADDRESSED = "not_addressed"
    NEEDS_PERSON = "needs_person_or_undecided"


class DefectStatus(str, Enum):
    CAUGHT = "caught"
    SURVIVES = "survives"
    NOT_JUDGED = "not_judged"


_DEFECT_STATUS = {
    DefectState.KILLED: DefectStatus.CAUGHT,
    DefectState.SURVIVED: DefectStatus.SURVIVES,
    # The graph reads no mutation attempts, so it never meets this state; mapped
    # so a trace that does carry one cannot fail here (#524).
    DefectState.IN_CODE: DefectStatus.SURVIVES,
    DefectState.UNKNOWN: DefectStatus.NOT_JUDGED,
}


class GraphNode(BaseModel):
    """One node. `id` is unique in the graph (`<kind>:<stored id>`); `ref` is
    the id the run stored it under."""

    id: str
    kind: GraphNodeKind
    ref: str
    # Content-based and short; `text` is the whole of it, never cut.
    label: str
    text: str
    # The step whose saved output the node was read from.
    stage: str
    line: int | None = None
    heading: str | None = None
    status: ObligationStatus | DefectStatus | None = None
    # The stored fields the status was read from, as stored.
    status_from: dict[str, str | None] = Field(default_factory=dict)
    # An obligation's unresolved open questions, by id.
    open_questions: list[str] = Field(default_factory=list)
    # A test joined to a defect it catches that the execution tier also set aside.
    set_aside_reason: str | None = None
    # A defect or test: the model calls that judged a pair it is in, by their
    # number in `calls.jsonl` (from 1, as the Call screen numbers them), fewest
    # pairs per call first. A test's are the pairs with a defect it catches; a
    # caught defect's the pairs with a test that catches it; any other defect's
    # every pair it was judged in. Empty when no judging call names the pair,
    # as for a catch the sandboxed test runs made, which is no model call.
    calls: list[int] = Field(default_factory=list)


class GraphEdge(BaseModel):
    """A link between two nodes, and the stored field it was read from."""

    source: str
    target: str
    field: str
    stage: str


class UnitDecisionView(BaseModel):
    """One piece of task text and the decision about it: feeds a claim, or not."""

    unit_id: str
    node_id: str
    decision: str
    reason: str
    decided: bool
    heading: str | None = None
    line: int


class DraftObligation(BaseModel):
    """One obligation as synthesis wrote it, and the obligation it became."""

    id: str
    description: str
    claims: list[str] = Field(default_factory=list)
    # The linked obligation's id. None when it was absorbed and no merge
    # decision names the obligation it was absorbed into.
    became: str | None = None
    absorbed: bool = False


class LinkedObligation(BaseModel):
    """One obligation after linking, and the drafts it came from."""

    id: str
    description: str
    claims: list[str] = Field(default_factory=list)
    from_drafts: list[str] = Field(default_factory=list)
    merged: bool = False


class MergeDecisionView(BaseModel):
    """One stored merge decision, its fingerprints matched back to drafts. A
    side no draft matches is None (a decision carried from another run)."""

    left: str | None = None
    right: str | None = None
    same_requirement: bool


class ClaimsToObligations(BaseModel):
    drafts: list[DraftObligation] = Field(default_factory=list)
    linked: list[LinkedObligation] = Field(default_factory=list)
    merge_decisions: list[MergeDecisionView] = Field(default_factory=list)
    uncited: list[UncitedClaim] = Field(default_factory=list)
    # Obligations open-question judgment added, after linking.
    from_open_questions: list[str] = Field(default_factory=list)


class PairCatchView(BaseModel):
    """One defect-test pair a stored verdict says the test catches."""

    defect_id: str
    test_id: str
    reason: str = ""
    # The verdict's `EvidenceTier` by name, lower case with hyphens: `static`
    # for a prediction made by reading, `defect-killed` for a catch the
    # sandboxed test runs observed.
    tier: str
    # The step whose saved output holds the verdict.
    stage: str
    # The model calls that judged this pair, numbered as `GraphNode.calls` is.
    calls: list[int] = Field(default_factory=list)


class DefectsToTests(BaseModel):
    """The verdicts between defects and tests (#488): every pair judged to
    catch, and how many pairs were judged or left unjudged in all.

    Only the catches are listed one by one. A pair judged not to catch has no
    line on the graph, so listing them would draw nothing; they are counted.
    """

    judged: int = 0
    catching: int = 0
    unjudged: int = 0
    catches: list[PairCatchView] = Field(default_factory=list)


class GraphSteps(BaseModel):
    """Each step's own output between two kinds of node, for the viewer to
    unhide (#488). None where the run saved no output for that step."""

    task_text_to_claims: list[UnitDecisionView] | None = None
    claims_to_obligations: ClaimsToObligations | None = None
    # A `check` run that saved pair judgement or execution tier output.
    defects_to_tests: DefectsToTests | None = None


class TestGroupKind(str, Enum):
    __test__ = False  # not a pytest test class

    JUDGED_CATCHES_NONE = "judged_catches_none"
    SET_ASIDE = "set_aside"
    NEVER_JUDGED = "never_judged"


class GroupedTest(BaseModel):
    """One test that catches no defect, in the group it was placed in."""

    test_id: str
    name: str
    # Set aside: the stored reason, its outcome kind, and what happened.
    reason: str | None = None
    kind: str | None = None
    error_type: str | None = None
    detail: str | None = None
    # Judged but catches nothing: how many verdicts it has.
    defects_judged: int = 0
    # Never judged: why. With `cause_scope` "test", `causes` holds the stored
    # causes of this test's unjudged pairs and how many pairs each. With "run",
    # `run_cause` holds one cause read from the run as a whole, because the run
    # formed no pair with this test. `reasons` is the cause in words: the
    # distinct stored reasons, or the run-level sentence.
    cause_scope: Literal["test", "run"] | None = None
    causes: dict[str, int] = Field(default_factory=dict)
    run_cause: str | None = None
    reasons: list[str] = Field(default_factory=list)


class TestGroup(BaseModel):
    __test__ = False  # not a pytest test class

    kind: TestGroupKind
    # The step whose output the group's list comes from.
    stage: str
    tests: list[GroupedTest] = Field(default_factory=list)


class GraphTests(BaseModel):
    """Every test discovery found: `joined` of them are test nodes joined to a
    defect they catch, and each of the rest is in exactly one group."""

    __test__ = False  # not a pytest test class

    discovery_saved: bool = False
    found: int = 0
    joined: int = 0
    groups: list[TestGroup] = Field(default_factory=list)


class RunGraph(BaseModel):
    """`acceptance run <id> --graph --json`, and `GET /api/runs/<id>/graph`."""

    run_id: str
    command: str
    status: str
    # Where the final obligations were read from: `review.json` or a step.
    obligations_from: str | None = None
    nodes: list[GraphNode] = Field(default_factory=list)
    edges: list[GraphEdge] = Field(default_factory=list)
    steps: GraphSteps = Field(default_factory=GraphSteps)
    # None for a `decompose` run, which judges no test.
    tests: GraphTests | None = None


# ---------------------------------------------------------------------------
# Labels and ids.
# ---------------------------------------------------------------------------


def node_id(kind: GraphNodeKind, ref: str) -> str:
    return f"{kind.value}:{ref}"


def short_label(text: str, length: int = LABEL_LENGTH) -> str:
    """The start of `text`, on one line, cut at a word with an ellipsis."""
    flat = " ".join(text.split())
    if len(flat) <= length:
        return flat
    cut = flat[:length].rsplit(" ", 1)[0] or flat[:length]
    return cut.rstrip(" ,;:.") + "…"


def name_of_test(test_id: str) -> str:
    """A test's name: its pytest node id without the file."""
    return test_id.split("::", 1)[1] if "::" in test_id else test_id


# ---------------------------------------------------------------------------
# Statuses.
# ---------------------------------------------------------------------------

_WEAK_CLASSES = frozenset({"partially_supported", "nominally_supported", "unsupported"})
_UNDECIDED_CLASSES = frozenset({"indeterminate", "requires_other_evidence"})
_UNDECIDED_COVERAGE = frozenset({"unclear", "requires_non_code_evidence"})


def obligation_status(
    obligation: Obligation, open_questions: list[str]
) -> tuple[ObligationStatus, dict[str, str | None]]:
    """An obligation's status, read from what the run stored about it.

    The first rule that applies wins, worst first, so a shortfall is never
    hidden behind an undecided axis:

    1. not addressed: coverage status `not_addressed`;
    2. weak evidence: coverage status `partially_addressed`, or, when tests are
       required, evidence class partially, nominally or un-supported;
    3. needs a person or undecided: required evidence `neither`; coverage status
       `unclear` or `requires_non_code_evidence`; evidence class `indeterminate`
       or `requires_other_evidence`; an unresolved open question about its text;
       or no coverage status stored at all;
    4. supported: anything else.

    Two readings here are the owner's decision of 2026-12-11, on #486:

    - "Required evidence that is not code and tests" means `neither` only. A
      `code_only` obligation, such as every scope exclusion, is not dashed for
      that reason: its code evidence is judged like any other.
    - An obligation "is an open question" when an unresolved open question is
      about its text, by the rule the Obligation screen already uses
      (`runs._questions_about`: the question's task text overlaps a claim the
      obligation cites or a source span of its own). No stored field marks an
      obligation as an open question.
    """
    coverage = obligation.coverage_status
    evidence = obligation.evidence_class
    required = obligation.required_evidence
    basis: dict[str, str | None] = {
        "coverage_status": coverage,
        "evidence_class": evidence,
        "required_evidence": required.value,
    }
    if open_questions:
        basis["open_questions"] = ", ".join(open_questions)
    tests_owed = required.requires_tests
    if coverage == "not_addressed":
        return ObligationStatus.NOT_ADDRESSED, basis
    if coverage == "partially_addressed" or (tests_owed and evidence in _WEAK_CLASSES):
        return ObligationStatus.WEAK_EVIDENCE, basis
    if (
        required is RequiredEvidence.NEITHER
        or coverage in _UNDECIDED_COVERAGE
        or (tests_owed and evidence in _UNDECIDED_CLASSES)
        or open_questions
        or coverage is None
    ):
        return ObligationStatus.NEEDS_PERSON, basis
    return ObligationStatus.SUPPORTED, basis


# ---------------------------------------------------------------------------
# The steps between two kinds of node.
# ---------------------------------------------------------------------------


def _claim_ids(obligation: Obligation) -> list[str]:
    return [reference.id for reference in obligation.claims]


def _claims_to_obligations(
    synthesis: SynthesisOutput,
    linking: LinkingOutput | None,
    questions: OpenQuestionOutput | None,
) -> ClaimsToObligations:
    """Synthesis's drafts, linking's obligations, and which became which.

    A merge decision names two obligations by content fingerprint, not by id,
    so each side is matched back to the draft with that fingerprint. Linking
    keeps the earliest member of a merged group under its own id and absorbs
    the rest (`linking.py::_merged_obligations`): a draft whose id survives
    became itself, and an absorbed draft became the earliest surviving draft it
    was decided to be the same requirement as.
    """
    drafts = list(synthesis.obligations)
    order = {draft.id: i for i, draft in enumerate(drafts)}
    by_fingerprint = {obligation_fingerprint(draft): draft.id for draft in drafts}
    linked = list(linking.obligations) if linking is not None else []
    kept = {obligation.id for obligation in linked}
    decisions = list(linking.merge_decisions) if linking is not None else []

    same: dict[str, set[str]] = {}
    views = []
    for decision in decisions:
        left = by_fingerprint.get(decision.left)
        right = by_fingerprint.get(decision.right)
        views.append(
            MergeDecisionView(left=left, right=right, same_requirement=decision.same_requirement)
        )
        if decision.same_requirement and left is not None and right is not None:
            same.setdefault(left, set()).add(right)
            same.setdefault(right, set()).add(left)

    def became(draft_id: str) -> str | None:
        if linking is None:
            return None
        if draft_id in kept:
            return draft_id
        survivors = [other for other in same.get(draft_id, ()) if other in kept]
        return min(survivors, key=lambda other: order[other]) if survivors else None

    draft_views = [
        DraftObligation(
            id=draft.id,
            description=draft.description,
            claims=_claim_ids(draft),
            became=became(draft.id),
            absorbed=linking is not None and draft.id not in kept,
        )
        for draft in drafts
    ]
    linked_views = []
    for obligation in linked:
        sources = [d.id for d in draft_views if d.became == obligation.id]
        linked_views.append(
            LinkedObligation(
                id=obligation.id,
                description=obligation.description,
                claims=_claim_ids(obligation),
                from_drafts=sources,
                merged=len(sources) > 1,
            )
        )
    return ClaimsToObligations(
        drafts=draft_views,
        linked=linked_views,
        merge_decisions=views,
        uncited=list(synthesis.uncited),
        from_open_questions=[o.id for o in questions.obligations] if questions else [],
    )


# ---------------------------------------------------------------------------
# Tests that catch no defect.
# ---------------------------------------------------------------------------

NO_DEFECT_ENUMERATED = "no_defect_enumerated"
NO_PAIR_FORMED = "no_pair_formed"
PAIR_JUDGEMENT_NOT_SAVED = "pair_judgement_not_saved"

_RUN_CAUSES = {
    NO_DEFECT_ENUMERATED: "No defect was enumerated, so no pair was formed.",
    NO_PAIR_FORMED: "The run formed no pair with this test.",
    PAIR_JUDGEMENT_NOT_SAVED: "This run saved no pair judgement output.",
}


def _run_cause(defect_count: int, pairs_saved: bool) -> str:
    """Why a test with no verdict and no unjudged pair was never judged.

    Nothing stored names a cause for such a test: the run formed no pair with
    it. The owner's decision of 2026-12-11, on #486, is that it still goes in
    the "never judged" group, with a cause read from the run as a whole and
    marked as run-level (`cause_scope` "run") so the viewer can say so:

    - no pair judgement output saved (a run that failed, or is still going);
    - no defect enumerated, so no pair was formed (seen in 5 real check runs);
    - otherwise, no pair formed with this test.
    """
    if not pairs_saved:
        return PAIR_JUDGEMENT_NOT_SAVED
    if defect_count == 0:
        return NO_DEFECT_ENUMERATED
    return NO_PAIR_FORMED


def _test_groups(
    found: list[str],
    killers: set[str],
    verdicts: list[PairVerdict],
    unjudged: list[UnjudgedPair],
    executed: ExecutionTierOutput | None,
    run_cause: str,
) -> list[TestGroup]:
    """Each discovered test that catches no defect, placed in one group.

    The order of placement is the owner's decision of 2026-12-11, on #486:
    joined to a defect it catches, then set aside, then judged but catching
    nothing, then never judged. The groups are not exclusive in the stored
    data: the static pair judgement is given every discovered test, set-aside
    ones included, so a set-aside test can carry verdicts and even catches. A
    set-aside test a verdict credits with a catch is joined (and its node
    carries the set-aside reason); one whose verdicts catch nothing is set aside.
    """
    set_aside = {s.test_id: s for s in (executed.set_aside if executed else [])}
    judged: dict[str, int] = {}
    for verdict in verdicts:
        judged[verdict.test_id] = judged.get(verdict.test_id, 0) + 1
    unjudged_by_test: dict[str, list[UnjudgedPair]] = {}
    for pair in unjudged:
        unjudged_by_test.setdefault(pair.test_id, []).append(pair)

    judged_none = TestGroup(kind=TestGroupKind.JUDGED_CATCHES_NONE, stage=PAIR_STAGE)
    aside = TestGroup(kind=TestGroupKind.SET_ASIDE, stage=EXECUTION_STAGE)
    never = TestGroup(kind=TestGroupKind.NEVER_JUDGED, stage=PAIR_STAGE)
    for test_id in dict.fromkeys(found):
        if test_id in killers:
            continue
        name = name_of_test(test_id)
        if test_id in set_aside:
            s = set_aside[test_id]
            aside.tests.append(
                GroupedTest(
                    test_id=test_id,
                    name=name,
                    reason=s.reason,
                    kind=s.kind.value,
                    error_type=s.error_type,
                    detail=s.detail,
                    defects_judged=judged.get(test_id, 0),
                )
            )
        elif test_id in judged:
            judged_none.tests.append(
                GroupedTest(test_id=test_id, name=name, defects_judged=judged[test_id])
            )
        elif test_id in unjudged_by_test:
            pairs = unjudged_by_test[test_id]
            causes: dict[str, int] = {}
            for pair in pairs:
                causes[pair.cause.value] = causes.get(pair.cause.value, 0) + 1
            never.tests.append(
                GroupedTest(
                    test_id=test_id,
                    name=name,
                    causes=causes,
                    cause_scope="test",
                    reasons=list(dict.fromkeys(pair.reason for pair in pairs)),
                )
            )
        else:
            never.tests.append(
                GroupedTest(
                    test_id=test_id,
                    name=name,
                    cause_scope="run",
                    run_cause=run_cause,
                    reasons=[_RUN_CAUSES[run_cause]],
                )
            )
    return [judged_none, aside, never]


# ---------------------------------------------------------------------------
# The graph.
# ---------------------------------------------------------------------------


def _unit_node(unit: MandateUnit) -> GraphNode:
    return GraphNode(
        id=node_id(GraphNodeKind.TASK_TEXT, unit.id),
        kind=GraphNodeKind.TASK_TEXT,
        ref=unit.id,
        label=short_label(unit.span.text),
        text=unit.span.text,
        stage=UNIT_STAGE,
        line=unit.line,
        heading=unit.heading,
    )


def _claim_node(claim: Claim) -> GraphNode:
    return GraphNode(
        id=node_id(GraphNodeKind.CLAIM, claim.id),
        kind=GraphNodeKind.CLAIM,
        ref=claim.id,
        label=short_label(claim.text),
        text=claim.text,
        stage=UNIT_STAGE,
        line=claim.line,
    )


def _judging_calls(calls: list[dict[str, Any]]) -> list[tuple[int, set[str], set[str], int]]:
    """Each call that judged defect-test pairs: its number, the defects and
    tests it names, and how many items it names.

    The pair-mapping label also covers the embedding call that ranks pairs and
    names every defect and test, so only a completion under it (a call with
    `controls`) counts, beside every Jev pair judgement.
    """
    found = []
    for index, call in enumerate(calls):
        stage = call.get("stage")
        if not (stage == JEV_CALLS or (stage == PAIR_STAGE and "controls" in call)):
            continue
        subjects = subjects_of(call)
        if subjects is None:
            continue
        defects = set(subjects.ids(SubjectKind.DEFECT))
        tests = set(subjects.ids(SubjectKind.TEST))
        if defects and tests:
            found.append((index + 1, defects, tests, len(subjects.items)))
    return found


def _calls_matching(judging: list[tuple[int, set[str], set[str], int]], match: Any) -> list[int]:
    """The numbers of the judging calls `match` accepts, fewest items first."""
    chosen = [(size, number) for number, ds, ts, size in judging if match(ds, ts)]
    return [number for _size, number in sorted(chosen)]


def _defects_to_tests(
    stage_of: list[tuple[PairVerdict, str]],
    unjudged: list[UnjudgedPair],
    judging: list[tuple[int, set[str], set[str], int]],
) -> DefectsToTests:
    """Every pair judged to catch, once per pair, first verdict first.

    The execution tier's verdicts come before the pair judgement's in
    `stage_of`, so where both say a pair catches, the observed catch is the one
    listed.
    """
    catches: dict[tuple[str, str], PairCatchView] = {}
    for verdict, stage in stage_of:
        key = (verdict.defect_id, verdict.test_id)
        if not verdict.kills or key in catches:
            continue
        catches[key] = PairCatchView(
            defect_id=verdict.defect_id,
            test_id=verdict.test_id,
            reason=verdict.reason,
            tier=verdict.tier.name.lower().replace("_", "-"),
            stage=stage,
            calls=_calls_matching(
                judging, lambda ds, ts, d=verdict.defect_id, t=verdict.test_id: d in ds and t in ts
            ),
        )
    return DefectsToTests(
        judged=len(stage_of),
        catching=sum(1 for verdict, _ in stage_of if verdict.kills),
        unjudged=len(unjudged),
        catches=list(catches.values()),
    )


def _attach_judging_calls(
    nodes: dict[str, GraphNode],
    edges: dict[tuple[str, str], GraphEdge],
    judging: list[tuple[int, set[str], set[str], int]],
) -> None:
    """Set `GraphNode.calls` on every defect and test node."""
    catches: dict[str, set[str]] = {}
    caught_by: dict[str, set[str]] = {}
    for edge in edges.values():
        if edge.field != "PairVerdict.kills":
            continue
        defect, test = nodes[edge.source].ref, nodes[edge.target].ref
        catches.setdefault(test, set()).add(defect)
        caught_by.setdefault(defect, set()).add(test)

    def numbers(match: Any) -> list[int]:
        return _calls_matching(judging, match)

    for node in nodes.values():
        if node.kind is GraphNodeKind.TEST:
            mine = catches.get(node.ref, set())
            node.calls = numbers(lambda ds, ts, n=node, m=mine: n.ref in ts and bool(ds & m))
        elif node.kind is GraphNodeKind.DEFECT:
            killers = caught_by.get(node.ref)
            if killers:
                node.calls = numbers(lambda ds, ts, n=node, k=killers: n.ref in ds and bool(ts & k))
            else:
                node.calls = numbers(lambda ds, ts, n=node: n.ref in ds)


def build(directory: Path, record: RunRecord) -> RunGraph:
    """The graph of the run in `directory`, read from its saved outputs alone."""
    check = record.command == "check"
    graph = RunGraph(run_id=record.run_id, command=record.command, status=run_status(record)[0])
    nodes: dict[str, GraphNode] = {}
    edges: dict[tuple[str, str], GraphEdge] = {}

    def add_edge(source: str, target: str, field: str, stage: str) -> None:
        if source in nodes and target in nodes and (source, target) not in edges:
            edges[(source, target)] = GraphEdge(
                source=source, target=target, field=field, stage=stage
            )

    # Task text and claims.
    claim_set = read_stage_output(directory, UNIT_STAGE)
    claims: dict[str, Claim] = {}
    if isinstance(claim_set, ClaimSet):
        for unit in claim_set.units:
            node = _unit_node(unit)
            nodes[node.id] = node
        for claim in claim_set.claims:
            node = _claim_node(claim)
            nodes[node.id] = node
            claims[claim.id] = claim
            add_edge(
                node_id(GraphNodeKind.TASK_TEXT, claim.unit_id),
                node.id,
                "Claim.unit_id",
                UNIT_STAGE,
            )
        graph.steps.task_text_to_claims = [
            UnitDecisionView(
                unit_id=unit.id,
                node_id=node_id(GraphNodeKind.TASK_TEXT, unit.id),
                decision=unit.decision.value,
                reason=unit.reason,
                decided=unit.decided,
                heading=unit.heading,
                line=unit.line,
            )
            for unit in claim_set.units
        ]

    # Obligations, and the steps between claims and obligations.
    synthesis = read_stage_output(directory, SYNTHESIS_STAGE)
    linking = read_stage_output(directory, LINKING_STAGE)
    questions = read_stage_output(directory, "open-question judgment")
    if isinstance(synthesis, SynthesisOutput):
        graph.steps.claims_to_obligations = _claims_to_obligations(
            synthesis,
            linking if isinstance(linking, LinkingOutput) else None,
            questions if isinstance(questions, OpenQuestionOutput) else None,
        )
    obligations, graph.obligations_from = _all_obligations(directory)
    for obligation in obligations:
        node = GraphNode(
            id=node_id(GraphNodeKind.OBLIGATION, obligation.id),
            kind=GraphNodeKind.OBLIGATION,
            ref=obligation.id,
            label=obligation.id,
            text=obligation.description,
            stage=graph.obligations_from or SYNTHESIS_STAGE,
        )
        if check:
            cited = [claims[i] for i in _claim_ids(obligation) if i in claims]
            open_ids = [
                q.id for q in _questions_about(directory, obligation, cited) if not q.resolved
            ]
            node.status, node.status_from = obligation_status(obligation, open_ids)
            node.open_questions = open_ids
        nodes[node.id] = node
        for claim_id in _claim_ids(obligation):
            add_edge(
                node_id(GraphNodeKind.CLAIM, claim_id),
                node.id,
                "Obligation.claims",
                graph.obligations_from or SYNTHESIS_STAGE,
            )

    if not check:
        graph.nodes = list(nodes.values())
        graph.edges = list(edges.values())
        return graph

    # Defects.
    enumeration = read_stage_output(directory, ENUMERATION_STAGE)
    defect_sets: list[DefectSet] = (
        list(enumeration.defect_sets) if isinstance(enumeration, DefectEnumerationOutput) else []
    )
    executed = read_stage_output(directory, EXECUTION_STAGE)
    executed = executed if isinstance(executed, ExecutionTierOutput) else None
    judged = read_stage_output(directory, PAIR_STAGE)
    stage_of: list[tuple[PairVerdict, str]] = [
        (v, EXECUTION_STAGE) for v in (executed.verdicts if executed else [])
    ]
    unjudged: list[UnjudgedPair] = []
    if judged is not None:
        stage_of += [(v, PAIR_STAGE) for v in judged.verdicts]
        unjudged = list(judged.unjudged)
    verdicts = [v for v, _ in stage_of]
    by_defect: dict[str, list[PairVerdict]] = {}
    for verdict in verdicts:
        by_defect.setdefault(verdict.defect_id, []).append(verdict)
    unjudged_by_defect: dict[str, list[UnjudgedPair]] = {}
    for pair in unjudged:
        unjudged_by_defect.setdefault(pair.defect_id, []).append(pair)

    for defect_set in defect_sets:
        for defect in defect_set.defects:
            trace = DefectTrace(
                defect=defect,
                verdicts=by_defect.get(defect.id, []),
                unjudged=unjudged_by_defect.get(defect.id, []),
            )
            state = defect_state(trace)
            node = GraphNode(
                id=node_id(GraphNodeKind.DEFECT, defect.id),
                kind=GraphNodeKind.DEFECT,
                ref=defect.id,
                label=short_label(defect.description),
                text=defect.description,
                stage=ENUMERATION_STAGE,
                status=_DEFECT_STATUS[state],
                status_from={
                    "verdicts": str(len(trace.verdicts)),
                    "catching": str(sum(1 for v in trace.verdicts if v.kills)),
                    "unjudged": str(len(trace.unjudged)),
                },
            )
            nodes[node.id] = node
            add_edge(
                node_id(GraphNodeKind.OBLIGATION, defect.obligation_id),
                node.id,
                "Defect.obligation_id",
                ENUMERATION_STAGE,
            )

    # Tests joined to a defect they catch.
    set_aside = {s.test_id: s for s in (executed.set_aside if executed else [])}
    killers: set[str] = set()
    for verdict, stage in stage_of:
        if not verdict.kills:
            continue
        killers.add(verdict.test_id)
        test = node_id(GraphNodeKind.TEST, verdict.test_id)
        if test not in nodes:
            aside = set_aside.get(verdict.test_id)
            nodes[test] = GraphNode(
                id=test,
                kind=GraphNodeKind.TEST,
                ref=verdict.test_id,
                label=name_of_test(verdict.test_id),
                text=verdict.test_id,
                stage=stage,
                set_aside_reason=aside.reason if aside is not None else None,
            )
        add_edge(node_id(GraphNodeKind.DEFECT, verdict.defect_id), test, "PairVerdict.kills", stage)

    judging = _judging_calls(read_calls(directory))
    _attach_judging_calls(nodes, edges, judging)
    if judged is not None or executed is not None:
        graph.steps.defects_to_tests = _defects_to_tests(stage_of, unjudged, judging)

    # Every test discovery found.
    discovery = read_stage_output(directory, DISCOVERY_STAGE)
    found = (
        [t.test_id for t in discovery.tests] if isinstance(discovery, TestDiscoveryResult) else []
    )
    run_cause = _run_cause(
        sum(len(s.defects) for s in defect_sets), judged is not None or bool(stage_of)
    )
    graph.tests = GraphTests(
        discovery_saved=isinstance(discovery, TestDiscoveryResult),
        found=len(dict.fromkeys(found)),
        joined=sum(1 for t in dict.fromkeys(found) if t in killers),
        groups=_test_groups(found, killers, verdicts, unjudged, executed, run_cause),
    )
    graph.nodes = list(nodes.values())
    graph.edges = list(edges.values())
    return graph


__all__ = [
    "ClaimsToObligations",
    "DefectStatus",
    "DefectsToTests",
    "DraftObligation",
    "GraphEdge",
    "GraphNode",
    "GraphNodeKind",
    "GraphSteps",
    "GraphTests",
    "GroupedTest",
    "LinkedObligation",
    "MergeDecisionView",
    "ObligationStatus",
    "PairCatchView",
    "RunGraph",
    "TestGroup",
    "TestGroupKind",
    "UnitDecisionView",
    "build",
    "obligation_status",
    "short_label",
]
