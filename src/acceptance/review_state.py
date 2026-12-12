"""Review-state data model (§15).

Typed, persisted review state: obligations, mappings, findings, and evidence
tiers are explicit fields, not free text (CLAUDE.md invariant). Findings also
record which component produced them and are validated against that
component's authorized tier ceiling (evidence_tier.py, M0.3). The Benchmark
case schema (M-B0.1) lives in benchmark/case.py and reuses Review here as its
reviewer-output slot rather than duplicating it.

Schemas are pydantic models: validation and round-trip (de)serialization come
from the library rather than hand-rolled per class.
"""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import Field, field_validator, model_validator

from acceptance.evidence_tier import Component, EvidenceTier, authorize_tier
from acceptance.model_base import PersistableModel as _Model
from acceptance.mutation.attempt import MutationAttempt
from acceptance.mutation.baseline import SetAsideTest
from acceptance.serialization import canonical_json
from acceptance.source_ref import TextSpan

__all__ = [
    "DECLARATION_ABSENT",
    "DECLARATION_MISMATCH",
    "UNREQUESTED_CHANGE",
    "BuilderDeclaration",
    "ChangeSet",
    "CompletionResult",
    "CompletionVerdict",
    "Component",
    "DeterminismControls",
    "DiffHunk",
    "Disposition",
    "EvidenceClassification",
    "EvidenceTier",
    "ExecutionDecision",
    "ExecutionEvidence",
    "FileChange",
    "Finding",
    "Link",
    "MandateCoverage",
    "MandateInterpretation",
    "Obligation",
    "ObligationChange",
    "ObligationType",
    "OpenQuestion",
    "Project",
    "RequiredEvidence",
    "RequirementDisposition",
    "RequirementMap",
    "RequirementRef",
    "RequirementSection",
    "Review",
    "ReviewDelta",
    "ReviewProvenance",
    "TaskSource",
    "TestEvidence",
    "TestRecommendation",
    "TextSpan",
    "UnobtainedRecommendation",
    "UnrequestedChangeDisposition",
]


class ObligationType(str, Enum):
    """§7.3 obligation types: the four of `docs/DR-437-obligation-types.md`.

    Synthesis assigns one to every obligation it builds from claims (#437). They
    replaced the ten per-requirement types (functional, boundary, ... test
    demand) when the per-requirement path was removed (#466). What evidence each
    type is owed is a rule the code applies from the type (`synthesis._EVIDENCE`);
    the model is not asked for it.
    """

    REQUESTED_BEHAVIOR = "requested_behavior"
    CONSTRAINT = "constraint"
    SCOPE_EXCLUSION = "scope_exclusion"
    TEST_DELIVERABLE = "test_deliverable"


class DefectType(str, Enum):
    """A way a change can fail an obligation (DR-313, from DR-312 decision 4).

    Classification only. Every defect's `description` is free text regardless,
    and nothing downstream — the reachability prefilter, pair mapping, M8.4
    mutation — reads this field, so `OTHER` costs nothing but per-type scoring
    granularity on the defects that use it.

    The four before the divider are walked for EVERY obligation type; the rest
    are walked only for the obligation type they belong to. Which list an
    obligation type gets is `defects/taxonomy.py`, deliberately not here: this
    is the vocabulary, that is the stage logic that spends it.
    """

    QUALIFIER_IGNORED = "qualifier_ignored"
    CONDITION_INVERTED = "condition_inverted"
    SCOPE_TOO_NARROW = "scope_too_narrow"
    NOT_WIRED = "not_wired"

    WRONG_OUTPUT_SHAPE = "wrong_output_shape"
    MISSING_CASE = "missing_case"
    BOUNDARY_WRONG_SIDE = "boundary_wrong_side"
    BOUNDARY_UNHANDLED = "boundary_unhandled"
    ERROR_SWALLOWED = "error_swallowed"
    WRONG_ERROR_SURFACED = "wrong_error_surfaced"
    ESTABLISHED_NOT_MAINTAINED = "established_not_maintained"
    UNENFORCED_ON_ONE_PATH = "unenforced_on_one_path"
    PRIOR_BEHAVIOR_ALTERED = "prior_behavior_altered"
    PRIOR_BEHAVIOR_REMOVED = "prior_behavior_removed"
    OLD_INPUT_REJECTED = "old_input_rejected"
    STORED_FORM_UNREADABLE = "stored_form_unreadable"
    EXPLANATION_ABSENT = "explanation_absent"
    EXPLANATION_STATES_WRONG_CAUSE = "explanation_states_wrong_cause"
    DOCUMENTED_NOT_IMPLEMENTED = "documented_not_implemented"
    DEFAULT_DISAGREES_WITH_DOCS = "default_disagrees_with_docs"

    OTHER = "other"
    """The escape. A defect the checklist has no value for, carrying a free
    description. DR-312 asks for its share as a standing metric: a rising share
    is a taxonomy gap, and a near-zero share alongside poor enumeration recall
    is odd defects being forced into the nearest slot."""


class ExecutionDecision(_Model):
    """Whether this review ran the project's tests, and why.

    The decision is the review's own, not the operator's (the human's ruling of
    2026-09-18): the person running a review has no way to know whether a run
    would produce anything, and the review does. `mutation/settings.py` computes
    it; it lives here because it is review state, and because the mutation
    package imports this module.

    Recorded and rendered rather than taken silently, so that "we did not run the
    tests" stays distinguishable from "we ran them and found nothing".
    """

    run: bool
    reason: str


class Defect(_Model):
    """One concrete way the delivered code could plausibly fail an obligation.

    Enumerated BEFORE any test is looked at, which is the whole point of the
    defect-first shape (DR-312): a denominator chosen by something that can see
    what is already covered drifts toward it, and a thinner enumeration then
    earns a stronger rating (#252).

    Identified and persisted so every later consumer refers to a defect by
    `id` rather than restating it. `code_refs` are `path#hunk` labels, the same
    currency `Obligation.coverage_refs` uses, so a defect is linked to exact
    lines like every other typed record (§13.6).
    """

    id: str
    obligation_id: str
    type: DefectType
    description: str
    code_refs: list[str] = Field(default_factory=list)
    # The defect as two behaviours rather than one sentence: what the code must
    # do for the criterion to hold, and what it would do instead if this defect
    # were present. A single sentence such as "the rate uses a 30-day month"
    # reads as a claim about the code as it is, and the mutation stage could not
    # tell whether to make it true or whether it already is — so it sometimes
    # edited the code to REPAIR a defect the code already had, and tests failing
    # on the repair were counted as catching the defect (#45's gpt-5.4 audit).
    #
    # Neither says whether the code currently does one or the other; the
    # enumerator stays a list of candidates, not a judgement of presence.
    # Defaulted, so a review recorded before these existed reads back unchanged.
    expected_behavior: str = ""
    defective_behavior: str = ""


class DefectSet(_Model):
    """Every defect enumerated for one obligation, or a reasoned absence.

    A set with no defects is a valid, meaningful result — #270's shape, where an
    obligation true by construction earns a defect that cannot exist — but only
    when it says why. `reason` is required to be non-empty for an empty set and
    empty otherwise, so "nothing found" and "not looked at" stay distinguishable.

    `carried_from` records that this set was reused rather than produced again,
    which the review reports: a reader has to be able to tell which parts of a
    review are fresh, exactly as `Obligation.carried_forward_from` does.
    """

    obligation_id: str
    defects: list[Defect] = Field(default_factory=list)
    reason: str = ""
    # The obligation's own text, as the identity a later run matches on. Not the
    # id: obligation ids are model-chosen and move when a requirement is
    # reworded, so keying on one would carry a set onto a different obligation.
    obligation_text: str = ""
    # What this set is valid under: the determinism controls, the stage-logic
    # version, this obligation's text, and `region_digests` below.
    carry_key: str = ""
    # The content digest of each changed region this set's defects implicate,
    # keyed by `path#hunk` label (DR-293's shape). Stored as well as folded into
    # the key because it answers a question the key cannot — *which* implicated
    # region moved — and because it cannot be recomputed later: the labels name
    # hunks of a diff that is gone by the next run.
    region_digests: dict[str, str] = Field(default_factory=dict)
    carried_from: str | None = None


