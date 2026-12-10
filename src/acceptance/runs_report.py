"""The Report tab's structures (#462): a run's review, or its obligation breakdown.

Built from the same structures the CLI prints from, so the viewer shows nothing
the CLI cannot and says it in the same words:

- a `check` run's stored `Review`, which `report.render_report` reads. Every
  wording the report attaches to a stored value (a rating's denominator, "not
  required — <reason>", the scope a boundary was examined over, each trailing
  section) is produced here by the very function `render_report` calls, so the
  two cannot drift apart. Stored values (a verdict, a rating, a coverage
  status, a limitation) are carried as stored and never rephrased.
- a `decompose` run's saved unit classification, synthesis and linking outputs,
  which `cli.render_synthesis` prints from.

Nothing here reads a run directory. `acceptance.runs.Runs.report` reads the
files and hands the parsed models to the two builders below, so this module has
no way to see anything the read layer did not.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from acceptance.evidence_tier import EvidenceTier
from acceptance.mutation.attempt import MutationOutcomeKind
from acceptance.report import (
    _already_present_block,
    _defect_block,
    _delta_block,
    _denominator,
    _examined_claim,
    _mandate_coverage_block,
    _mutation_block,
    _not_required,
    _pair_block,
    _set_aside_block,
    render_report,
)
from acceptance.review_state import (
    DECLARATION_ABSENT,
    DECLARATION_MISMATCH,
    UNREQUESTED_CHANGE,
    UNUSABLE_ANSWER,
    ClaimSet,
    Finding,
    MandateCoverage,
    Obligation,
    OpenQuestion,
    Review,
    TestRecommendation,
    UncitedClaim,
    UnitDecision,
    UnobtainedRecommendation,
)
from acceptance.stages import stage_for_call

# ---------------------------------------------------------------------------
# A check run: the review.
# ---------------------------------------------------------------------------


class ClaimLine(BaseModel):
    """A claim an obligation cites, with the line it starts on when the review
    holds the claim (`render_report` prints `claim-04 (line 6)`)."""

    id: str
    line: int | None = None


class ReportObligation(BaseModel):
    """One obligation as `render_report` prints it, field by field.

    `evidence_class`, `coverage_status` and `achieved_evidence_tier` are the
    stored values. `denominator`, `not_required` and `examined` are the words
    `render_report` puts beside them, from the same functions.
    """

    number: int
    id: str
    description: str
    claims: list[ClaimLine] = Field(default_factory=list)
    carried_forward_from: str | None = None
    required_evidence: str
    requires_code: bool
    requires_tests: bool
    # `report._not_required`: "not required — <reason>", for an axis not owed.
    not_required: str
    coverage_status: str | None = None
    coverage_refs: list[str] = Field(default_factory=list)
    satisfied_by_absence: bool = False
    # `report._examined_claim`, for an obligation satisfied by absence.
    examined: str | None = None
    evidence_class: str | None = None
    enumerated_defects: int = 0
    covered_defects: int = 0
    # `report._denominator`, without its leading " — "; empty when unrated.
    denominator: str = ""
    # The stored tier by name, as `render_report` prints it in `[tier: ...]`.
    achieved_evidence_tier: str | None = None
    test_evidence: list[str] = Field(default_factory=list)
    recommendation: TestRecommendation | None = None
    unobtained: UnobtainedRecommendation | None = None
    # Named by the verdict as where more effort could move it.
    escalation_candidate: bool = False


class ReportFinding(BaseModel):
    """One finding the review holds, stored as is, and where to drill into it.

    `printed` is whether `render_report` prints it: today only unrequested
    changes reach the printed report. `obligation_id` is the obligation it is
    about, matched on the stored `related_obligation` (which holds an id, or
    for a coverage gap the obligation's description). `stage` is the step of
    the run that decided it.
    """

    finding: Finding
    printed: bool
    obligation_id: str | None = None
    stage: str | None = None


class ReportQuestion(BaseModel):
    question: OpenQuestion
    # The task-file line its first quoted span starts on, when the task is held.
    line: int | None = None


class ReportSection(BaseModel):
    """One of the report's trailing sections, as `render_report` prints it.

    `title` is its heading without the colon and `lines` the rest, both from
    the function `render_report` calls for it. `summary` is the viewer's short
    count of what it holds, so a long section can start folded.
    """

    key: str
    title: str
    lines: list[str] = Field(default_factory=list)
    summary: str = ""
    # The report says a person has to check what this section asserts.
    needs_human_review: bool = False


class ReviewReport(BaseModel):
    verdict: str | None = None
    rationale: str | None = None
    limitations: list[str] = Field(default_factory=list)
    escalation_candidates: list[str] = Field(default_factory=list)
    mandate_coverage: MandateCoverage | None = None
    # `report._mandate_coverage_block`, as printed; empty when it prints none.
    mandate_coverage_lines: list[str] = Field(default_factory=list)
    # The lowest stored tier among the obligations owed a test, by name.
    lowest_tier: str | None = None
    obligations: list[ReportObligation] = Field(default_factory=list)
    findings: list[ReportFinding] = Field(default_factory=list)
    open_questions: list[ReportQuestion] = Field(default_factory=list)
    sections: list[ReportSection] = Field(default_factory=list)
    # `render_report(review)`, the §16 report exactly as `check` prints it.
    printed: str


# Most important first. A severity the pipeline does not write sorts last.
SEVERITY_ORDER: tuple[str, ...] = ("critical", "major", "high", "medium", "low")

_FINDING_STAGES = {
    "coverage_gap": "coverage classification",
    UNREQUESTED_CHANGE: "unrequested-change detection",
    DECLARATION_ABSENT: "declaration comparison",
    DECLARATION_MISMATCH: "declaration comparison",
}


def _tier(tier: EvidenceTier | int | None) -> str | None:
    if tier is None:
        return None
    return EvidenceTier(tier).name.lower().replace("_", "-")


def _finding_stage(finding: Finding) -> str | None:
    if finding.type == UNUSABLE_ANSWER:
        # The stage's call label is the link's text (`unusable_answer_finding`).
        for link in finding.links:
            step = stage_for_call(link.text or "")
            if step is not None:
                return step.name
        return None
    return _FINDING_STAGES.get(finding.type, "verdict")


def _finding_obligation(finding: Finding, obligations: list[Obligation]) -> str | None:
    related = finding.related_obligation
    if related is None:
        return None
    for obligation in obligations:
        if related in (obligation.id, obligation.description):
            return obligation.id
    return None


def _report_obligation(
    number: int,
    obligation: Obligation,
    claim_set: ClaimSet | None,
    recommendation: TestRecommendation | None,
    unobtained: UnobtainedRecommendation | None,
    escalation: set[str],
) -> ReportObligation:
    lines = {claim.id: claim.line for claim in claim_set.claims} if claim_set else {}
    denominator = _denominator(obligation)
    return ReportObligation(
        number=number,
        id=obligation.id,
        description=obligation.description,
        claims=[ClaimLine(id=ref.id, line=lines.get(ref.id)) for ref in obligation.claims],
        carried_forward_from=obligation.carried_forward_from,
        required_evidence=obligation.required_evidence.value,
        requires_code=obligation.required_evidence.requires_code,
        requires_tests=obligation.required_evidence.requires_tests,
        not_required=_not_required(obligation),
        coverage_status=obligation.coverage_status,
        coverage_refs=list(obligation.coverage_refs),
        satisfied_by_absence=obligation.satisfied_by_absence,
        examined=_examined_claim(obligation.scope_examined)
        if obligation.satisfied_by_absence and not obligation.coverage_refs
        else None,
        evidence_class=obligation.evidence_class,
        enumerated_defects=obligation.enumerated_defects,
        covered_defects=obligation.covered_defects,
        denominator=denominator.removeprefix(" — "),
        achieved_evidence_tier=_tier(obligation.achieved_evidence_tier),
        test_evidence=list(obligation.test_evidence),
        recommendation=recommendation,
        unobtained=unobtained,
        escalation_candidate=obligation.id in escalation,
    )


def _section(key: str, block: list[str], summary: str, *, human: bool = False) -> ReportSection:
    return ReportSection(
        key=key,
        title=block[0].removesuffix(":"),
        lines=block[1:],
        summary=summary,
        needs_human_review=human,
    )


def _plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def _sections(review: Review) -> list[ReportSection]:
    """The report's trailing sections, in `render_report`'s order, each only
    when `render_report` prints it."""
    sections: list[ReportSection] = []
    if review.defect_sets:
        defects = sum(len(s.defects) for s in review.defect_sets)
        sections.append(
            _section(
                "defects",
                _defect_block(review.defect_sets, review),
                f"{_plural(defects, 'defect')} across "
                f"{_plural(len(review.defect_sets), 'obligation')}",
            )
        )
    if review.unjudged_pairs:
        defects = len({p.defect_id for p in review.unjudged_pairs})
        sections.append(
            _section(
                "unjudged",
                _pair_block(review),
                f"{_plural(len(review.unjudged_pairs), 'pair')}, {_plural(defects, 'defect')}",
            )
        )
    if review.execution_decision is not None:
        decision = review.execution_decision
        sections.append(
            _section(
                "execution",
                ["Running the project's tests:", f"  {decision.reason}"],
                "ran" if decision.run else "not run",
            )
        )
    if review.mutation_attempts:
        outcomes: dict[str, int] = {}
        for attempt in review.mutation_attempts:
            outcomes[attempt.outcome.value] = outcomes.get(attempt.outcome.value, 0) + 1
        sections.append(
            _section(
                "mutation",
                _mutation_block(review),
                " · ".join(
                    [_plural(len(review.mutation_attempts), "defect")]
                    + [f"{n} {name}" for name, n in outcomes.items()]
                ),
            )
        )
    present = [
        a for a in review.mutation_attempts if a.outcome is MutationOutcomeKind.ALREADY_PRESENT
    ]
    if present:
        sections.append(
            _section(
                "already-present",
                _already_present_block(review),
                _plural(len(present), "defect"),
                human=True,
            )
        )
    if review.set_aside_tests:
        sections.append(
            _section(
                "set-aside",
                _set_aside_block(review),
                _plural(len(review.set_aside_tests), "test"),
            )
        )
    if review.delta is not None:
        delta = review.delta
        closed = len(delta.closed_gaps())
        moved = len(delta.obligation_changes) - closed
        sections.append(_section("delta", _delta_block(delta), f"{closed} closed, {moved} moved"))
    return sections


def _line(text: str | None, start: int) -> int | None:
    if text is None or start > len(text):
        return None
    return text.count("\n", 0, start) + 1


def review_report(review: Review, task_text: str | None = None) -> ReviewReport:
    """What the Report tab shows for a `check` run, from its stored review."""
    completion = review.completion
    escalation = set(completion.escalation_candidates) if completion else set()
    by_obligation = {r.obligation_id: r for r in review.recommendations}
    unobtained = {r.obligation_id: r for r in review.unobtained_recommendations}
    obligations = [
        _report_obligation(
            number,
            obligation,
            review.claim_set,
            by_obligation.get(obligation.id),
            unobtained.get(obligation.id),
            escalation,
        )
        for number, obligation in enumerate(review.obligation_map, start=1)
    ]
    tested = [
        o.achieved_evidence_tier
        for o in review.obligation_map
        if o.required_evidence.requires_tests and o.achieved_evidence_tier is not None
    ]
    findings = [
        ReportFinding(
            finding=finding,
            printed=finding.type == UNREQUESTED_CHANGE,
            obligation_id=_finding_obligation(finding, review.obligation_map),
            stage=_finding_stage(finding),
        )
        for finding in review.findings
    ]
    rank = {severity: i for i, severity in enumerate(SEVERITY_ORDER)}
    findings.sort(key=lambda f: rank.get(f.finding.severity, len(rank)))
    source = (
        task_text
        if task_text is not None
        else (review.task_source.text if review.task_source is not None else None)
    )
    return ReviewReport(
        verdict=completion.verdict.value if completion else None,
        rationale=completion.rationale if completion else None,
        limitations=list(completion.limitations) if completion else [],
        escalation_candidates=list(completion.escalation_candidates) if completion else [],
        mandate_coverage=completion.mandate_coverage if completion else None,
        mandate_coverage_lines=_mandate_coverage_block(
            review.claim_set, completion.mandate_coverage, review.uncited_claims
        )
        if review.claim_set is not None and completion is not None
        else [],
        lowest_tier=_tier(min(tested)) if tested else None,
        obligations=obligations,
        findings=findings,
        open_questions=[
            ReportQuestion(
                question=q,
                line=_line(source, q.source_spans[0].start) if q.source_spans else None,
            )
            for q in review.open_questions
        ],
        sections=_sections(review),
        printed=render_report(review),
    )


# ---------------------------------------------------------------------------
# A decompose run: the obligation breakdown.
# ---------------------------------------------------------------------------


class BreakdownClaim(BaseModel):
    id: str
    unit_id: str
    line: int
    text: str
    # The obligations, after linking, that cite it, in obligation order.
    cited_by: list[str] = Field(default_factory=list)


class BreakdownUnit(BaseModel):
    """One unit of the mandate with the model's decision and reason, as the
    unit classification step saved it."""

    id: str
    line: int
    heading: str | None = None
    text: str
    decision: str
    reason: str = ""
    # False when the answer did not decide this unit exactly once; it then
    # feeds claims by default.
    decided: bool = True


class BreakdownObligation(BaseModel):
    id: str
    description: str
    observable_behavior: str
    type: str
    explicit: bool
    required_evidence: str
    required_evidence_reason: str = ""
    satisfied_by_absence: bool = False
    claims: list[str] = Field(default_factory=list)


class Breakdown(BaseModel):
    """A decompose run's obligations with the claims each cites, and every unit
    of the mandate that did not become a claim, with its reason.

    The same parts `cli.render_synthesis` prints: obligations after linking,
    the claims no obligation cites (with a reason, and without), and the units
    set aside as background; then the units the model marked unsure, and any
    unit its answer did not decide.
    """

    obligations: list[BreakdownObligation] = Field(default_factory=list)
    claims: list[BreakdownClaim] = Field(default_factory=list)
    # How many obligations synthesis gave before linking merged any.
    synthesized: int = 0
    # Claims no obligation cites, with the reason synthesis gave.
    declined: list[UncitedClaim] = Field(default_factory=list)
    # Claims no obligation cites and synthesis gave no reason for.
    silent: list[str] = Field(default_factory=list)
    background: list[BreakdownUnit] = Field(default_factory=list)
    unsure: list[BreakdownUnit] = Field(default_factory=list)
    undecided: list[BreakdownUnit] = Field(default_factory=list)
    # The steps each part was read from.
    sources: dict[str, str] = Field(default_factory=dict)


def _unit(unit) -> BreakdownUnit:
    return BreakdownUnit(
        id=unit.id,
        line=unit.line,
        heading=unit.heading,
        text=unit.span.text,
        decision=unit.decision.value,
        reason=unit.reason,
        decided=unit.decided,
    )


def breakdown(
    claim_set: ClaimSet,
    synthesized: list[Obligation],
    obligations: list[Obligation],
    uncited: list[UncitedClaim],
    sources: dict[str, str] | None = None,
) -> Breakdown:
    """The obligation breakdown from a decompose run's saved outputs."""
    cited: dict[str, list[str]] = {}
    for obligation in obligations:
        for ref in obligation.claims:
            cited.setdefault(ref.id, []).append(obligation.id)
    reasons = {entry.claim_id: entry for entry in uncited}
    return Breakdown(
        obligations=[
            BreakdownObligation(
                id=o.id,
                description=o.description,
                observable_behavior=o.observable_behavior,
                type=o.type.value,
                explicit=o.explicit,
                required_evidence=o.required_evidence.value,
                required_evidence_reason=o.required_evidence_reason,
                satisfied_by_absence=o.satisfied_by_absence,
                claims=[ref.id for ref in o.claims],
            )
            for o in obligations
        ],
        claims=[
            BreakdownClaim(
                id=c.id, unit_id=c.unit_id, line=c.line, text=c.text, cited_by=cited.get(c.id, [])
            )
            for c in claim_set.claims
        ],
        synthesized=len(synthesized),
        declined=[reasons[c.id] for c in claim_set.claims if c.id not in cited and c.id in reasons],
        silent=[c.id for c in claim_set.claims if c.id not in cited and c.id not in reasons],
        background=[_unit(u) for u in claim_set.units if u.decision is UnitDecision.BACKGROUND],
        unsure=[_unit(u) for u in claim_set.units if u.decision is UnitDecision.UNSURE],
        undecided=[
            _unit(u)
            for u in claim_set.units
            if not u.decided and u.decision is not UnitDecision.UNSURE
        ],
        sources=sources or {},
    )


# ---------------------------------------------------------------------------
# What the read layer returns.
# ---------------------------------------------------------------------------


class ReportView(BaseModel):
    """`Runs.report`: a run's review, or its breakdown, or why it has neither.

    `review` is set for a run that saved a review (`check`); `breakdown` for a
    run that saved its synthesis and linking outputs and no review
    (`decompose`). `missing` says why neither is there, in words.
    """

    run_id: str
    command: str
    status: str
    review: ReviewReport | None = None
    breakdown: Breakdown | None = None
    missing: str | None = None


__all__ = [
    "SEVERITY_ORDER",
    "Breakdown",
    "BreakdownClaim",
    "BreakdownObligation",
    "BreakdownUnit",
    "ClaimLine",
    "ReportFinding",
    "ReportObligation",
    "ReportQuestion",
    "ReportSection",
    "ReportView",
    "ReviewReport",
    "breakdown",
    "review_report",
]
