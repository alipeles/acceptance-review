"""Two runs side by side: what changed in the obligations, the ratings, the
time and the spend (#464).

Part of the read layer: `Runs.compare` and `Runs.compare_choices` in
`acceptance.runs` call the two functions at the bottom, and every surface goes
through those. `acceptance run <id> --compare <other> --json` prints
`RunComparison` exactly as dumped, and the viewer's Compare screen is drawn
from the same structure, so the screen shows nothing the CLI cannot.

Everything here is read from the two run directories and nothing is written.
Stored values are shown as stored: a rating, a coverage status, a disposition
or a cause is the string the run saved.

**Which run is first.** The one that started earlier, whichever was named on
the command line, so the later run is always the one whose calls are broken
down into replayed, reused and asked again.

**How obligations are matched** (the owner's answer to #464, item 2). In order,
each obligation is matched at most once:

1. the same id in both runs;
2. otherwise the same description, under a different id;
3. otherwise the same non-empty set of cited claims, compared by each claim's
   text, so a claim renumbered by a line added above it is still the same
   claim. A renamed obligation that cites the same claims is therefore
   reworded, not one removed and one added.

What is left is removed (first run only) or added (second run only). A split
or a merge shows as removals and additions, since no pairing of a split is
more right than another.

**When the variance sentence is said** (item 3). Only when every counted input
matches: task digest, base, head, model (with any per-step model or reasoning
override), embedding model, seed, temperature, tests per batch, stop after
kills, link distance and tool version. Mode and the run continued are shown
and not counted. Otherwise the headline names the inputs that differ.
"""

from __future__ import annotations

import json
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, Field

from acceptance.coverage.classify import ImplementationCoverage
from acceptance.review_state import ClaimSet, Obligation
from acceptance.run_record import RunRecord
from acceptance.runs import (
    CallLink,
    RunNotFound,
    _all_obligations,
    _call_record,
    _derived_support,
    _held_back,
    _link,
    _naming,
    _open_questions,
    _parsed,
    _result,
    _reused,
    _step_usage,
    _value,
    _wall_seconds,
    obligation_trace,
    read_calls,
    read_stage_output,
    read_stage_output_file,
    read_stages,
)
from acceptance.stage_outputs import (
    CoverageOutput,
    ObligationTrace,
    RecommendationOutput,
    VerdictOutput,
)
from acceptance.stages import STAGE_BY_NAME, STAGES
from acceptance.usage import RunTotals
from acceptance.usage import summarize as summarize_usage

if TYPE_CHECKING:
    from acceptance.runs import Runs


class NotComparable(RunNotFound):
    """The two runs cannot be compared: the same run twice, or two commands."""


# ---------------------------------------------------------------------------
# The models.
# ---------------------------------------------------------------------------


class ComparedRun(BaseModel):
    """One of the two runs, as the comparison's header shows it."""

    run: RunRecord
    result: str
    # The verdict step's one-sentence reason, as saved; None when none was.
    rationale: str | None = None
    wall_seconds: float | None = None
    # `usage.summarize` over the run's `calls.jsonl`: the footer it printed.
    totals: RunTotals


class InputRow(BaseModel):
    """One input of the two runs, as each stored it."""

    name: str
    first: str | None = None
    second: str | None = None
    same: bool
    # Whether it counts towards "the inputs are identical". Mode and the run
    # continued are shown and not counted.
    counted: bool = True


class ChainItem(BaseModel):
    """One thing a step of the chain holds for the obligation: a claim, a
    defect, an edit, a pair verdict, a rating, a coverage status, a
    recommendation. Two items are the same when `key` and `value` are; `label`
    and `note` are shown and not compared (a model's free-text reason differs
    between two runs that reached the same answer)."""

    # What the item is matched on across the two runs: a claim's text, a
    # defect's id without the obligation's prefix, a defect and test pair.
    key: str
    # The item as this run stored it: a claim or defect id, a field's name.
    label: str
    value: str
    note: str | None = None


class ChainSide(BaseModel):
    """What one run holds for one step of the chain."""

    # None when the run holds nothing for this step; `note` says why.
    items: list[ChainItem] | None = None
    note: str | None = None
    # The step's place in this run's step record, from 1; None when the run
    # recorded no line for it.
    position: int | None = None
    # The calls of that step about this obligation, its claims or its defects.
    calls: list[CallLink] = Field(default_factory=list)