class PairJudge(str, Enum):
    """Which judge decided a pair by reading it (#385).

    Neither gives reasoning. Jev answers with a probability and nothing else;
    the model it hands its uncertain pairs to answers yes or no in a schema with
    no room for a reason. So a verdict either one produced carries an empty
    `reason`, and this field is what says that the emptiness is by design rather
    than a reason lost on the way.
    """

    JEV = "jev"
    """Jev decided: its probability cleared a cut-off on its own."""

    MODEL = "model"
    """Jev was unsure, and the model answered yes or no."""


class PairVerdict(_Model):
    """Whether one test would fail if the code contained one defect (#314).

    The question #312 replaced *"does this test purport to evidence this
    obligation?"* with. That one had no fact of the matter, so a miss was
    unrecoverable and a rating could not be traced to it; this one is existential
    and has an answer, which is why DR-314's pilot found the dense shape gaining
    recall here where DR-173's lost it.

    `kills` is the answer. `reason` is short by design: DR-312 decision 3 holds
    the response to pair, verdict and a short reason, because the caching
    discount is input-only and output growth never amortizes. Any richer
    explanation belongs to a later per-finding call, not to this sweep.
    """

    defect_id: str
    test_id: str
    kills: bool
    reason: str = ""
    # How well this one answer is known (DR-171 Decision 7). `STATIC` is a
    # prediction the pair-judgement stage made by reading; `DEFECT_KILLED` is
    # what the mutation runner observed by injecting the defect and running the
    # test. One record type for both, so the rating has one implementation: a
    # parallel record for executed verdicts would fork that arithmetic and the
    # two copies would drift, which is the failure CLAUDE.md records against the
    # CLI and the benchmark.
    #
    # A review is therefore a mixture of tiers, and a repository where the tests
    # cannot be run is simply the case where every verdict stays `STATIC`. That
    # makes §8.3's graceful degradation structural rather than a promise.
    #
    # Defaulted, so adding it orphans no recorded transcript.
    tier: EvidenceTier = EvidenceTier.STATIC
    # The identity a later run matches this verdict on, and the reason it is not
    # the defect id: ids are composed from the obligation id, so a reworded
    # requirement moves every defect id under it and keying on one would
    # re-judge a defect that did not change. Same reason `DefectSet` carries on
    # obligation text rather than obligation id.
    defect_text: str = ""
    # The content digest of the test this verdict concerns. Per TEST, never per
    # file (DR-293): a file-level digest re-judges every test in a module when
    # any one of them is edited, which is the over-invalidation #293 removed.
    test_digest: str = ""
    carry_key: str = ""
    carried_from: str | None = None
    # Who decided a STATIC verdict, and Jev's probability that the test fails
    # (#385). `None` for a verdict observed by running the tests, and for one
    # recorded before Jev judged pairs, whose `reason` came from a model that
    # wrote one. Defaulted, so older reviews and ledgers read back unchanged.
    judged_by: PairJudge | None = None
    jev_probability: float | None = None


class UnjudgedCause(str, Enum):
    """Why a pair carries no verdict. The causes are kept apart deliberately.

    `MappingResult` draws the same distinction between `unmapped_obligation_ids`
    and `indeterminate_obligation_ids`, for the same reason: one is a decision we
    made and stand behind, the other is the absence of an answer. Collapsing them
    would hide a judge that is shedding work behind a filter that is doing its
    job, and the remedies are opposite — a wrong `PREFILTERED` means fixing the
    filter, a rising `UNANSWERED` count means the batch is too large.

    Only `PREFILTERED` is a claim about the pair. `UNANSWERED` and
    `PASSED_UNDER_EDIT` are admissions that nobody looked, and
    `defects/support.py` counts them towards a criterion's `unknown` tally on that
    basis. `DEFECT_ALREADY_COVERED` is also an admission that nobody looked, but
    about a defect whose rating no answer could move, so it is not counted.
    """

    PREFILTERED = "prefiltered"
    """Proved to have no path from the test to the defect, so never asked."""

    UNANSWERED = "unanswered"
    """Offered to the judge, which returned nothing about it."""

    PASSED_UNDER_EDIT = "passed_under_edit"
    """The test still passed when the defect was injected, so it was not asked.

    Not a survival (#340). The edit that this rests on was **not** verified to
    make the named defect true, and measured on #45's review about half of them
    did not — so the test passing under it is a reason to spend the model call
    elsewhere, never evidence that the test fails to catch the defect. The pair
    is recorded here precisely so the rating cannot mistake it for one.

    Produced only where the same edit made some OTHER candidate test fail. An
    edit nothing failed under cannot be told apart from an edit that changed
    nothing, so it skips nothing and every pair for that defect is asked.
    """

    DEFECT_ALREADY_COVERED = "defect_already_covered"
    """Ranked below tests already recorded as catching the defect, so not asked.

    #348. The judge reads each defect's tests in order of similarity to the
    defect's description and stops once enough of them are recorded as
    catching it. A defect is covered at one kill (`defects/support.py`), so a
    further answer cannot move its rating in either direction, and the question
    is not worth paying for.

    **The only cause that exists solely on a covered defect.** That is what
    makes it sound to leave it out of the `unknown` tally, and it is enforced
    rather than assumed: `UnjudgedPair` requires the killing tests to be named,
    and `derive_support` refuses a review in which they are not in fact kills.
    """


class UnjudgedPair(_Model):
    """One pair left without a verdict, and why (#314).

    Recorded rather than dropped. DR-164's silent id filter is the precedent: a
    pair nothing can see is indistinguishable from a verdict of *survives*, and a
    defect wrongly un-covered that way produces a recommendation to write a test
    that already exists — #250 and #287, the failure #312 exists to remove.
    """

    defect_id: str
    test_id: str
    cause: UnjudgedCause
    reason: str
    # Both set only for `DEFECT_ALREADY_COVERED` (#348), and required there: the
    # pair's 1-based position in its defect's similarity ranking, and the tests
    # already recorded as catching the defect when the judge stopped. Typed
    # fields rather than words in `reason`, because `derive_support` checks the
    # second against the verdicts and a sentence cannot be checked.
    rank: int | None = Field(default=None, ge=1)
    covered_by: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _ranked_stop_names_its_basis(self) -> UnjudgedPair:
        if self.cause is UnjudgedCause.DEFECT_ALREADY_COVERED:
            if self.rank is None or not self.covered_by:
                raise ValueError(
                    f"{self.defect_id} x {self.test_id}: a pair left unasked because its "
                    "defect was already covered must name its rank and the tests that "
                    "covered the defect"
                )
        elif self.rank is not None or self.covered_by:
            raise ValueError(
                f"{self.defect_id} x {self.test_id}: rank and covered_by belong only to "
                f"{UnjudgedCause.DEFECT_ALREADY_COVERED.value}, not {self.cause.value}"
            )
        return self


class RequiredEvidence(str, Enum):
    """Which kinds of evidence an obligation REQUIRES (#153, restructured #266).

    A third axis, deliberately separate from the ones beside it: `type` is what
    the obligation is, `coverage_status` is whether the code responds,
    `evidence_class` is whether the tests discriminate. This is which kinds of
    evidence have to be present at all.

    Required, not *admissible* — the name this carried until #266. Every use of
    it asks what must be there, never what is allowed to bear on the question:
    the recommendation stage skips an obligation because no test is owed, the
    report prints "not required", the verdict declines to call a missing test a
    gap. Naming it for permission described none of that.

    One enum rather than two booleans so the value is single and total. Two
    booleans admit four states of which one is unreachable, and — the failure
    that produced this restructure — let two stages disagree about the same
    obligation. A model cannot answer "both required and not required" to a
    question with one answer.

    Deciding this is the decomposition's job and nothing downstream revises it
    (#266). It was previously settled at the recommendation stage, which asked
    the model a second time, per obligation, after mapping and strength had
    already done work on obligations they should never have seen.

    `CODE_ONLY` covers two shapes that look different and are not: a scope
    exclusion satisfied by work not done, and a property the source states
    outright — a pinned version, an action's major version, a library the
    implementation must use. Neither is a gap a test could close, so neither is
    rated on the §9.3 strength axis. Whether the obligation is satisfied by an
    *absence* is a separate question and a separate field
    (`satisfied_by_absence`): the two were conflated while this enum was the
    only axis, and stripping citations from a version pin because a scope
    exclusion has none would have been wrong.

    `TESTS_ONLY` is for an obligation demanding a test and no source change of
    its own — a mandate's "a test asserts that X". The test is the whole of what
    it asks for.

    `NEITHER` is for an obligation the review cannot settle from the repository
    at all: runtime behavior, visual appearance, a judgement only a person can
    make. It is reported as needing evidence the review cannot gather, never as
    satisfied, and it should be rare — applying it widely would let the tool
    excuse itself from the mandate one obligation at a time.
    """

    CODE_AND_TESTS = "code_and_tests"
    CODE_ONLY = "code_only"
    TESTS_ONLY = "tests_only"
    NEITHER = "neither"

    @property
    def requires_code(self) -> bool:
        return self in (RequiredEvidence.CODE_AND_TESTS, RequiredEvidence.CODE_ONLY)

    @property
    def requires_tests(self) -> bool:
        return self in (RequiredEvidence.CODE_AND_TESTS, RequiredEvidence.TESTS_ONLY)


# The canonical `Finding.type` string for a §9.2 unrequested-change finding.
# Single-sourced here because the obligation-less Finding invariant keys on it
# and the M3 producers (benchmark/coverage.py) and scorer (benchmark/scoring.py)
# must agree on the exact spelling.
UNREQUESTED_CHANGE = "unrequested_change"

# The canonical `Finding.type` for §7.4's "declaration absent" minor finding
# (M6.1) — single-sourced for the same reason as UNREQUESTED_CHANGE.
DECLARATION_ABSENT = "declaration_absent"

# The canonical `Finding.type` for a §7.4 declaration-vs-evidence discrepancy
# (M6.2): a declaration claim matching neither the task nor the code/tests —
# e.g. a claimed behavior the code doesn't implement and no test exercises.
DECLARATION_MISMATCH = "declaration_mismatch"

# The canonical `Finding.type` for a model answer that named an id we never
# supplied (#163). It is a fact about the review's own machinery, not about the
# delivered code — but it is never advisory: it means a judgment we asked for was
# not obtained, and the affected obligation is left `indeterminate` so the
# verdict cannot come back clean on a question that was never actually answered.
UNUSABLE_ANSWER = "unusable_answer"

# Finding types allowed to be obligation-less (related_obligation is None).
# Almost every finding is *about* an obligation and must name it; an
# unrequested change is the code→obligation dual and is obligation-less by
# construction (§9.2, DR-081). A declaration-absent finding is about the
# review's inputs, not any one obligation (M6.1). A declaration-mismatch is a
# claim matching neither the task nor the code — obligation-less too, and
# advisory / low-weight on the verdict, since nothing was actually mis-delivered
# in the code (M6.2, issue #31); distinct from an unrequested change, which is
# real code that *was* changed. An unusable answer is obligation-less when the id
# the model returned belongs to no obligation we supplied — which is the whole
# point of the finding, so it cannot be required to name one (#163).
_OBLIGATION_LESS_TYPES = frozenset(
    {UNREQUESTED_CHANGE, DECLARATION_ABSENT, DECLARATION_MISMATCH, UNUSABLE_ANSWER}
)


class UnrequestedChangeDisposition(str, Enum):
    """How to treat a §9.2 unrequested change (DR-081 decision 4): whether it
    serves the mandate. Set only on unrequested-change findings; `separable` is
    orthogonal to value. The classifier is M3.5.3.

    Risk is NOT a value here (DR-485). Whether a change would surprise the
    requester enough that they should know before merging is a different question from whether it serves the mandate, so it is a
    separate yes/no label (`risky`, with its own rationale) carried beside the
    disposition: an in-service change and a separable change can each be risky.
    """

    IN_SERVICE = "in_service"  # a refactor/interface edit made to deliver an obligation
    SEPARABLE = "separable"  # coherent but distinct work — recommend its own PR/backlog item


# The disposition value stored before DR-485. The old prompt defined it as
# "removable per (a) and (b), but it edits existing public interface,
# dependencies, or adjacent behavior" — removable is the definition of
# `separable` — so stored data carrying it is read as separable AND risky.
LEGACY_RISKY_DISPOSITION = "risky"
LEGACY_RISK_RATIONALE = (
    "Recorded before risk was judged separately from disposition; the change's "
    "disposition was stored as 'risky'."
)


def upgrade_legacy_risky(data: object, rationale_key: str = "risk_rationale") -> object:
    """Rewrite a pre-DR-485 `disposition: "risky"` into the two-field form.

    Applied before validation wherever a disposition is persisted, so run
    records and stored reviews written before DR-485 stay readable."""
    if isinstance(data, dict) and data.get("disposition") == LEGACY_RISKY_DISPOSITION:
        data = {
            **data,
            "disposition": UnrequestedChangeDisposition.SEPARABLE.value,
            "risky": True,
        }
        if not data.get(rationale_key):
            data[rationale_key] = LEGACY_RISK_RATIONALE
    return data


class Project(_Model):
    repo: str
    default_branch: str
    test_framework: str
    source_locations: list[str] = Field(default_factory=list)
    test_locations: list[str] = Field(default_factory=list)
    test_command: str | None = None
    execution_feasible: bool | None = None
    review_policy: str | None = None


class TaskSource(_Model):
    kind: Literal["local_file", "issue"]
    identifier: str
    snapshot: str
    text: str
    references: list[str] = Field(default_factory=list)


class MandateInterpretation(_Model):
    interpreted_outcome: str
    constraints: list[str] = Field(default_factory=list)
    explicit_obligations: list[str] = Field(default_factory=list)
    inferred_obligations: list[str] = Field(default_factory=list)
    ambiguities: list[str] = Field(default_factory=list)
    user_confirmations: list[str] = Field(default_factory=list)


class BuilderDeclaration(_Model):
    """The nine §7.4 template sections, as raw text."""

    mandate_as_understood: str
    implementation_summary: str
    scope_exclusions: str
    assumptions: str
    changed_components: str
    test_evidence: str
    regression_evidence: str
    known_limitations: str
    additional_behavioral_changes: str


class DiffHunk(_Model):
    """One `@@ -a,b +c,d @@` unified-diff hunk."""

    header: str
    old_start: int
    old_lines: int
    new_start: int
    new_lines: int
    content: str


class FileChange(_Model):
    """One changed file between base and head (M2.1, §13.3 Git change analysis)."""

    path: str
    status: Literal["added", "modified", "deleted", "renamed"]
    category: Literal["source", "test", "config", "other"]
    old_path: str | None = None  # set when status == "renamed"
    hunks: list[DiffHunk] = Field(default_factory=list)


class ChangeSet(_Model):
    base_revision: str
    head_revision: str
    files: list[FileChange] = Field(default_factory=list)
    # Paths matched by the reviewed repo's .acceptance/ignore (#105) —
    # excluded from `files` (and therefore from every downstream capability),
    # kept here for auditability rather than dropped silently.
    ignored_paths: list[str] = Field(default_factory=list)


# §9.3 test-evidence strength classifications. Distinct from EvidenceTier
# (evidence_tier.py), which grades *how* evidence was produced, not how strong
# it is. Defined over the plausible-violation space — the §8.2 mapped mutants —
# with one bright line: does the mapped test catch at least one plausible
# violation? These are static PREDICTIONS of which mutants a mapped test would
# kill, validated against executed ground truth (§8.2); that agreement is what
# §11.1 scores. Keep in sync with spec §9.3 (the full definitions live there):
#   strongly_supported      - kills all mapped mutants
#   partially_supported     - kills at least one, but not all, mapped mutants
#   nominally_supported     - a present, relevant-looking test survives all
#                             mapped mutants (zero discriminating power); with
#                             no relevant test it is unsupported, not nominal
#   unsupported             - no mapped, obligation-relevant test at all
#   requires_other_evidence - needs non-test evidence (docs, visual, deploy)
#   indeterminate           - cannot run / cannot decide statically
#   no_plausible_defect     - the enumeration considered the criterion and found
#                             no plausible way for the change to fail it, and
#                             said why (DefectSet with no defects and a reason)
#
# `no_plausible_defect` is its own terminal state rather than either extreme,
# and DR-312 resolved question 3 is explicit that it must be neither. It is not
# `strongly_supported`: nothing was demonstrated, and an empty denominator would
# otherwise earn the strongest rating in the vocabulary for having looked least
# — #252's failure exactly. It is not `unsupported` either: that means tests are
# owed and missing, and here none can exist, so it would prescribe a test nobody
# can write. The disclosed denominator is what makes the distinction legible to
# a reader; the class is what stops the verdict acting on the wrong one.
EvidenceClassification = Literal[
    "strongly_supported",
    "partially_supported",
    "nominally_supported",
    "unsupported",
    "requires_other_evidence",
    "indeterminate",
    "no_plausible_defect",
]