class StepState(str, Enum):
    SAME = "same"
    # The earliest step, top to bottom, at which the two runs differ.
    FIRST = "first difference"
    # A later step that also differs. Not claimed to follow from the first:
    # that would need a cause the record does not hold.
    ALSO = "also differs"


class CompareStep(BaseModel):
    """One step of an obligation's chain, in both runs."""

    n: int
    title: str
    # The step of the run (`stages.STAGES`) that produced it.
    stage: str
    first: ChainSide
    second: ChainSide
    state: StepState = StepState.SAME
    # The keys of the items that differ: in one run only, or with different values.
    changed: list[str] = Field(default_factory=list)


class Results(BaseModel):
    """An obligation's stored results, as compared."""

    evidence_class: str | None = None
    enumerated_defects: int = 0
    covered_defects: int = 0
    coverage_status: str | None = None
    # Defects a test was recommended for, by id; then those asked for and not obtained.
    recommended: list[str] = Field(default_factory=list)
    unobtained: list[str] = Field(default_factory=list)


class ObligationEnd(BaseModel):
    """An obligation in one run only."""

    id: str
    description: str
    claims: list[str] = Field(default_factory=list)


class MatchedObligation(BaseModel):
    """An obligation found in both runs."""

    first_id: str
    second_id: str
    matched_by: Literal["id", "text", "claims"]
    first_description: str
    second_description: str
    # Claim ids each run's copy cites, in that run's own numbering.
    first_claims: list[str] = Field(default_factory=list)
    second_claims: list[str] = Field(default_factory=list)
    # The description differs (matched by id or by claims).
    reworded: bool = False
    first: Results
    second: Results
    # Which of `rating`, `coverage`, `recommendation` changed.
    changes: list[str] = Field(default_factory=list)
    # Both runs' chains, step by step; only for an obligation whose results changed.
    chain: list[CompareStep] = Field(default_factory=list)


class ResultCounts(BaseModel):
    in_both: int = 0
    added: int = 0
    removed: int = 0
    reworded: int = 0
    # Rating, coverage or recommendation changed.
    changed: int = 0
    # In both, not reworded, results unchanged.
    unchanged: int = 0


class ComparedValue(BaseModel):
    """A run-level result, in both runs, as stored."""

    name: str
    first: str | None = None
    second: str | None = None
    same: bool
    # Whether a difference here counts as a difference in results. The
    # verdict's reason is shown and not counted: it restates the obligations'
    # results, which are counted where they differ.
    counted: bool = True


class StageComparison(BaseModel):
    """One step, in both runs: wall time, calls and spend, and how the second
    run's calls were answered."""

    name: str
    kind: str | None = None
    # Its number in each run, from 1; None when that run has no line for it.
    first_position: int | None = None
    second_position: int | None = None
    first_seconds: float | None = None
    second_seconds: float | None = None
    first_calls: int = 0
    second_calls: int = 0
    first_spend_usd: float = 0.0
    second_spend_usd: float = 0.0
    spend_change_usd: float = 0.0
    # The second run's calls: answered from a recording, or asked live.
    replayed: int = 0
    asked_again: int = 0
    # Items the second run's step took from an earlier review instead of
    # asking (`ReusedItem`): no call was made for them.
    reused: int = 0
    reused_from: list[str] = Field(default_factory=list)


class RunComparison(BaseModel):
    """`acceptance run <id> --compare <other id>`."""

    first: ComparedRun
    second: ComparedRun
    # True when the second run is the one `--continue` named the first.
    continues: bool = False
    inputs: list[InputRow] = Field(default_factory=list)
    inputs_identical: bool
    # The counted inputs that differ, by name.
    differing_inputs: list[str] = Field(default_factory=list)
    # How many places the results differ: each obligation added, removed,
    # reworded or with changed results, and each run-level result that differs.
    differences: int = 0
    results_identical: bool
    # Whether the time, calls or spend differ.
    usage_differs: list[str] = Field(default_factory=list)
    # The one sentence at the top, said the same on every surface.
    headline: str
    counts: ResultCounts
    added: list[ObligationEnd] = Field(default_factory=list)
    removed: list[ObligationEnd] = Field(default_factory=list)
    matched: list[MatchedObligation] = Field(default_factory=list)
    # Verdict, open questions, unrequested changes and their dispositions,
    # mandate coverage, pairs never judged.
    run_level: list[ComparedValue] = Field(default_factory=list)
    stages: list[StageComparison] = Field(default_factory=list)