# Evidence states a re-run can meaningfully *improve on* — used by M7.5 to decide
# whether an obligation's movement counts as a gap closing. `requires_other_evidence`
# is excluded deliberately: code tests are the wrong instrument for it, so tests
# appearing is not the gap closing. `no_plausible_defect` is excluded for the
# same reason from the other direction: there is no gap to close, so a test
# appearing over it is not an improvement either.
_WEAK_OR_MISSING_EVIDENCE = frozenset(
    {"partially_supported", "nominally_supported", "unsupported", "indeterminate", None}
)


class RequirementSection(str, Enum):
    """The §7.1 section a requirement was parsed out of."""

    TASK = "task"
    CONSTRAINT = "constraint"
    EXCLUSION = "exclusion"
    COMPLETION = "completion"


class RequirementRef(_Model):
    """One identified requirement in the task file (M1.2.r1, DR-202 decision 4).

    Ids are assigned by the code from the parse, never by the model: a
    model-generated list of requirements would be built by the same attention
    pass that produced 29 obligations for 38 requirements, so the work list has
    to come from somewhere the defect cannot reach.

    The id is `section + ordinal` in parse order — an INTERIM scheme (#209).
    It is stable across two runs over byte-identical task text, which is what
    this stage needs, and is NOT stable across an edit to the task file:
    inserting a bullet shifts every later ordinal in its section. Requirement
    identity across versions is semantic, is the `align_obligations` problem one
    level up, and is deliberately not solved here. The chosen failure mode is
    the inspectable one — a content hash would instead present a reworded bullet
    as a requirement vanishing and a new one appearing, which is exactly the
    recall defect this stage exists to make visible.

    The behavior paragraph is `task` with no ordinal: `parse_task_file` admits
    at most one, so an ordinal would carry no information.
    """

    id: str
    section: RequirementSection
    ordinal: int
    span: TextSpan

    @property
    def text(self) -> str:
        return self.span.text


class Disposition(str, Enum):
    """What became of one requirement (DR-202 decision 3).

    Every requirement carries exactly one of these, which is what makes
    *silence* unrepresentable. A flat obligation list cannot distinguish a
    requirement the decomposer weighed and declined from one it never read, so a
    response covering 20 of 29 requirements was exactly as well-formed as one
    covering all 29.

    There are exactly three, and there is deliberately no fourth for "the
    response did not say" (M1.2.r2). The registry is derived from the parse and
    the reconciliation walks it, so a requirement cannot be dropped by the code;
    a response that fails to account for one is malformed and is rejected at
    parse rather than recorded. A fourth value would be a state no correct run
    can produce, and its only effect was to turn a malformed response into a
    soft finding that still reached a verdict.
    """

    YIELDED = "yielded"
    NO_OBLIGATION = "no_obligation"
    OPEN_QUESTION = "open_question"


class RequirementDisposition(_Model):
    """One requirement's disposition and the outputs it produced."""

    requirement_id: str
    disposition: Disposition
    obligation_ids: list[str] = Field(default_factory=list)
    open_question_ids: list[str] = Field(default_factory=list)
    reason: str | None = None

    # How this requirement's obligations came to be, this run (#269). Defaulted
    # so every disposition written before carry-forward existed keeps exactly the
    # meaning it had: `derived` is what every one of them was.
    derivation: Literal["derived", "carried", "revised"] = "derived"
    # The CONTENT DIGEST of the derivation this was carried from — deliberately
    # not the run id that held it. A run id is minted randomly, so recording one
    # here would make two runs over the same input differ in their bytes and
    # break M0.5. The digest is a function of the derivation itself, so it is
    # stable, and it identifies what was carried rather than which run happened
    # to be holding it. Run ids live in the ledger, where ordering is allowed.
    carried_from: str | None = None
    # Why a revised requirement was re-asked — the wording it used to have.
    revision_reason: str | None = None

    @model_validator(mode="after")
    def _disposition_is_supported(self) -> RequirementDisposition:
        """A disposition must carry what it claims.

        Enforced rather than trusted: a `yielded` disposition naming no
        obligation, or a `no_obligation` disposition with no reason, is a
        requirement recorded as handled while nothing was actually said about
        it — the defect this model exists to prevent, wearing a label.
        """
        if self.disposition is Disposition.YIELDED and not self.obligation_ids:
            raise ValueError("a 'yielded' disposition must name at least one obligation")
        if self.disposition is Disposition.OPEN_QUESTION and not self.open_question_ids:
            raise ValueError("an 'open_question' disposition must name at least one open question")
        if self.disposition is Disposition.NO_OBLIGATION and not (self.reason or "").strip():
            raise ValueError("a 'no_obligation' disposition must carry a reason")
        return self


class RequirementMap(_Model):
    """The requirement -> obligation mapping decomposition returns (M1.2.r1).

    The relation is many-to-many (DR-202 decision 2): two requirements stating
    the same thing in different sections are recorded as one obligation linked
    to both, never as a duplicated obligation. This is why `#144` de-duplication
    becomes "does this requirement restate one already covered?" — anchored to
    identified requirements — rather than the fuzzy "are these two obligations
    the same?" whose worst outcome is over-merging.
    """

    requirements: list[RequirementRef] = Field(default_factory=list)
    dispositions: list[RequirementDisposition] = Field(default_factory=list)
    # Task-file text that became no requirement at all, so the model never saw
    # it (M1.2.r1). This is the mandate-coverage story one stage further back:
    # source text -> requirements -> obligations, with the same failure mode of
    # silence at each hop.
    #
    # It exists because the structured-interchange invariant has a precondition
    # nothing was checking. While the decomposer was handed `parsed.source` a
    # gap in the parse cost nothing — the model read the file regardless. Once
    # the parse became the only thing it sees, every gap became invisible data
    # loss, and the first one cost this very change three paragraphs of its own
    # mandate. A parse may only be authoritative if it reports what it missed.
    unread_source: list[TextSpan] = Field(default_factory=list)

    def disposition_for(self, requirement_id: str) -> RequirementDisposition | None:
        for entry in self.dispositions:
            if entry.requirement_id == requirement_id:
                return entry
        return None

    def requirement_for(self, requirement_id: str) -> RequirementRef | None:
        for requirement in self.requirements:
            if requirement.id == requirement_id:
                return requirement
        return None

    def unyielding(self) -> list[RequirementDisposition]:
        """Every requirement that produced no obligation, for whatever reason.

        Covers the requirements the decomposer deliberately declined and those
        it turned into a question. This is the set the report shows, because a
        reader auditing a mandate cares that a requirement produced nothing
        before they care whose decision that was.

        There is no companion listing requirements the response never accounted
        for: since M1.2.r2 such a response does not parse, so no `RequirementMap`
        containing one exists to query.
        """
        return [entry for entry in self.dispositions if not entry.obligation_ids]

    def requirements_for_obligation(self, obligation_id: str) -> list[str]:
        """The requirement ids one obligation serves, in parse order."""
        return [
            entry.requirement_id
            for entry in self.dispositions
            if obligation_id in entry.obligation_ids
        ]


class UnitDecision(str, Enum):
    """Whether one unit of the mandate feeds claim construction (#436).

    `unsure` is kept as its own value rather than folded into `feeds`, although
    the two have the same effect: a unit the model could not place is the place
    to look first when a claim turns out to be noise, and folding it would erase
    that. The asymmetry is the design's (`docs/decomposition-redesign.md` §5 step
    1): a claim built from background costs a pruned obligation later, a
    requirement dropped here costs everything.
    """

    FEEDS = "feeds"
    BACKGROUND = "background"
    UNSURE = "unsure"


class MandateUnit(_Model):
    """One unit of the mandate: a sentence, or a block with no sentence inside.

    Built by the code from the parse, never by the model, in document order.
    Every block the parser produces is split into units, including text it could
    not place under a known heading — the heading is recorded as a hint for the
    decision and is never the decision itself. Text under `## Context` is the
    exception (#510): the format defines it as background, so its units are
    built already decided `background` and never offered to the model.

    `line` is the 1-based line the unit starts on. `decision` and `reason` are
    the model's answer about this unit; `decided` is False when the answer did
    not decide it exactly once, in which case the unit feeds claims by default
    and the run records an unusable answer saying so.
    """

    id: str
    heading: str | None = None
    line: int
    span: TextSpan
    decision: UnitDecision
    reason: str = ""
    decided: bool = True

    @property
    def feeds(self) -> bool:
        return self.decision is not UnitDecision.BACKGROUND


class Claim(_Model):
    """One verbatim span of the mandate that later stages build obligations from.

    A claim carries no semantic label and is never split: a sentence saying two
    things is one claim, and synthesis (#437) is where it becomes two
    obligations. `span.text` is exactly `source[span.start:span.end]`.

    The id shares its number with the unit it came from (`unit-07` gives
    `claim-07`), so a claim's id does not move when the decision about some
    other unit changes.
    """

    id: str
    unit_id: str
    line: int
    span: TextSpan

    @property
    def text(self) -> str:
        return self.span.text


class ClaimSet(_Model):
    """Every unit of the mandate, the decision about each, and the claims (#436)."""

    units: list[MandateUnit] = Field(default_factory=list)
    claims: list[Claim] = Field(default_factory=list)

    def claim(self, claim_id: str) -> Claim | None:
        for claim in self.claims:
            if claim.id == claim_id:
                return claim
        return None


class UncitedClaim(_Model):
    """A claim synthesis cited in no obligation, and its reason for that (#449).

    The claim-level counterpart of a requirement declined with a reason: taken at
    face value and disclosed, never penalised. A claim that no obligation cites
    and that has no entry here is the silence that bounds the verdict
    (`MandateCoverage.uncited_claims`).
    """

    claim_id: str
    reason: str


class Reference(_Model):
    """A citation of one claim or one obligation, by id.

    What an obligation uses to cite the claims that support it, and what an
    expectation will use to cite the obligations or claims that prompted it
    (`docs/decomposition-redesign.md` §2 and §10). An open question today is
    anchored to lines; an expectation has no line, so it needs this instead.
    """

    kind: Literal["claim", "obligation"]
    id: str


class Obligation(_Model):
    """A discrete, typed obligation derived from the task (§7.3, §9.1; M1.2).

    `id` is a stable slug so a reviewer obligation joins to the benchmark's
    ground-truth obligation by id. `source_spans` link it to the exact task
    text it derives from (M1.1). `explicit` is refined into explicit /
    reasonable-inferred / open-question by M1.3. `evidence_class` is the §9.3
    strength classification (M5.3); `achieved_evidence_tier` is separate — how
    that classification was produced (static prediction vs. executed), not how
    strong it is."""

    id: str
    description: str
    type: ObligationType
    importance: Literal["critical", "normal"]
    explicit: bool
    observable_behavior: str
    source_spans: list[TextSpan] = Field(default_factory=list)
    # The claims that support this obligation (#436). Filled by synthesis (#437);
    # an obligation derived from a resolved open question leaves it empty and
    # cites its text through `source_spans` instead.
    claims: list[Reference] = Field(default_factory=list)
    # Where the obligation's authority comes from (`docs/decomposition-redesign.md`
    # §2). Synthesis sets `stated`; the clarification issue (#442) adds the two
    # `clarified-*` values. An expectation is not an obligation, so `inferred` is
    # not a value here.
    provenance: Literal["stated", "clarified-human", "clarified-agent"] = "stated"

    @field_validator("claims")
    @classmethod
    def _cites_only_claims(cls, value: list[Reference]) -> list[Reference]:
        """`claims` names claims. An obligation citing another obligation here
        would be support resting on a derived item rather than on the mandate."""
        for reference in value:
            if reference.kind != "claim":
                raise ValueError(f"an obligation's claims must cite claims, not {reference.kind!r}")
        return value

    @model_validator(mode="after")
    def _scope_exclusion_is_satisfied_by_absence(self) -> Obligation:
        """A scope exclusion is exactly the obligation satisfied by work not done.

        That a synthesized obligation cites at least one claim is checked where
        synthesis builds it (`synthesis.py`), not here: an obligation derived
        from a resolved open question (`coverage/open_questions.py`) traces to
        the question's source spans and cites no claim (#466).
        """
        if (self.type is ObligationType.SCOPE_EXCLUSION) != self.satisfied_by_absence:
            raise ValueError(
                f"obligation {self.id!r}: a scope exclusion, and only a scope "
                "exclusion, is satisfied by absence"
            )
        return self

    achieved_evidence_tier: EvidenceTier | None = None
    test_evidence: list[str] = Field(default_factory=list)
    evidence_class: EvidenceClassification | None = None
    # The denominator `evidence_class` was reduced over (#316, DR-312 resolved
    # question 3). `enumerated_defects` is how many ways this change could fail
    # the criterion were recorded; `covered_defects` is how many of those some
    # candidate test would fail on.
    #
    # Stored beside the class rather than recomputed where the report renders,
    # so the two cannot disagree. A bare "strongly supported" over an
    # enumeration of one claims far more than it has, and the rule is that no
    # rendering shows the class without these — including the honest thin case,
    # "1 of 1". There is deliberately no minimum-enumeration floor: any
    # threshold is arbitrary and invites gaming from the other side, and a
    # disclosed denominator lets a reader weigh a thin enumeration themselves.
    enumerated_defects: int = 0
    covered_defects: int = 0
    # #153's third axis: which kinds of evidence this obligation requires, as
    # opposed to how strong the evidence is (`evidence_class`) or whether the
    # code responds (`coverage_status`). Defaults to requiring both, so silence
    # fails safe: an obligation nobody made a judgement about is still owed
    # every kind of evidence, and cannot be quietly excused from the axis it
    # would otherwise be measured on (#266).
    required_evidence: RequiredEvidence = RequiredEvidence.CODE_AND_TESTS
    # Why fewer than both kinds are required. Empty when both are, and required
    # to be non-empty otherwise — synthesis sets both from the obligation's type
    # (`requirement/synthesis.py::_EVIDENCE`). This is the whole of what
    # makes the narrowing auditable: a reader who thinks a test IS owed here
    # needs a specific sentence to disagree with, and "no reason given" is
    # indistinguishable from the model skipping the question.
    required_evidence_reason: str = ""
    # Whether this obligation is satisfied by work NOT done, rather than by work
    # present. Structural — it comes from the mandate's scope-exclusion heading,
    # never from a model judgement — and still a separate field from
    # `required_evidence`. Every exclusion is `code_only` (DR-310), but not every
    # `code_only` obligation is an exclusion: a version pin requires code
    # evidence that is emphatically present. Conflating the two would strip a
    # pin's citations on the reasoning that a boundary has none (#266).
    satisfied_by_absence: bool = False
    # #153: the scope a non-violation claim covered, as "path#hunk" refs. Empty
    # for every ordinary obligation, whose evidence is `coverage_refs` instead.
    # This is what keeps the typed-and-linked invariant satisfied for a finding
    # whose evidence is an absence: it cannot link to the lines that satisfy it,
    # because there are none, so it links to the scope that was compared.
    scope_examined: list[str] = Field(default_factory=list)
    # M3.1 implementation-coverage status, as its string value (the
    # `CoverageStatus` enum lives in coverage/classify.py, which imports from
    # here — same reason ReviewProvenance stores determinism_mode as a string).
    # The two axes are deliberately separate: coverage_status is "does the code
    # respond", evidence_class is "do the tests discriminate" (§9.2 vs §9.3).
    coverage_status: str | None = None
    # The code regions that satisfy this obligation, as "path#hunk" refs —
    # symmetric with `test_evidence`'s test node ids, so each obligation
    # carries BOTH axes' citations. Kept for every status, not just gaps: an
    # `addressed` obligation produces no finding, so without this the review
    # could say an obligation was satisfied but never say where (M7.4).
    coverage_refs: list[str] = Field(default_factory=list)
    # Set when an incremental re-run reused this obligation's judgment instead of
    # re-deriving it (M7.5): the revision the judgment was established against.
    # Recorded because a reader must be able to tell which parts of a review are
    # fresh — a carried-forward judgment is evidence about an older head, and
    # presenting it as current would overstate what this run actually checked.
    carried_forward_from: str | None = None
    # What this obligation's TEST-EVIDENCE rating was derived from, as a digest
    # (#293). Its requirement text, the tests mapped to it, and the CONTENTS of
    # those tests — so a later run can tell whether the rating it stored is still
    # a rating about the same inputs.
    #
    # It has to be stored, because it cannot be recomputed later: `test_evidence`
    # holds node ids, and the source those ids named at the time is gone by the
    # next run. Without it the only available comparison is the one #293 deleted —
    # whether some file holding a mapped test was touched — which fires when a
    # test is appended to a module and every other test in it is byte-identical.
    #
    # None on an obligation no run has rated, and on every obligation stored
    # before #293. Both mean "nothing to compare against", which re-derives — the
    # conservative direction.
    evidence_carry_key: str | None = None
    # The content digest of each test mapped to this obligation, keyed by pytest
    # node id (#293). `evidence_carry_key` above is computed FROM these, so the
    # two cannot disagree about what the rating rested on.
    #
    # Stored separately as well as folded into the key because a digest answers a
    # question the key cannot: *which* mapped test was edited. That is what
    # #292's anchors name for the judge, and naming the file — all the anchors
    # could do before — is what licensed a downgrade every time an unrelated test
    # was appended to the same module.
    mapped_test_digests: dict[str, str] = Field(default_factory=dict)