class CompareChoice(BaseModel):
    """A run offered to compare with."""

    run_id: str
    # `continued`, `same head`, `same task` or `same command`, in that order.
    relation: str
    # Said beside it: why it is offered.
    why: str
    started_at: str
    head: str | None = None
    result: str


class CompareChoices(BaseModel):
    """`acceptance run <id> --compare` with no other id: the runs offered."""

    run_id: str
    command: str
    task_path: str | None = None
    choices: list[CompareChoice] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Reading one run.
# ---------------------------------------------------------------------------

CHAIN_STEPS: tuple[tuple[str, str], ...] = (
    ("Claims it cites", "unit classification"),
    ("The obligation as stated", "synthesis"),
    ("Defects listed", "defect enumeration"),
    ("Edits built and run", "execution tier"),
    ("Pair verdicts", "defect-to-test pair mapping"),
    ("Rating", "support derivation"),
    ("Coverage", "coverage classification"),
    ("Recommendation", "test recommendation"),
)

# For a decompose run, every step past the obligation's statement.
_DECOMPOSE_SHORT = "A decompose run stops before this step."


class _Run:
    """One run's directory, read on demand."""

    def __init__(self, directory: Path, record: RunRecord) -> None:
        self.directory = directory
        self.record = record
        self.obligations, _ = _all_obligations(directory)
        self.by_id = {o.id: o for o in self.obligations}
        claims = read_stage_output(directory, "unit classification")
        self.claim_set = claims if isinstance(claims, ClaimSet) else None
        self.calls = [_call_record(i, raw) for i, raw in enumerate(read_calls(directory))]
        self.lines = read_stages(directory)
        self.positions = {line["name"]: i + 1 for i, line in enumerate(self.lines)}
        self.support = {s.obligation_id: s for s in _derived_support(directory)}
        coverage = read_stage_output(directory, "coverage classification")
        self.coverage = coverage if isinstance(coverage, CoverageOutput) else None
        self.enumeration = read_stage_output(directory, "defect enumeration")
        recommended = read_stage_output(directory, "test recommendation")
        self.recommended = recommended if isinstance(recommended, RecommendationOutput) else None
        verdict = read_stage_output(directory, "verdict")
        self.verdict = verdict if isinstance(verdict, VerdictOutput) else None
        self._traces: dict[str, ObligationTrace] = {}

    @property
    def decompose(self) -> bool:
        return self.record.command == "decompose"

    def trace(self, obligation_id: str) -> ObligationTrace:
        if obligation_id not in self._traces:
            self._traces[obligation_id] = obligation_trace(self.directory, obligation_id)
        return self._traces[obligation_id]

    def claim_text(self, claim_id: str) -> str:
        claim = self.claim_set.claim(claim_id) if self.claim_set is not None else None
        return claim.span.text if claim is not None else claim_id

    def support_texts(self, obligation: Obligation) -> frozenset[str]:
        return frozenset(self.claim_text(ref.id) for ref in obligation.claims)

    def coverage_of(self, obligation_id: str) -> ImplementationCoverage | None:
        if self.coverage is None:
            return None
        return next((c for c in self.coverage.coverages if c.obligation_id == obligation_id), None)

    def results(self, obligation: Obligation) -> Results:
        trace = self.trace(obligation.id)
        coverage = self.coverage_of(obligation.id)
        unobtained = []
        if self.recommended is not None:
            unobtained = [
                u.defect_id
                for u in self.recommended.prescribed.unobtained
                if u.obligation_id == obligation.id
            ]
        return Results(
            evidence_class=_value(obligation.evidence_class),
            enumerated_defects=obligation.enumerated_defects,
            covered_defects=obligation.covered_defects,
            coverage_status=_value(coverage.status) if coverage is not None else None,
            recommended=[r.defect_id for d in trace.defects for r in d.recommendations],
            unobtained=unobtained,
        )


def _short(defect_id: str, obligation_id: str) -> str:
    prefix = f"{obligation_id}/"
    return defect_id.removeprefix(prefix)