class Link(_Model):
    """A link to exact requirement text / code lines / test locations / a
    builder declaration — used by both `Finding` and
    `OpenQuestion.resolution_refs`. Defined here (ahead of `OpenQuestion`)
    rather than by `Finding` alone, since both need it and forward references
    don't resolve for pydantic model fields even under
    `from __future__ import annotations`."""

    kind: Literal["requirement", "code", "test", "declaration"]
    ref: str
    text: str | None = None


class OpenQuestion(_Model):
    """A material ambiguity in the task that needs user judgment (§7.3, §9.3).

    Surfaced instead of silently inventing an obligation — uncertainty is a
    first-class, expected output. `source_spans` link to the underspecified
    task text.

    `resolved`/`resolution_rationale`/`resolution_refs` are set by
    `coverage/open_questions.py`'s `apply_open_question_resolutions` (#113):
    when the diff itself makes the answer clear, that judgment is recorded
    here rather than left as something a conversation concluded and the tool
    immediately forgets on the next run."""

    id: str
    question: str
    importance: Literal["critical", "normal"] = "normal"
    source_spans: list[TextSpan] = Field(default_factory=list)
    resolved: bool = False
    resolution_rationale: str | None = None
    resolution_refs: list[Link] = Field(default_factory=list)


class TestEvidence(_Model):
    __test__ = False  # not a pytest test class; name matches §15's "Test evidence"

    identifier: str
    location: str
    inputs: list[str] = Field(default_factory=list)
    fixtures: list[str] = Field(default_factory=list)
    assertions: list[str] = Field(default_factory=list)
    expected_value_provenance: str | None = None
    mocks: list[str] = Field(default_factory=list)
    relevant_path: bool | None = None
    mapped_obligations: list[str] = Field(default_factory=list)
    static_assessment: str | None = None


class ExecutionEvidence(_Model):
    run_id: str
    command: str
    result: Literal["pass", "fail", "skip"]
    reviewed_revision: str
    coverage_of_obligation_lines: bool | None = None
    mutation_descriptor: str | None = None
    outcome: Literal["killed", "survived"] | None = None


class Finding(_Model):
    """Typed and linked (CLAUDE.md invariant): cannot be built without an
    evidence tier and at least one link target, and the producing component
    must be authorized for the claimed tier (§8.1, M0.3).

    Findings are *about* an obligation and must name it in `related_obligation`;
    the only exception is a finding whose type is in `_OBLIGATION_LESS_TYPES`
    (an unrequested change, §9.2, which is obligation-less by construction).
    A `disposition` — how to treat an unrequested change — may be set only on
    an unrequested-change finding (DR-081). So may the `risky` label, which is
    judged separately from the disposition and always carries its own
    `risk_rationale` when set (DR-485)."""

    type: str
    severity: str
    description: str
    evidence_tier: EvidenceTier
    produced_by: Component
    links: list[Link]
    related_obligation: str | None = None
    disposition: UnrequestedChangeDisposition | None = None
    risky: bool | None = None
    risk_rationale: str | None = None
    supporting_evidence: list[str] = Field(default_factory=list)
    uncertainty: str | None = None
    recommended_action: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _read_legacy_risky_disposition(cls, data: object) -> object:
        return upgrade_legacy_risky(data)

    @field_validator("links")
    @classmethod
    def _require_at_least_one_link(cls, value: list[Link]) -> list[Link]:
        if not value:
            raise ValueError("Finding requires at least one link target")
        return value

    @model_validator(mode="after")
    def _require_authorized_tier(self) -> Finding:
        authorize_tier(self.produced_by, self.evidence_tier)
        return self

    @model_validator(mode="after")
    def _obligation_less_only_for_allowed_types(self) -> Finding:
        obligation_less_ok = self.type in _OBLIGATION_LESS_TYPES
        if self.related_obligation is None and not obligation_less_ok:
            raise ValueError(
                f"Finding of type {self.type!r} must name a related_obligation; "
                f"only {sorted(_OBLIGATION_LESS_TYPES)} may be obligation-less"
            )
        if self.related_obligation is not None and self.type == UNREQUESTED_CHANGE:
            raise ValueError(
                "an unrequested_change finding is obligation-less by construction; "
                "it must not carry a related_obligation"
            )
        return self

    @model_validator(mode="after")
    def _disposition_only_for_unrequested_change(self) -> Finding:
        if self.disposition is not None and self.type != UNREQUESTED_CHANGE:
            raise ValueError(
                f"disposition is only valid on an {UNREQUESTED_CHANGE!r} finding, not {self.type!r}"
            )
        return self

    @model_validator(mode="after")
    def _risk_label_only_for_unrequested_change(self) -> Finding:
        if self.type != UNREQUESTED_CHANGE and (
            self.risky is not None or self.risk_rationale is not None
        ):
            raise ValueError(
                f"the risky label is only valid on an {UNREQUESTED_CHANGE!r} finding, "
                f"not {self.type!r}"
            )
        if self.risky and not (self.risk_rationale or "").strip():
            raise ValueError("a finding labelled risky must carry a risk_rationale")
        return self


class TestRecommendation(_Model):
    """A §9.5 structured recommendation for additional test evidence (M7.1).

    Emitted for a criterion whose evidence is missing/weak, in a
    machine-readable form a coding agent can pick up and implement in a single
    iteration. The product recommends — it never modifies code (§9.5). Each
    field is one of §9.5's discrete prescriptions; `plausible_defect` is the
    surviving §8.2 defect the recommended test must catch, so a green run
    demonstrably closes the gap rather than nominally addressing it (§8.4).

    **A recommendation is an uncovered defect** (DR-312 decision 4). `defect_id`
    names the `Defect` record no candidate test was judged to fail on, and it is
    required, so a recommendation that cites no way of failing is unrepresentable
    rather than merely discouraged — #283's shape, where a prescription rested on
    nothing traceable. The `Defect` carries its own `obligation_id` and
    `code_refs`, which is how the recommendation reaches the criterion text and
    the exact lines (§13.6).

    It is also what makes #250 and #287 — prescribing a test that already exists
    — structurally impossible rather than a thing to check for: a defect some
    test is judged to kill produces no recommendation, because the emitter only
    ever walks the defects with no killing verdict.
    """

    __test__ = False  # not a pytest test class; name matches §9.5's "recommendation"

    obligation_id: str
    defect_id: str
    criterion: str  # the obligation's observable behavior, restated
    required_inputs: str
    boundary_conditions: str
    expected_output: str
    required_assertions: list[str] = Field(default_factory=list)
    plausible_defect: str
    repo_conventions: str


class UnobtainedRecommendation(_Model):
    """A criterion the recommendation stage was asked about and returned nothing
    for (#275).

    Kept as a positive record rather than an absence. The stage supplies every
    weak obligation in the call and expects one recommendation back for each; a
    response answering twelve of thirteen used to raise, discarding the whole
    review — twelve good prescriptions, the verdict, and every finding from the
    stages that had already run. That traded one lost prescription for all of
    them.

    An omission is an INDETERMINATE result about one obligation (§9.3), so it is
    recorded as one. Three states have to stay apart and this is the third:

    - a prescribed test -> `TestRecommendation`;
    - no test owed at all -> `required_evidence.requires_tests is False`,
      decided at decomposition and carrying its reason (#266);
    - asked for and not obtained -> this.

    #271's guard was right that silence must never be INVISIBLE — a response
    answering three of five must not read as a complete answer. That is what
    this preserves; what it drops is abandoning the run to say so.
    """

    obligation_id: str
    # The defect the prescription was owed for. Required for the same reason
    # `TestRecommendation.defect_id` is (#316): the unit of this stage is an
    # uncovered defect, so an omission is about one defect rather than about a
    # criterion, and a criterion with three uncovered defects can be answered
    # for twice and missed once.
    defect_id: str
    criterion: str  # the obligation's observable behavior, restated
    reason: str


class CompletionVerdict(str, Enum):
    """§10.1 step 11 overall completion result. A positive verdict
    (`no_material_gaps`) is bounded — "no material gaps at the achievable
    evidence tier," never proof of correctness (§3.7)."""

    NO_MATERIAL_GAPS = "no_material_gaps"
    INCOMPLETE = "incomplete"
    NEEDS_CLARIFICATION = "needs_clarification"
    NEEDS_NON_CODE_REVIEW = "needs_non_code_review"
    UNABLE_TO_DETERMINE = "unable_to_determine"


class MandateCoverage(_Model):
    """How much of the mandate the review was actually able to judge (#214).

    Recorded beside the verdict rather than folded into it. A review can be
    confident about a shrinking fraction of the mandate, and until this existed
    nothing said the fraction shrank: a requirement that yielded no obligation
    reached none of `derive_verdict`'s inputs, so mandate coverage could not
    move the verdict in either direction. A decomposer that dropped requirements
    therefore scored BETTER, because the requirements it dropped could not
    generate gaps.

    Which requirements count is decided by their `Disposition`, never by reading
    their text: `yielded` cannot be obligation-free (the validator forbids it),
    `no_obligation` is a decision the decomposer made and is taken at face
    value, and only a requirement whose open questions produced nothing is
    unjudged. Whether a decline was CORRECT is decomposition quality (#193,
    #211) and deliberately not re-litigated here — the verdict's job is to say
    what it could not judge, not to second-guess what it declined.

    Counts are derived, never stored beside the lists they summarize, so the
    figure and its evidence cannot disagree.
    """

    # Measured over claims since #449 (`docs/DR-449-uncited-claims.md`).
    total_claims: int = 0
    # Claims synthesis cited in no obligation and gave a reason for. Disclosed
    # rather than penalised, as a requirement declined with a reason was: trusting
    # the reason is a decision, and a reader is entitled to see how many were
    # trusted before believing a clean verdict.
    declined_claims: list[str] = Field(default_factory=list)
    # Claims no obligation cites and synthesis gave no reason for. Nothing
    # downstream can bear on them and nothing says why, so they bound the verdict.
    uncited_claims: list[str] = Field(default_factory=list)
    # Units the claims stage set aside as background, each with its reason.
    # Disclosed, never penalised: the decision was made and stated.
    background_units: int = 0

    @property
    def judged_claims(self) -> int:
        return self.total_claims - len(self.uncited_claims)

    @property
    def complete(self) -> bool:
        """Whether the review spoke to the whole mandate."""
        return not self.uncited_claims


class CompletionResult(_Model):
    """The overall completion verdict, derived deterministically from the
    findings (M7.2). Kept a pure rollup so the headline result is auditable —
    it traces to the exact findings that produced it, never a free-text model
    conclusion (§13.6). `escalation_candidates` names the obligations whose
    evidence is indeterminate — the set where spending more effort (deeper
    retrieval, execution, §8/M8) could move the verdict; the seam a future
    "try harder" loop attaches to, re-deriving this same function afterward."""

    verdict: CompletionVerdict
    rationale: str
    limitations: list[str] = Field(default_factory=list)
    escalation_candidates: list[str] = Field(default_factory=list)
    # #214. Always recorded, so two reviews with identical obligation-level
    # evidence and different mandate coverage differ HERE even when the verdict
    # enum matches — the figure is part of the result, not a rendering of it.
    mandate_coverage: MandateCoverage | None = None


class DeterminismControls(_Model):
    """A seed/temperature pair.

    `None` means the control is **not in force**. For requested controls that is
    "we asked for nothing"; for honoured controls it is the stronger statement
    that the provider ignored the control and ran at its own default. Both are
    real: Anthropic rejects `seed` outright and `claude-sonnet-5` accepts only
    `temperature=1`, so a run there honours neither control (#158).
    """

    temperature: float | None = None
    seed: int | None = None


class StageControls(_Model):
    """The controls one stage's calls actually ran under (#366).

    Honoured values, never requested ones, with `DeterminismControls`' meaning
    of `None`: not in force. That matters most for temperature, which OpenAI
    does not accept on a reasoning call — a stage configured with an effort
    asked for temperature 0 and ran without one, and this is where that shows.
    `reasoning_effort` is `None` both for a stage that asked for none and for
    one whose calls disagreed; the run is stopped before a call whose effort
    would be dropped, so a dropped effort never reaches here.
    """

    temperature: float | None = None
    seed: int | None = None
    # A string, not the harness's literal type, so the data model stays
    # independent of the LLM harness — the same reason `determinism_mode` is.
    reasoning_effort: str | None = None


class LinkPrefilter(_Model):
    """What a stage excluded from its own work before asking the model (#259).

    Stored because the exclusion is otherwise undetectable. A question that was
    never asked leaves no verdict, no unusable answer and no unreconciled
    cluster — so a duplicate the prefilter dropped is indistinguishable from a
    duplicate that does not exist, unless the run says how many it dropped and
    under what threshold. That is the difference between a missed merge being
    *attributable* and being invisible, and it is the reason DR-259 made
    recording part of the deliverable rather than a nicety.

    `pairs_excluded == 0` is a real and useful value: it says the filter ran and
    removed nothing, which is a different claim from the filter not running —
    the latter is `ReviewProvenance.link_prefilter is None`.
    """

    # The controls that produced the exclusion, carried alongside the count so a
    # reader can reproduce it without consulting configuration that may since
    # have changed.
    distance_threshold: float
    embedding_model: str
    # Candidates the stage would have asked about had it not prefiltered — after
    # any other admissibility rule, so this is what the threshold alone acted on.
    pairs_considered: int
    pairs_excluded: int


class ReviewProvenance(_Model):
    """How a review was produced (§13.6 trustworthiness). Stored so a reader
    can tell what determinism controls were in force — a fixed-seed replay is
    reproducible in a way a live sampled run is not, and M-B0.4's variance
    disclosure reads this. Mode is stored as its string value, not the harness
    `Mode` enum, so the data model stays independent of the LLM harness.

    Requested and honoured controls are separate fields because they diverge.
    A provider that rejects a control runs without it rather than failing the
    review: LiteLLM drops it with `drop_params`, and the native Anthropic
    adapter never sends a temperature or seed Claude would refuse (#432) — so
    what we asked for is intent, and only `controls_in_force`
    describes the run that actually happened (#160). Reporting a single set
    would have provenance claim a seed the provider never received.
    """

    determinism_mode: Literal["record", "replay"]
    model: str
    controls_requested: DeterminismControls
    # None until some model call is observed. A review can legitimately make no
    # model call at all, and such a run must not inherit a claim that the
    # configured controls held — see `determinism`.
    controls_in_force: DeterminismControls | None = None
    # How many items one partitioned request covered, per stage (DR-164, #204).
    # Observed from the calls, not read from configuration, so it reports the
    # partitioning that was actually in force.
    #
    # Per stage rather than one number: mapping partitions relevance judgments
    # and derivation partitions requirements, at different sizes, because they
    # are different work at different scale. A single scalar had to return
    # `None` once the two disagreed — which reads as "no partitioned call was
    # made" and would have described every real review as unpartitioned. An
    # EMPTY mapping is that claim, and a stage is absent when its own calls
    # disagreed.
    request_partition_sizes: dict[str, int] = Field(default_factory=dict)
    # Which model each stage's calls ran on (#317). A stage may name its own
    # model, so `model` above is the run's default rather than the whole answer,
    # and a reader asking which judge produced a finding needs the stage's.
    #
    # Observed from the calls, like the partition sizes: a stage absent from this
    # mapping issued no call, and a stage whose calls disagreed is omitted rather
    # than reported at a model only some of them used. Empty on a run that made
    # no model call at all.
    stage_models: dict[str, str] = Field(default_factory=dict)
    # The controls each stage's calls ran under, observed (#366). The run-level
    # `controls_in_force` stays the answer to "is this review reproducible"; this
    # answers which stage made it not so, and which stages reasoned. Empty on a
    # run that made no completion call.
    stage_controls: dict[str, StageControls] = Field(default_factory=dict)
    # What obligation linking declined to ask about, and why (#259). `None` is
    # the positive claim that every admissible pair was asked — see
    # `LinkPrefilter` for why the zero case is not the same thing.
    link_prefilter: LinkPrefilter | None = None

    def determinism(self) -> Literal["pinned", "unpinned", "indeterminate"]:
        """Whether this run is reproducible, derived rather than stored.

        Derived for the same reason as `Review.evidence_tier_summary`: a stored
        copy alongside the controls it summarizes is a second source of truth
        that can drift. `indeterminate` is a real answer, not a fallback — with
        no observed call there is no evidence either way, and the uncertainty is
        first-class (§9.3).
        """
        if self.controls_in_force is None:
            return "indeterminate"
        requested = self.controls_requested
        honoured = self.controls_in_force
        for name in ("temperature", "seed"):
            asked = getattr(requested, name)
            if asked is not None and getattr(honoured, name) != asked:
                return "unpinned"
        return "pinned"