def _summary(runs: Runs, run_id: str) -> ComparedRun:
    directory, record = runs._open(run_id)
    verdict = read_stage_output(directory, "verdict")
    return ComparedRun(
        run=record,
        result=_result(record),
        rationale=verdict.completion.rationale if isinstance(verdict, VerdictOutput) else None,
        wall_seconds=_wall_seconds(record),
        totals=summarize_usage(read_calls(directory)).totals(),
    )


# ---------------------------------------------------------------------------
# The inputs.
# ---------------------------------------------------------------------------


def _stored(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return json.dumps(value, sort_keys=True)


def _model(config: dict[str, Any]) -> str | None:
    """The model, with any per-step override: a different model for one step
    changes that step's answers as surely as a different default does."""
    model = config.get("model")
    extra = [
        f"{name} {_stored(config[name])}"
        for name in ("stage_models", "stage_reasoning")
        if config.get(name)
    ]
    if model is None and not extra:
        return None
    return " · ".join([str(model), *extra])


def _inputs(first: RunRecord, second: RunRecord) -> list[InputRow]:
    a, b = first.run_config, second.run_config
    counted: list[tuple[str, Any, Any]] = [
        ("task digest", first.task_digest, second.task_digest),
        ("base", first.base, second.base),
        ("head", first.head, second.head),
        ("model", _model(a), _model(b)),
        ("embedding model", a.get("embedding_model"), b.get("embedding_model")),
        ("seed", a.get("seed"), b.get("seed")),
        ("temperature", a.get("temperature"), b.get("temperature")),
        ("tests per batch", a.get("tests_per_batch"), b.get("tests_per_batch")),
        ("stop after kills", a.get("stop_after_kills"), b.get("stop_after_kills")),
        ("link distance", a.get("link_distance_threshold"), b.get("link_distance_threshold")),
        ("tool version", first.tool_version, second.tool_version),
    ]
    rows = [
        InputRow(name=name, first=_stored(x), second=_stored(y), same=_stored(x) == _stored(y))
        for name, x, y in counted
    ]
    rows += [
        InputRow(
            name="mode",
            first=first.mode,
            second=second.mode,
            same=first.mode == second.mode,
            counted=False,
        ),
        InputRow(
            name="continues",
            first=first.continues,
            second=second.continues,
            same=first.continues == second.continues,
            counted=False,
        ),
    ]
    return rows


# ---------------------------------------------------------------------------
# Matching obligations.
# ---------------------------------------------------------------------------


def _match(a: _Run, b: _Run) -> tuple[list[tuple[Obligation, Obligation, str]], list, list]:
    left = list(a.obligations)
    right = list(b.obligations)
    pairs: list[tuple[Obligation, Obligation, str]] = []

    def take(how: str, same) -> None:
        for o in list(right):
            twin = next((p for p in left if same(p, o)), None)
            if twin is not None:
                left.remove(twin)
                right.remove(o)
                pairs.append((twin, o, how))

    take("id", lambda p, o: p.id == o.id)
    take("text", lambda p, o: p.description == o.description)
    take(
        "claims",
        lambda p, o: bool(p.claims) and a.support_texts(p) == b.support_texts(o),
    )
    order = {o.id: i for i, o in enumerate(b.obligations)}
    pairs.sort(key=lambda pair: order[pair[1].id])
    return pairs, left, right


# ---------------------------------------------------------------------------
# One obligation's chain, in both runs.
# ---------------------------------------------------------------------------


def _side(run: _Run, obligation: Obligation, n: int, stage: str) -> ChainSide:
    """What `run` holds for step `n` of `obligation`'s chain."""
    oid = obligation.id
    trace = run.trace(oid)
    claim_ids = [ref.id for ref in obligation.claims]
    defect_ids = [d.defect.id for d in trace.defects]
    ids = {
        1: claim_ids
        + ([c.unit_id for c in run.claim_set.claims if c.id in claim_ids] if run.claim_set else []),
        2: [oid, *claim_ids],
        3: [oid],
        4: defect_ids,
        5: defect_ids,
        6: [],
        7: [oid],
        8: [oid, *defect_ids],
    }[n]
    side = ChainSide(
        position=run.positions.get(stage),
        calls=[_link(c) for c in _naming(run.calls, stage, ids, whole=n in (1, 2, 7))],
    )
    if run.decompose and n > 2:
        return side.model_copy(update={"note": _DECOMPOSE_SHORT, "calls": []})

    def note(text: str) -> ChainSide:
        return side.model_copy(update={"note": text, "calls": []})

    if n == 1:
        if not claim_ids:
            return note("It cites no claim.")
        return side.model_copy(
            update={
                "items": [
                    ChainItem(key=run.claim_text(c), label=c, value=run.claim_text(c))
                    for c in claim_ids
                ]
            }
        )
    if n == 2:
        return side.model_copy(
            update={
                "items": [
                    ChainItem(key="states", label="states", value=obligation.description),
                    ChainItem(
                        key="look for", label="look for", value=obligation.observable_behavior
                    ),
                    ChainItem(
                        key="evidence owed",
                        label="evidence owed",
                        value=_value(obligation.required_evidence) or "",
                    ),
                ]
            }
        )
    if n == 3:
        if trace.defect_set is None:
            held = _held_back(run.enumeration, oid)
            return note(f"Held back: {held}" if held else "This run saved no defect set for it.")
        carried = trace.defect_set.carried_from
        items = [
            ChainItem(key=_short(d.id, oid), label=d.id, value=d.description, note=_value(d.type))
            for d in trace.defect_set.defects
        ]
        if not items:
            items = [ChainItem(key="none", label="none listed", value=trace.defect_set.reason)]
        return side.model_copy(
            update={
                "items": items,
                "note": f"Reused from an earlier review, established against {carried}."
                if carried
                else None,
            }
        )
    if n == 4:
        if trace.defect_set is None:
            return note("No defect set, so no edit.")
        items = [
            ChainItem(
                key=_short(a.defect_id, oid),
                label=a.defect_id,
                value=_value(a.outcome) or "",
                note="; ".join(
                    part
                    for part in (
                        a.reason or "",
                        f"failing: {', '.join(a.killing_tests)}" if a.killing_tests else "",
                    )
                    if part
                )
                or None,
            )
            for d in trace.defects
            for a in d.attempts
        ]
        return side.model_copy(update={"items": items})
    if n == 5:
        if trace.defect_set is None:
            return note("No defect set, so no pair.")
        items = []
        for d in trace.defects:
            for v in d.verdicts:
                parts = [f"judged by {_value(v.judged_by)}" if v.judged_by else ""]
                parts.append(f"tier {v.tier.name.lower().replace('_', '-')}")
                if v.carried_from:
                    parts.append(f"carried from {v.carried_from}")
                items.append(
                    ChainItem(
                        key=f"{_short(v.defect_id, oid)} × {v.test_id}",
                        label=f"{v.defect_id} × {v.test_id}",
                        value="kills" if v.kills else "does not kill",
                        note=" · ".join(p for p in parts if p) or None,
                    )
                )
            for u in d.unjudged:
                items.append(
                    ChainItem(
                        key=f"{_short(u.defect_id, oid)} × {u.test_id}",
                        label=f"{u.defect_id} × {u.test_id}",
                        value=f"not judged: {_value(u.cause)}",
                        note=u.reason or None,
                    )
                )
        return side.model_copy(update={"items": items})
    if n == 6:
        support = run.support.get(oid)
        if obligation.evidence_class is None and support is None:
            return note("This run saved no rating for it.")
        return side.model_copy(
            update={
                "items": [
                    ChainItem(
                        key="rating",
                        label="rating",
                        value=_value(obligation.evidence_class) or "not rated",
                        note=support.explanation if support is not None else None,
                    ),
                    ChainItem(
                        key="killed of listed",
                        label="killed of listed",
                        value=f"{obligation.covered_defects} of {obligation.enumerated_defects}",
                    ),
                ]
            }
        )
    if n == 7:
        coverage = run.coverage_of(oid)
        if coverage is None:
            held = _held_back(run.coverage, oid)
            return note(
                f"Held back: {held}" if held else "This run saved no coverage record for it."
            )
        return side.model_copy(
            update={
                "items": [
                    ChainItem(
                        key="status",
                        label="status",
                        value=_value(coverage.status) or "",
                        note=coverage.rationale,
                    )
                ]
            }
        )
    # n == 8
    if run.recommended is None:
        return note("This run saved no test recommendation output.")
    items = [
        ChainItem(
            key=_short(r.defect_id, oid),
            label=r.defect_id,
            value="a test recommended",
            note=r.expected_output,
        )
        for d in trace.defects
        for r in d.recommendations
    ]
    items += [
        ChainItem(
            key=_short(u.defect_id, oid),
            label=u.defect_id,
            value="asked for, none obtained",
            note=u.reason,
        )
        for u in run.recommended.prescribed.unobtained
        if u.obligation_id == oid
    ]
    return side.model_copy(update={"items": items})


def _pairs(side: ChainSide) -> list[tuple[str, str]] | None:
    return None if side.items is None else [(i.key, i.value) for i in side.items]


def _changed(first: ChainSide, second: ChainSide) -> list[str]:
    a = dict(_pairs(first) or [])
    b = dict(_pairs(second) or [])
    keys = list(dict.fromkeys([*a, *b]))
    return [k for k in keys if a.get(k) != b.get(k)]


def _chain(a: _Run, first: Obligation, b: _Run, second: Obligation) -> list[CompareStep]:
    steps = []
    seen_first = False
    for n, (title, stage) in enumerate(CHAIN_STEPS, start=1):
        left, right = _side(a, first, n, stage), _side(b, second, n, stage)
        differs = _pairs(left) != _pairs(right)
        state = StepState.SAME
        if differs:
            state = StepState.ALSO if seen_first else StepState.FIRST
            seen_first = True
        steps.append(
            CompareStep(
                n=n,
                title=title,
                stage=stage,
                first=left,
                second=right,
                state=state,
                changed=_changed(left, right) if differs else [],
            )
        )
    return steps


def _changes(first: Results, second: Results) -> list[str]:
    changes = []
    if (first.evidence_class, first.enumerated_defects, first.covered_defects) != (
        second.evidence_class,
        second.enumerated_defects,
        second.covered_defects,
    ):
        changes.append("rating")
    if first.coverage_status != second.coverage_status:
        changes.append("coverage")
    if (first.recommended, first.unobtained) != (second.recommended, second.unobtained):
        changes.append("recommendation")
    return changes


def _normalized(results: Results, obligation_id: str) -> Results:
    """Defect ids without the obligation's prefix, so a renamed obligation's
    defects compare by what they are."""
    return results.model_copy(
        update={
            "recommended": [_short(d, obligation_id) for d in results.recommended],
            "unobtained": [_short(d, obligation_id) for d in results.unobtained],
        }
    )


def _matched(
    a: _Run, first: Obligation, b: _Run, second: Obligation, how: str
) -> MatchedObligation:
    left, right = a.results(first), b.results(second)
    changes = _changes(_normalized(left, first.id), _normalized(right, second.id))
    return MatchedObligation(
        first_id=first.id,
        second_id=second.id,
        matched_by=how,
        first_description=first.description,
        second_description=second.description,
        first_claims=[r.id for r in first.claims],
        second_claims=[r.id for r in second.claims],
        reworded=first.description != second.description,
        first=left,
        second=right,
        changes=changes,
        chain=_chain(a, first, b, second) if changes else [],
    )


# ---------------------------------------------------------------------------
# Run-level results and the steps.
# ---------------------------------------------------------------------------


def _unrequested(run: _Run) -> str | None:
    if run.verdict is None:
        return None
    found = [
        f"{', '.join(link.ref for link in f.links) or f.description}: "
        f"{_value(f.disposition) or 'no disposition'}"
        f"{', risky' if f.risky else ''}"
        for f in run.verdict.findings
        if _value(f.type) == "unrequested_change"
    ]
    return "; ".join(sorted(found)) if found else "none"


def _questions(run: _Run) -> str:
    questions = _open_questions(run.directory)
    if not questions:
        return "none"
    return "; ".join(f"{q.id}: {'resolved' if q.resolved else 'not resolved'}" for q in questions)


def _mandate(run: _Run) -> str | None:
    if run.verdict is None:
        return None
    m = run.verdict.completion.mandate_coverage
    return (
        f"{m.total_claims - len(m.uncited_claims)} of {m.total_claims} claims judged; "
        f"{len(m.declined_claims)} declined; {len(m.uncited_claims)} uncited"
    )


def _unjudged(run: _Run) -> str | None:
    if run.decompose:
        return None
    saved = read_stage_output(run.directory, "defect-to-test pair mapping")
    unjudged = list(getattr(saved, "unjudged", None) or [])
    if saved is None:
        return None
    causes: dict[str, int] = {}
    for u in unjudged:
        cause = _value(u.cause) or "unknown"
        causes[cause] = causes.get(cause, 0) + 1
    if not causes:
        return "none"
    return "; ".join(f"{n} {cause}" for cause, n in sorted(causes.items()))


def _run_level(a: _Run, b: _Run) -> list[ComparedValue]:
    values = [
        ("verdict", _verdict(a), _verdict(b)),
        ("open questions", _questions(a), _questions(b)),
        ("unrequested changes and their dispositions", _unrequested(a), _unrequested(b)),
        ("mandate coverage", _mandate(a), _mandate(b)),
        ("pairs never judged", _unjudged(a), _unjudged(b)),
    ]
    compared = [
        ComparedValue(name=name, first=x, second=y, same=x == y)
        for name, x, y in values
        if x is not None or y is not None
    ]
    reasons = (a.verdict, b.verdict)
    if any(r is not None for r in reasons):
        x, y = (r.completion.rationale if r is not None else None for r in reasons)
        compared.insert(
            1,
            ComparedValue(
                name="the verdict's reason", first=x, second=y, same=x == y, counted=False
            ),
        )
    return compared


def _verdict(run: _Run) -> str | None:
    if run.verdict is None:
        return None
    return _value(run.verdict.completion.verdict)


def _stages(a: _Run, b: _Run) -> list[StageComparison]:
    """Every step either run has a line for, in pipeline order."""

    def by_name(run: _Run) -> dict[str, dict[str, Any]]:
        return {line["name"]: line for line in run.lines}

    first_lines, second_lines = by_name(a), by_name(b)
    order = [line["name"] for line in b.lines]
    order += [name for name in (line["name"] for line in a.lines) if name not in order]
    known = {stage.name: i for i, stage in enumerate(STAGES)}
    order.sort(key=lambda name: known.get(name, len(known)))
    rows = []
    for name in order:
        left_calls = [c for c in a.calls if c.step == name]
        right_calls = [c for c in b.calls if c.step == name]
        left_usage = _step_usage(name, left_calls)
        right_usage = _step_usage(name, right_calls)
        saved = read_stage_output_file(b.directory, name) if name in second_lines else None
        reused = _reused(_parsed(saved))
        line = second_lines.get(name) or first_lines.get(name) or {}
        spec = STAGE_BY_NAME.get(name)
        rows.append(
            StageComparison(
                name=name,
                kind=line.get("kind") or (spec.kind.value if spec else None),
                first_position=a.positions.get(name),
                second_position=b.positions.get(name),
                first_seconds=first_lines.get(name, {}).get("seconds"),
                second_seconds=second_lines.get(name, {}).get("seconds"),
                first_calls=len(left_calls),
                second_calls=len(right_calls),
                first_spend_usd=left_usage.run_spend_usd,
                second_spend_usd=right_usage.run_spend_usd,
                spend_change_usd=right_usage.run_spend_usd - left_usage.run_spend_usd,
                replayed=sum(1 for c in right_calls if not c.live),
                asked_again=sum(1 for c in right_calls if c.live),
                reused=len(reused),
                reused_from=list(dict.fromkeys(r.carried_from for r in reused if r.carried_from)),
            )
        )
    return rows


# ---------------------------------------------------------------------------
# The headline.
# ---------------------------------------------------------------------------


def _places(n: int) -> str:
    return "1 place" if n == 1 else f"{n} places"


def _list(names: list[str]) -> str:
    if len(names) == 1:
        return names[0]
    return f"{', '.join(names[:-1])} and {names[-1]}"


def headline(
    inputs_identical: bool, differing: list[str], differences: int, usage: list[str]
) -> str:
    """The sentence at the top of the comparison."""
    if inputs_identical:
        if differences:
            return (
                f"The inputs are identical and the results differ in {_places(differences)}, "
                "so the difference is the tool's own variance."
            )
        if usage:
            return (
                f"The inputs are identical and so are the results; only the {_list(usage)} "
                f"{'differs' if len(usage) == 1 else 'differ'}."
            )
        return "The inputs are identical and so are the results, the time, the calls and the spend."
    said = f"The inputs differ ({_list(differing)}), so a difference in results is not the tool's own variance alone"
    if differences:
        return f"{said}; the results differ in {_places(differences)}."
    return f"{said}; the results are the same."


# ---------------------------------------------------------------------------
# The two questions.
# ---------------------------------------------------------------------------


def compare(runs: Runs, run_id: str, other_id: str) -> RunComparison:
    """`run_id` and `other_id` side by side; the earlier-started run first."""
    if run_id == other_id:
        raise NotComparable(f"run {run_id} compared with itself shows nothing")
    one, two = _summary(runs, run_id), _summary(runs, other_id)
    if one.run.command != two.run.command:
        raise NotComparable(
            f"run {run_id} is a {one.run.command} run and {other_id} a {two.run.command} run; "
            "only two runs of the same command are compared"
        )
    first, second = sorted([one, two], key=lambda s: (s.run.started_at, s.run.run_id))
    a = _Run(runs.directory(first.run.run_id), first.run)
    b = _Run(runs.directory(second.run.run_id), second.run)

    inputs = _inputs(first.run, second.run)
    differing = [row.name for row in inputs if row.counted and not row.same]

    pairs, removed, added = _match(a, b)
    matched = [_matched(a, x, b, y, how) for x, y, how in pairs]
    counts = ResultCounts(
        in_both=len(matched),
        added=len(added),
        removed=len(removed),
        reworded=sum(1 for m in matched if m.reworded),
        changed=sum(1 for m in matched if m.changes),
        unchanged=sum(1 for m in matched if not m.reworded and not m.changes),
    )
    run_level = _run_level(a, b)
    differences = (
        counts.added
        + counts.removed
        + counts.reworded
        + counts.changed
        + sum(1 for v in run_level if v.counted and not v.same)
    )
    stages = _stages(a, b)
    usage = []
    if first.wall_seconds != second.wall_seconds or any(
        s.first_seconds != s.second_seconds for s in stages
    ):
        usage.append("time")
    if first.totals.calls != second.totals.calls:
        usage.append("calls")
    if round(first.totals.run_spend_usd, 6) != round(second.totals.run_spend_usd, 6):
        usage.append("spend")

    return RunComparison(
        first=first,
        second=second,
        continues=second.run.continues == first.run.run_id,
        inputs=inputs,
        inputs_identical=not differing,
        differing_inputs=differing,
        differences=differences,
        results_identical=differences == 0,
        usage_differs=usage,
        headline=headline(not differing, differing, differences, usage),
        counts=counts,
        added=[
            ObligationEnd(id=o.id, description=o.description, claims=[r.id for r in o.claims])
            for o in added
        ],
        removed=[
            ObligationEnd(id=o.id, description=o.description, claims=[r.id for r in o.claims])
            for o in removed
        ],
        matched=matched,
        run_level=run_level,
        stages=stages,
    )


_RELATIONS = ("continued", "same head", "same task", "same command")


def choices(runs: Runs, run_id: str) -> CompareChoices:
    """The runs offered to compare `run_id` with, in the owner's order: the run
    it continues; other runs at the same head; other runs of the same task file
    at a different head; then any run of the same command."""
    _, record = runs._open(run_id)
    offered: list[CompareChoice] = []
    for entry in runs.list_runs(command=record.command).runs:
        other = entry.run
        if other.run_id == run_id or not entry.format_supported:
            continue
        same_task = (
            record.task_digest is not None and other.task_digest == record.task_digest
        ) or (record.task_path is not None and other.task_path == record.task_path)
        if other.run_id == record.continues:
            relation, why = "continued", "the run this continues"
        elif record.head is not None and other.head == record.head:
            task = "same task" if same_task else "another task"
            relation, why = "same head", f"same head {other.head[:7]}, {task}"
        elif same_task:
            relation = "same task"
            why = f"same task, head {other.head[:7]}" if other.head else "same task"
        else:
            relation, why = "same command", f"another {record.command} run"
        offered.append(
            CompareChoice(
                run_id=other.run_id,
                relation=relation,
                why=why,
                started_at=other.started_at,
                head=other.head,
                result=entry.result,
            )
        )
    offered.sort(key=lambda c: _RELATIONS.index(c.relation))
    return CompareChoices(
        run_id=run_id, command=record.command, task_path=record.task_path, choices=offered
    )


__all__ = [
    "CHAIN_STEPS",
    "ChainItem",
    "ChainSide",
    "CompareChoice",
    "CompareChoices",
    "CompareStep",
    "ComparedRun",
    "ComparedValue",
    "InputRow",
    "MatchedObligation",
    "NotComparable",
    "ObligationEnd",
    "ResultCounts",
    "Results",
    "RunComparison",
    "StageComparison",
    "StepState",
    "choices",
    "compare",
    "headline",
]