class ObligationChange(_Model):
    """How one obligation moved between a prior review and this one (M7.5)."""

    obligation_id: str
    description: str
    previous_coverage_status: str | None = None
    coverage_status: str | None = None
    previous_evidence_class: EvidenceClassification | None = None
    evidence_class: EvidenceClassification | None = None

    def closed_gap(self) -> bool:
        """Whether this movement is a gap closing — the §13.5 #9 outcome.

        Derived rather than stored, like `Review.evidence_tier_summary`: a stored
        flag beside the statuses it summarizes is a second source of truth.
        """
        was_gap = self.previous_coverage_status is not None and (
            self.previous_coverage_status != "addressed"
        )
        was_weak = self.previous_evidence_class in _WEAK_OR_MISSING_EVIDENCE
        now_addressed = self.coverage_status == "addressed"
        now_supported = self.evidence_class == "strongly_supported"
        return (was_gap and now_addressed) or (was_weak and now_supported)


class ReviewDelta(_Model):
    """What changed since the prior review this run built on (M7.5).

    Persisted rather than only rendered, so "the gap you were told about is now
    closed" is inspectable review state and not a sentence in a report that the
    next run forgets — the same reason open-question resolutions are stored.
    """

    prior_reviewed_revision: str
    previous_verdict: str | None = None
    verdict: str | None = None
    obligation_changes: list[ObligationChange] = Field(default_factory=list)
    carried_forward_obligation_ids: list[str] = Field(default_factory=list)

    def closed_gaps(self) -> list[ObligationChange]:
        return [change for change in self.obligation_changes if change.closed_gap()]


class Review(_Model):
    mode: str
    reviewed_revision: str
    provenance: ReviewProvenance | None = None
    task_source: TaskSource | None = None
    # Present only on an incremental re-run (M7.5); None on a first review.
    delta: ReviewDelta | None = None
    mandate: MandateInterpretation | None = None
    declaration: BuilderDeclaration | None = None
    change_set: ChangeSet | None = None
    obligation_map: list[Obligation] = Field(default_factory=list)
    # The obligations derivation produced, BEFORE de-duplication linked them
    # (#144). Provenance, not report content: no reader sees this, and the §16
    # report renders `obligation_map` alone.
    #
    # It is persisted because obligation determination is two stages now, and
    # determinism has to be checkable at each independently. `obligation_map` is
    # the product of both, so a movement in it is ambiguous on its own — did
    # derivation re-split a requirement, or did linking merge a different pair
    # over an unchanged derivation? Those are different defects owned by
    # different issues (#231 and #211), and one stored artifact cannot tell them
    # apart. Same reasoning DR-164 used to separate mapping from evidence
    # judgement, and the reason #182 and #183 are separate umbrellas: #167's
    # Gate 2 showed a byte-identical mapped set with a flipped judgement over it.
    derived_obligation_map: list[Obligation] = Field(default_factory=list)
    # The requirement -> obligation mapping (M1.2.r1). Persisted rather than
    # derived at render time: coverage of the MANDATE is a property of review
    # state, so every later stage and the rendered report read the same record
    # of which requirements produced nothing.
    requirement_map: RequirementMap | None = None
    # The mandate's units, the decision about each, and the claims built from
    # them (#436). Persisted so synthesis, the report and evaluation can read
    # which text fed the obligation set and which text was set aside as
    # background, with the model's reason for each.
    claim_set: ClaimSet | None = None
    # The obligations synthesis built from the claims (#437), before linking
    # merged any. Since #449 these are what `obligation_map` is built from.
    synthesized_obligations: list[Obligation] = Field(default_factory=list)
    # The claims synthesis cited in no obligation, each with its reason (#449).
    uncited_claims: list[UncitedClaim] = Field(default_factory=list)
    open_questions: list[OpenQuestion] = Field(default_factory=list)
    # One entry per obligation the enumeration stage was asked about (#313).
    # Advisory: nothing here reaches `completion` or any obligation's rating,
    # which is what makes #312's staged migration attributable — a rating that
    # moves while this is only being *recorded* has some other cause.
    #
    # An obligation with no entry at all is different from one with an empty
    # entry, and both occur: only a `requested_behavior` obligation is
    # enumerated (DR-437; a `test_deliverable` is about a test, which the
    # enumerator may not see, DR-313 decision 2), while an obligation
    # with no plausible static defect gets an entry whose `reason` says so.
    defect_sets: list[DefectSet] = Field(default_factory=list)
    # One entry per (defect, test) pair the stage judged, and one per pair the
    # prefilter kept out of the judged set (#314). Advisory for the same reason
    # `defect_sets` is: nothing here reaches `completion` or any obligation's
    # rating until #316 flips the source, so a rating that moves while these are
    # only being recorded has some other cause.
    #
    # Kept as two lists rather than one with a status, because a pair that was
    # never formed must stay distinguishable from both — an obligation whose
    # defect set is empty contributes no pairs at all, and that is not the same
    # claim as "judged and survives" or "excluded unjudged".
    pair_verdicts: list[PairVerdict] = Field(default_factory=list)
    unjudged_pairs: list[UnjudgedPair] = Field(default_factory=list)
    # One entry per defect the mutation stage was asked about (M8.4), holding the
    # edit that was injected and what became of it. Empty on every review that
    # did not run the tests, which is every review until the caller opts in.
    #
    # The injected text is here because DR-171 Decision 3 refuses to spend a
    # second model call confirming that the mutant really violates the
    # obligation — it would be judging its own output at the same tier as the
    # thing it checks. Recording exactly what was injected is the whole of what
    # replaces that, so a reader can disagree with a survival. Weaker than a
    # proof, and honest about being weaker.
    mutation_attempts: list[MutationAttempt] = Field(default_factory=list)
    # Candidate tests that took no part in any conclusion, and why. A test that
    # failed against the code as delivered tells nothing when it fails under an
    # injected defect, so it is excluded — and an exclusion nobody can see is
    # indistinguishable from a test that was never a candidate.
    set_aside_tests: list[SetAsideTest] = Field(default_factory=list)
    # Whether this review ran the project's tests, and why it decided that. The
    # decision is the review's own, not the operator's (the human's ruling of
    # 2026-09-18), and recording it is what makes "we did not run the tests"
    # distinguishable from "we ran them and found nothing". `None` on a review
    # recorded before the decision existed.
    execution_decision: ExecutionDecision | None = None
    findings: list[Finding] = Field(default_factory=list)
    recommendations: list[TestRecommendation] = Field(default_factory=list)
    # Criteria the recommendation stage was asked about and returned nothing for
    # (#275). A separate list rather than a status on `TestRecommendation`: a
    # prescription's fields are all required, and an entry with every one of
    # them blank is exactly the "indistinguishable from a complete answer"
    # failure the omission guard exists to prevent.
    unobtained_recommendations: list[UnobtainedRecommendation] = Field(default_factory=list)
    completion: CompletionResult | None = None
    limitations: list[str] = Field(default_factory=list)
    recommendation: str | None = None

    def to_canonical_json(self) -> str:
        """Byte-stable persisted form: identical review state serializes to
        identical bytes across runs (M0.5 acceptance). Distinct from the
        human-readable CLI report rendered in M0.6."""
        return canonical_json(self.to_dict())

    def evidence_tier_summary(self) -> dict[str, int]:
        """Tier counts derived from obligations/findings, not stored — the
        achieved tier lives on each Obligation/Finding; a separate stored
        copy here would be a second source of truth that can drift."""
        counts: dict[str, int] = {}
        for obligation in self.obligation_map:
            if obligation.achieved_evidence_tier is not None:
                key = obligation.achieved_evidence_tier.name
                counts[key] = counts.get(key, 0) + 1
        for finding in self.findings:
            key = finding.evidence_tier.name
            counts[key] = counts.get(key, 0) + 1
        return counts
