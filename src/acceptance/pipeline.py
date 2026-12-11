"""The assembled static review pipeline (M7.4).

ONE pipeline, called by both consumers — the CLI (`acceptance check`) and the
benchmark (`benchmark/coverage.py::classify_case`). Before this existed the two
had drifted badly: every capability from M4 onward (test discovery/mapping,
evidence extraction, discrimination, strength, declaration comparison,
recommendations, verdict) was wired only into the benchmark path, so the CLI —
the very command used to dogfood the tool against its own changes — still ran
the M3-era chain and could not show test evidence or a verdict at all. Sharing
one function makes that divergence impossible by construction rather than by
keeping two copies in step.

Order follows §10.1: decompose → discover/map tests → extract, discriminate,
and classify test evidence → implementation coverage → unrequested changes and
their dispositions → resolve open questions → recommendations → declaration
comparison → completion verdict.
"""

from __future__ import annotations

from pathlib import Path

from acceptance.change.context import retrieve_context
from acceptance.config import (
    DEFAULT_LINK_DISTANCE_THRESHOLD,
    DEFAULT_LINK_PAIR_BATCH_SIZE,
    ScopeExpansionPolicy,
    provenance_for,
)
from acceptance.coverage.classify import CoverageStatus, ImplementationCoverage, classify_coverage
from acceptance.coverage.declaration_comparison import (
    compare_declaration,
    declaration_mismatch_finding,
)
from acceptance.coverage.disposition import DispositionedChange, classify_dispositions
from acceptance.coverage.open_questions import (
    apply_open_question_resolutions,
    derive_obligations,
    resolve_open_questions,
)
from acceptance.coverage.recommendations import recommend_tests
from acceptance.coverage.unrequested import detect_unrequested_changes
from acceptance.defects.enumeration import enumerate_defects
from acceptance.defects.pair_mapping import (
    DEFAULT_TESTS_PER_BATCH,
    judge_pairs,
    requirement_text,
)
from acceptance.defects.pair_ranking import DEFAULT_STOP_AFTER_KILLS
from acceptance.defects.support import (
    apply_derived_support,
    derive_support,
    tests_to_obligations,
)
from acceptance.evidence.discovery import discover_tests
from acceptance.evidence.extraction import extract_test_evidence
from acceptance.evidence_tier import Component, EvidenceTier
from acceptance.jev import JevProvider
from acceptance.llm import ModelClient
from acceptance.mutation.agent import AgentDescriptorBuilder, make_agent
from acceptance.mutation.attempt import MutationAttempt
from acceptance.mutation.baseline import SetAsideTest, establish_baseline
from acceptance.mutation.descriptor import LiveDescriptorBuilder, from_mapping
from acceptance.mutation.region import regions_for
from acceptance.mutation.runner import run_mutations
from acceptance.mutation.settings import ExecutionSettings, decide_execution
from acceptance.mutation.verdicts import (
    pairs_not_worth_asking,
    remaining_defect_sets,
    verdicts_from,
)
from acceptance.mutation.verification import verify_attempts
from acceptance.requirement.claims import build_claims
from acceptance.requirement.declaration import declaration_absent_finding, parse_declaration
from acceptance.requirement.ledger import LedgerEntry
from acceptance.requirement.linking import link_synthesized_obligations
from acceptance.requirement.synthesis import synthesize
from acceptance.requirement.task_file import parse_task_file
from acceptance.rerun import (
    carried_recommendations,
    compute_delta,
    task_source_for,
)
from acceptance.review_state import (
    UNREQUESTED_CHANGE,
    UNUSABLE_ANSWER,
    ChangeSet,
    DefectSet,
    ExecutionDecision,
    Finding,
    Link,
    Obligation,
    OpenQuestion,
    PairVerdict,
    Review,
    UnrequestedChangeDisposition,
)
from acceptance.stage_outputs import (
    CoverageOutput,
    DeclarationOutput,
    DefectEnumerationOutput,
    DispositionOutput,
    ExecutionTierOutput,
    HeldBack,
    LinkingOutput,
    OpenQuestionOutput,
    RecommendationOutput,
    SupportDerivationOutput,
    SynthesisOutput,
    TestEvidenceOutput,
    UnrequestedOutput,
    VerdictOutput,
)
from acceptance.stages import StageLog
from acceptance.supplied_ids import UnusableAnswer, UnusableAnswerLog
from acceptance.verdict import derive_verdict

# Why a step held an obligation back, as its saved output records it (#455).
_NO_TESTS_OWED = "requires no test evidence"
_NO_CODE_OWED = "requires no code evidence"
_DERIVED_FROM_QUESTION = "derived from a resolved open question, so addressed by construction"

_SEVERITY_BY_STATUS = {
    CoverageStatus.NOT_ADDRESSED: "high",
    CoverageStatus.PARTIALLY_ADDRESSED: "medium",
    CoverageStatus.UNCLEAR: "low",
    CoverageStatus.REQUIRES_NON_CODE_EVIDENCE: "low",
}

# An in_service change is accepted; separable should be split; a risky one,
# whatever its disposition, demands scrutiny (DR-485) — so severity tracks the
# disposition and the risk label, not the change's raw kind.
_SEVERITY_BY_DISPOSITION = {
    UnrequestedChangeDisposition.IN_SERVICE: "low",
    UnrequestedChangeDisposition.SEPARABLE: "medium",
}
_RISKY_SEVERITY = "high"


def coverage_finding(obligation: Obligation, coverage: ImplementationCoverage) -> Finding:
    if coverage.diff_refs:
        links = [
            Link(kind="code", ref=f"{ref.file}#{ref.hunk_header}", text=coverage.rationale)
            for ref in coverage.diff_refs
        ]
    else:
        links = [Link(kind="requirement", ref=obligation.id, text=obligation.description)]
    return Finding(
        type="coverage_gap",
        severity=_SEVERITY_BY_STATUS[coverage.status],
        description=coverage.rationale,
        evidence_tier=EvidenceTier.STATIC,
        produced_by=Component.STATIC_ANALYZER,
        links=links,
        related_obligation=obligation.description,
    )


def _apply_indeterminate(
    obligations: list[Obligation], unusable: UnusableAnswerLog
) -> list[Obligation]:
    """Mark obligations whose judgment was never obtained as `indeterminate`.

    Only the evidence axis: `indeterminate` says "we did not obtain this
    judgment", which is exactly what an unusable answer means. `verdict.py`
    already routes it to `unable_to_determine` and lists it as an escalation
    candidate, so a review that could not read part of its own reviewer cannot
    come back clean.
    """
    if not unusable.indeterminate_obligations:
        return obligations
    return [
        obligation.model_copy(update={"evidence_class": "indeterminate"})
        if obligation.id in unusable.indeterminate_obligations
        else obligation
        for obligation in obligations
    ]


def _in_original_order(original: list[Obligation], updated: list[Obligation]) -> list[Obligation]:
    """Re-key `updated` back onto `original`'s order.

    Every stage that judges a SUBSET writes back by concatenation, which puts
    the held-out obligations last and reorders the report for no reason the
    reader can see. That mattered little when one derived-question obligation
    was held out; #266 holds out every obligation a stage does not apply to, so
    the report's numbering would otherwise reshuffle according to which stage
    ran. Order is the mandate's, throughout.
    """
    by_id = {obligation.id: obligation for obligation in updated}
    return [by_id.get(obligation.id, obligation) for obligation in original]


def unusable_answer_finding(answer: UnusableAnswer) -> Finding:
    """Name the stage and the id, so a reader can tell which judgment is missing.

    Deliberately not advisory. An unrequested change or a declaration overclaim
    is about the delivered work and leaves the verdict alone; this is about the
    review itself failing to answer a question it asked, which is precisely the
    thing a reader must not mistake for a clean result.
    """
    # `reason` is what distinguishes the cases, so it has to reach the reader.
    # Without it every unusable answer is described as an id "never supplied",
    # which is true only of the original case — it is already wrong for #204's
    # no-linking rejection, where the response minted the id itself, and
    # `UnusableAnswer.reason` exists precisely because "a reader seeing only
    # `field=obligation_id` could not tell what was wrong with it". A reader told
    # the wrong story about why a judgment is missing cannot act on it.
    if answer.reason:
        description = (
            f"The {answer.stage} stage has no usable judgment for "
            f"{answer.returned_id!r} ({answer.field!r}): {answer.reason}."
        )
    else:
        description = (
            f"The {answer.stage} stage returned {answer.returned_id!r} for "
            f"{answer.field!r}, which was never supplied to that call. The "
            "judgment it was meant to carry was not obtained."
        )
    return Finding(
        type=UNUSABLE_ANSWER,
        severity="major",
        description=description,
        evidence_tier=EvidenceTier.STATIC,
        produced_by=Component.STATIC_ANALYZER,
        links=[Link(kind="requirement", ref=answer.returned_id, text=answer.stage)],
    )


def unrequested_finding(dispositioned: DispositionedChange) -> Finding:
    change = dispositioned.change
    # Detection (`coverage/unrequested.py`) drops every change with no
    # resolvable hunk, so one cannot reach here. Fail loudly if it does:
    # skipping it would hide a change, risky or not, from the review and its
    # report, and a finding needs a link (Finding._require_at_least_one_link)
    # we would have to fabricate.
    if not change.diff_refs:
        raise ValueError(
            "an unrequested change with no diff location reached the findings; "
            "detection is expected to drop these"
        )
    return Finding(
        type=UNREQUESTED_CHANGE,
        severity=(
            _RISKY_SEVERITY
            if dispositioned.risky
            else _SEVERITY_BY_DISPOSITION[dispositioned.disposition]
        ),
        description=change.rationale,
        evidence_tier=EvidenceTier.STATIC,
        produced_by=Component.STATIC_ANALYZER,
        links=[
            Link(kind="code", ref=f"{ref.file}#{ref.hunk_header}", text=change.rationale)
            for ref in change.diff_refs
        ],
        disposition=dispositioned.disposition,
        risky=dispositioned.risky,
        risk_rationale=dispositioned.risk_rationale,
        recommended_action=dispositioned.recommendation,
    )


def _apply_coverage_status(
    obligations: list[Obligation], coverages: list[ImplementationCoverage]
) -> list[Obligation]:
    """Record each obligation's §9.2 coverage status AND the code regions that
    satisfy it, so the report can render the implementation-coverage axis
    faithfully instead of inferring it from which findings happen to exist —
    findings are lossy here (an `addressed` obligation produces none, and so
    does an unanalyzed one, yet they mean opposite things). Carrying the refs
    is what lets the review say *where* an obligation was satisfied, not just
    that it was."""
    coverage_by_id = {c.obligation_id: c for c in coverages}
    updated = []
    for obligation in obligations:
        coverage = coverage_by_id.get(obligation.id)
        updated.append(
            obligation.model_copy(
                update={
                    "coverage_status": coverage.status.value if coverage else None,
                    "coverage_refs": (
                        [f"{ref.file}#{ref.hunk_header}" for ref in coverage.diff_refs]
                        if coverage
                        else []
                    ),
                    # #153: what the completeness claim covered, for a boundary
                    # obligation confirmed by non-violation.
                    "scope_examined": (
                        [f"{ref.file}#{ref.hunk_header}" for ref in coverage.scope_examined]
                        if coverage
                        else []
                    ),
                }
            )
        )
    return updated


def _run_execution_tier(
    defect_sets: list[DefectSet],
    tests: list,
    change_set: ChangeSet,
    repo: Path,
    client: ModelClient,
    unusable: UnusableAnswerLog,
    execution: ExecutionSettings | None,
) -> tuple[list[MutationAttempt], list[PairVerdict], list[SetAsideTest], ExecutionDecision]:
    """Inject each enumerated defect and read who noticed, or decide not to.

    **The decision to run is the review's, not the caller's** (`decide_execution`,
    the human's ruling of 2026-09-18). It is returned so it can be recorded and
    rendered: a review that did not run the tests has to say so and say why,
    because that is a different fact from a run that found nothing.

    When it decides against, the attempts and verdicts are empty,
    `remaining_defect_sets` is then the identity, and the pipeline behaves
    exactly as it did before this stage existed. That is §8.3's graceful
    degradation reached with no separate mode, and it is the same property
    DR-171 Decision 7 relies on for a repository whose tests cannot run at all.

    A candidate test that fails against the code as delivered no longer stops
    anything: it is set aside and the rest carry on.
    """
    editable = sum(
        1
        for defect_set in (defect_sets or [])
        for defect in defect_set.defects
        if regions_for(defect, change_set)
    )
    decision = decide_execution(execution, editable)
    if not decision.run:
        return [], [], [], decision

    test_ids = [test.test_id for test in tests]
    baseline = establish_baseline(test_ids, repo, execution.sandbox)

    # No usable test means no mutant can be observed against anything, so every
    # descriptor built here would be paid for and thrown away. `run_mutations`
    # already refuses to inject in that case — but it is called AFTER the
    # descriptors are built, so its check saved nothing.
    #
    # This cost $0.2554 in 71 wasted calls on #45's own Gate 2, where the
    # control run produced no report at all. The unit test asserting that the
    # runner asks for no descriptor passed throughout, because the runner does
    # not ask for them; the pipeline does. That is precisely the shape CLAUDE.md
    # warns about — a helper with a good test that the pipeline does not use the
    # way the test assumes.
    if not baseline.usable_tests:
        attempts = run_mutations(
            defect_sets,
            change_set,
            repo,
            baseline,
            from_mapping({}),
            execution.sandbox,
            execution.max_edit_lines,
        )
        return attempts, [], baseline.set_aside, decision

    defects = [defect for defect_set in defect_sets for defect in defect_set.defects]
    regions_by_defect = {defect.id: regions_for(defect, change_set) for defect in defects}
    sources = _sources_for(regions_by_defect, repo)
    # M2.2's bounded retrieval, once for the change: each region's enclosing
    # definition and its in-repo callers. Both model calls in this tier read it.
    surrounding = retrieve_context(repo, change_set)
    # Live rather than built up front (#334): a defect's second candidate is
    # asked for with the first one's refusal shown, which exists only once the
    # runner has checked it. Only defects with a region are ever asked about —
    # the runner returns before building for one without — so no request is
    # spent on an absence defect, as before.
    builder = LiveDescriptorBuilder(client, surrounding)
    # #338. Asked only after every one-call candidate for a defect was set
    # aside, and only when configured; unconfigured, no agent is built and the
    # runner is called exactly as before.
    fallback = None
    if execution.agent is not None:
        fallback = AgentDescriptorBuilder(
            make_agent(execution.agent),
            client,
            repo,
            timeout_seconds=execution.agent.timeout_seconds,
            max_in_flight=execution.agent.max_in_flight,
        )
    attempts = run_mutations(
        defect_sets,
        change_set,
        repo,
        baseline,
        builder,
        execution.sandbox,
        execution.max_edit_lines,
        max_failing_fraction=execution.max_failing_fraction,
        breadth_floor=execution.breadth_floor,
        max_candidates=execution.max_candidates,
        fallback=fallback,
    )
    builder.record_unusable(unusable)
    # The tier gate's other half. Off by default: until the verifier is adopted,
    # no observed result is verified, so none reaches `DEFECT_KILLED` and every
    # defect still goes to the static judge (DR-171, revision of 2026-09-16).
    if execution.verify_edits:
        attempts = verify_attempts(attempts, defects, sources, client, surrounding)
    return attempts, verdicts_from(attempts, defect_sets), baseline.set_aside, decision


def _sources_for(regions_by_defect: dict, repo: Path) -> dict[str, str]:
    """The text at head of every file any defect's regions name.

    Read once here rather than per defect: at #316's scale 48 defects cite far
    fewer than 48 distinct files, and the descriptor calls are issued
    concurrently, so reading inside them would have several calls racing to read
    the same file.
    """
    sources: dict[str, str] = {}
    for regions in regions_by_defect.values():
        for region in regions:
            if region.path in sources:
                continue
            target = repo / region.path
            if target.is_file():
                sources[region.path] = target.read_text(encoding="utf-8")
    return sources


def run_review(
    task_text: str,
    change_set: ChangeSet,
    repo: Path,
    client: ModelClient,
    reviewed_revision: str,
    declaration_text: str | None = None,
    policy: ScopeExpansionPolicy = ScopeExpansionPolicy.STRICT,
    tests_per_batch: int = DEFAULT_TESTS_PER_BATCH,
    stop_after_kills: int | None = DEFAULT_STOP_AFTER_KILLS,
    link_pair_batch_size: int = DEFAULT_LINK_PAIR_BATCH_SIZE,
    link_distance_threshold: float | None = DEFAULT_LINK_DISTANCE_THRESHOLD,
    task_identifier: str = "<inline>",
    prior: Review | None = None,
    ledger_prior: LedgerEntry | None = None,
    ledger_sink: list | None = None,
    execution: ExecutionSettings | None = None,
    jev: JevProvider | None = None,
    stages: StageLog | None = None,
) -> Review:
    """Run the full static review pipeline and return the assembled Review.

    `jev` replaces the provider the pair judge asks first (#385), for tests;
    `None` calls Jev itself, recorded and replayed through `client`.

    Every step runs inside `stages.stage(...)`, named from `acceptance.stages`
    (#453), so each is timed and counted whether or not it calls a model.
    `stages` is the run record's log; without one the steps are timed into a
    log nobody reads, which is what the benchmark gets.

    With `prior`, this is an incremental re-run (M7.5): obligations the new work
    could not have affected keep their prior judgments and the per-obligation
    model stages are asked only about the rest. Decomposition is deliberately
    NOT skipped — the same task text hashes to the same request, so it replays
    from its transcript at no cost, and re-running it keeps the obligation set
    derived from one place rather than two.
    """
    # One log for the whole run: every stage that asks the model to echo back an
    # id we supplied reports the ids it could not honour here (#163). Built
    # before the first such stage, which is decomposition — it supplies the
    # requirement ids.
    unusable = UnusableAnswerLog()
    log = stages if stages is not None else StageLog()

    with log.stage("task file parsing") as step:
        parsed = parse_task_file(task_text)
        step.produced(parsed_block_count(parsed))
        step.output(parsed)
    # Claims (#436): every unit of the mandate, decided as background or not,
    # and a verbatim claim from each one that is not.
    with log.stage("unit classification") as step:
        claim_set = build_claims(parsed, client, unusable)
        step.given(len(claim_set.units))
        step.produced(len(claim_set.claims))
        step.output(claim_set)
    # Synthesis (#437): the obligation set built from those claims. Since #449
    # it is THE obligation set; nothing derives obligations per requirement.
    with log.stage("synthesis") as step:
        step.given(len(claim_set.claims))
        synthesis = synthesize(claim_set, client, unusable)
        step.produced(len(synthesis.obligations))
        step.output(SynthesisOutput(obligations=synthesis.obligations, uncited=synthesis.uncited))
    # Linking stays as residual de-duplication (design §5 step 8), labelled by
    # claim. `ledger_prior` is a DIFFERENT kind of prior from `prior` above, and
    # the two are deliberately not merged: `prior` is a stored Review, selected by
    # git ancestry, carrying JUDGEMENTS; `ledger_prior` is a ledger entry named by
    # the operator. Since #449 it carries merge decisions, defect sets and pair
    # verdicts, each keyed on content, and no longer the obligation set (#443
    # rebuilds that carry over claims).
    with log.stage("obligation linking") as step:
        step.given(len(synthesis.obligations))
        linked = link_synthesized_obligations(
            synthesis.obligations,
            client,
            unusable,
            link_pair_batch_size,
            link_distance_threshold,
            ledger_prior,
        )
        step.produced(len(linked.obligations))
        step.output(
            LinkingOutput(obligations=linked.obligations, merge_decisions=linked.merge_decisions)
        )
    # No stage raises a question about the mandate until #439, so this is empty;
    # resolution below still runs, so the path is in place when one does.
    decomposition_questions: list[OpenQuestion] = []

    # Open-question resolution runs HERE, ahead of every judging stage, because
    # a question the diff resolves yields an obligation (#214) and that
    # obligation has to be mapped, judged and rated like any other. Run after
    # the evidence stages — where it sat until #214 — it would produce an
    # obligation nothing had judged, which is the silence the change exists to
    # remove. It depends only on the questions and the diff, so it is free to
    # move.
    with log.stage("open-question judgment") as step:
        step.given(len(decomposition_questions))
        if not decomposition_questions:
            step.skipped("no open questions were raised")
        resolutions = resolve_open_questions(decomposition_questions, change_set, client, unusable)
        open_questions = apply_open_question_resolutions(decomposition_questions, resolutions)
        question_obligations = derive_obligations(open_questions, resolutions)
        step.produced(len(question_obligations))
        step.output(
            OpenQuestionOutput(
                open_questions=open_questions,
                resolutions=resolutions,
                obligations=question_obligations,
            )
        )
    derived_ids = {obligation.id for obligation in question_obligations}
    obligations = linked.obligations + question_obligations

    # Only obligations that REQUIRE test evidence reach the stages that gather
    # it (#266). Previously every obligation did, and the ones no test could
    # ever bear on were filtered out three stages later, at the recommendation
    # step — after the mapper had already chosen among them and the strength
    # classifier had already rated them. Two costs, both observed: the mapper
    # picked between obligations that were never candidates, and ratings were
    # produced for obligations whose ratings the report then discarded, which
    # surfaced as rating movement nobody could explain.
    #
    # The split sits above enumeration, which is one of those stages (#327): a
    # defect set for a criterion owed no test is read by nothing — support and
    # recommendation both filter on this predicate — so enumerating one is a
    # model call per criterion for records nobody consumes. The split depends on
    # the decomposition alone, so enumeration still sees no test.
    needs_tests = [o for o in obligations if o.required_evidence.requires_tests]
    no_tests = [o for o in obligations if not o.required_evidence.requires_tests]

    # Defect enumeration runs HERE, before test discovery, and the position is
    # the point (#313). The stage must never see a test — a denominator chosen
    # by something that can see what is already covered drifts toward it, and a
    # thin enumeration then earns a strong rating (#252). Running it before any
    # test has been discovered makes that structural rather than a promise: at
    # this line there is no test evidence in existence for it to be handed.
    #
    # Advisory in this milestone. Nothing below reads `defect_sets`, and no
    # verdict or rating depends on it. That is DR-312 decision 5's staged
    # migration: landing enumeration beside the existing chain rather than in
    # place of it is what lets a later rating movement be attributed to one
    # cause instead of three.
    with log.stage("defect enumeration") as step:
        step.given(len(needs_tests))
        if not needs_tests:
            step.skipped("no obligation requires test evidence")
        defect_sets = enumerate_defects(
            needs_tests,
            change_set,
            client,
            unusable,
            prior=list(ledger_prior.defect_sets) if ledger_prior is not None else None,
        )
        step.produced(_defect_count(defect_sets))
        step.output(
            DefectEnumerationOutput(
                defect_sets=defect_sets,
                held_back=[HeldBack(obligation_id=o.id, reason=_NO_TESTS_OWED) for o in no_tests],
            )
        )

    # Every obligation reaches every stage below (#293). There used to be a
    # narrowing here — `obligations_to_rederive`, which dropped any obligation
    # none of whose cited files the change touched, for BOTH review axes at once.
    # That predicate is gone, and so is the rating carry that replaced it: the
    # test-evidence class is derived arithmetic over pair verdicts now (#316), so
    # every criterion is classified on every run and there is nothing left here
    # to decide about reuse. What carries is one level down — the defect set and
    # the pair verdict, each on its own content digest (DR-312 decision 6).
    #
    # The rule that governed this is not gone, only relocated: if stage 1's
    # output moved, an unchanged id may now stand for a different set of merged
    # requirements, so no stored judgement about it can be trusted (#144). The
    # ledger enforces it for the parts that still carry.

    with log.stage("test discovery") as step:
        step.given(len(change_set.files))
        discovered = discover_tests(repo, change_set)
        step.produced(len(discovered.tests))
        step.output(discovered)

    # Pair judgement runs HERE — after discovery, because it needs the tests, and
    # before the mapping chain below only so a reader meets the two questions in
    # the order #312 replaces them. It could sit anywhere after this line: nothing
    # below reads `pair_mapping`, and nothing in it reads the mapping chain.
    #
    # SHADOW, and that is the whole point of this milestone (#314). The verdicts
    # are recorded and reported; no rating, recommendation or completion verdict
    # is derived from them until #316 flips the source. DR-312 decision 5's
    # reasoning: land it beside the existing chain and a carry defect shows as a
    # discrepancy against a stable baseline, land it in place of the chain and an
    # unexpected rating has three candidate causes and nothing to attribute it to.
    # The execution tier runs HERE, BEFORE the static pair judgement, and the
    # order is the whole point of M8.4 (DR-171 Decision 7, revised 2026-09-14).
    # The original decision had injection "overwrite" static verdicts, which
    # means judging all 23,808 pairs by model and then discarding the answers
    # execution supersedes — paying the pair stage's $6.02 in full and adding
    # the test runs on top. Inverted, the model is asked only about what
    # execution could not settle.
    #
    # Off unless the caller opted in: §8.3 makes execution conditional on a
    # feasibility probe, and #42 (M8.1) is that probe and does not exist yet.
    with log.stage("execution tier") as step:
        step.given(_defect_count(defect_sets))
        attempts, executed_verdicts, set_aside_tests, execution_decision = _run_execution_tier(
            defect_sets, discovered.tests, change_set, repo, client, unusable, execution
        )
        if not execution_decision.run:
            step.skipped(execution_decision.reason)
        step.produced(len(attempts))
        step.output(
            ExecutionTierOutput(
                decision=execution_decision,
                attempts=attempts,
                verdicts=executed_verdicts,
                set_aside=set_aside_tests,
            )
        )

    with log.stage("defect-to-test pair mapping") as step:
        remaining = remaining_defect_sets(attempts, defect_sets)
        step.given(_defect_count(remaining))
        pair_mapping = judge_pairs(
            # Only the defects injection could not reach. The FULL `defect_sets` still
            # goes to `derive_support` below, so a criterion's denominator is
            # unchanged — what shrinks is the question put to the model, not the bar.
            remaining,
            discovered.tests,
            change_set,
            client,
            repo=repo,
            tests_per_batch=tests_per_batch,
            unusable=unusable,
            prior=list(ledger_prior.pair_verdicts) if ledger_prior is not None else None,
            # The second, weaker use of the run above (#340). `remaining_defect_sets`
            # removes whole defects and needs a VERIFIED edit to do it; this removes
            # individual pairs and needs only an observed one, because what it
            # produces is not a verdict. The two are deliberately separate arguments:
            # collapsing them would let an unverified edit do a verified edit's job.
            skipped=pairs_not_worth_asking(attempts)
            if (execution is not None and execution.route_pairs)
            else None,
            # #348: within whatever pairs the two filters above leave, walk each
            # defect's tests in similarity order and stop once it is covered. It
            # composes with them rather than replacing either — they decide which
            # pairs reach the judge, this decides the order and where to stop.
            stop_after_kills=stop_after_kills,
            # Both judges are shown the requirement a defect threatens (#385).
            requirements={o.id: requirement_text(o) for o in needs_tests},
            jev=jev,
        )
        step.produced(len(pair_mapping.verdicts))
        step.output(pair_mapping)
    # One list, two provenances. `PairVerdict.tier` is what tells them apart, and
    # `derive_support` reduces both with the same arithmetic — which is what
    # keeps the rating a single implementation rather than a static one and an
    # executed one that can drift.
    verdicts = executed_verdicts + pair_mapping.verdicts

    # Handed back rather than written here: the pipeline does not own the run id,
    # the parent pointer or the file, and a stage that wrote to disk on the way
    # past would make the benchmark's own runs leave ledger entries behind.
    #
    # Handed back HERE rather than after enumeration, which is where it used to
    # sit, because the entry now carries the pair verdicts as well and they do
    # not exist until the line above. One hand-back, so a caller cannot write an
    # entry holding half of what the run produced — the same reason it moved off
    # linking when #313 added the defect sets.
    if ledger_sink is not None:
        ledger_sink.append((linked.merge_decisions, defect_sets, verdicts))

    # The rating, derived rather than judged (#316). Three stages used to stand
    # here — map tests to criteria, judge whether they discriminate, classify the
    # strength — and all three are gone. What replaces them is arithmetic over
    # records this run already holds: the ways a change could fail each criterion
    # (#313) and whether each candidate test would fail on each of them (#314).
    #
    # No model call, so no seed, no transcript and no draw. A rating that moves
    # between two runs now has a moved input behind it, which is what makes a
    # movement attributable at all (#150).
    #
    # The rating carry is gone with them, and that is DR-312 decision 6 rather
    # than an omission: the parts that carry are the defect set and the pair
    # verdict, and the class over them is "free arithmetic over carried parts",
    # always recomputed. #292's anchored re-judgement is retired for the same
    # reason — it existed to stop a re-asked judge moving a rating for no reason,
    # and nothing is re-asked.
    with log.stage("support derivation") as step:
        step.given(len(needs_tests))
        support = derive_support(needs_tests, defect_sets, verdicts, pair_mapping.unjudged)
        needs_tests = apply_derived_support(needs_tests, support)
        obligations = _in_original_order(obligations, needs_tests + no_tests)
        # After the derivation, deliberately: an obligation whose judgment was
        # never obtained must not carry a class inferred from its absence. A
        # re-run cannot improve a judgment it did not re-examine, and neither can
        # a first run claim one it never made.
        obligations = _apply_indeterminate(obligations, unusable)
        step.produced(len(support))
        step.output(SupportDerivationOutput(support=support, obligations=obligations))

    # Still extracted, and still structural. The declaration comparison below
    # reads it, so it outlives the two stages that used to (#316). Its criterion
    # links are the derived edge now — test → defect → obligation — rather than
    # the retired mapping stage's answer.
    with log.stage("test evidence extraction") as step:
        step.given(len(discovered.tests))
        test_evidence = extract_test_evidence(
            repo, discovered.tests, change_set, tests_to_obligations(support)
        )
        step.produced(len(test_evidence))
        step.output(TestEvidenceOutput(evidence=test_evidence))

    # A derived obligation is `addressed` by construction — its resolution had
    # to cite the hunks that answer the question, so the code is already located
    # and asking the coverage stage whether it exists is a category error. It is
    # held out of both the call and the write-back, since `_apply_coverage_status`
    # nulls the status of any obligation it has no record for.
    #
    # An obligation that requires no CODE evidence is held out for the same
    # reason from the other direction (#266): asking whether the change
    # addresses something the change was never asked to contain produces a
    # verdict about nothing.
    def _classifiable(obligation: Obligation) -> bool:
        return obligation.id not in derived_ids and obligation.required_evidence.requires_code

    with log.stage("coverage classification") as step:
        to_classify = [o for o in obligations if _classifiable(o)]
        held_out = [o for o in obligations if not _classifiable(o)]
        step.given(len(to_classify))
        if not to_classify:
            step.skipped("no obligation requires code evidence")
        coverages = classify_coverage(to_classify, change_set, client, unusable)
        obligations = _in_original_order(
            obligations, _apply_coverage_status(to_classify, coverages) + held_out
        )
        step.produced(len(coverages))
        step.output(
            CoverageOutput(
                coverages=coverages,
                held_back=[
                    HeldBack(
                        obligation_id=o.id,
                        reason=_DERIVED_FROM_QUESTION if o.id in derived_ids else _NO_CODE_OWED,
                    )
                    for o in held_out
                ],
                obligations=obligations,
            )
        )
    with log.stage("unrequested-change detection") as step:
        step.given(len(obligations))
        unrequested = detect_unrequested_changes(obligations, change_set, client, unusable)
        step.produced(len(unrequested))
        step.output(UnrequestedOutput(changes=unrequested))
    with log.stage("disposition judgment") as step:
        step.given(len(unrequested))
        if not unrequested:
            step.skipped("no unrequested change was detected")
        dispositioned = classify_dispositions(
            unrequested, obligations, coverages, change_set, policy, client
        )
        step.produced(len(dispositioned))
        step.output(DispositionOutput(dispositioned=dispositioned))
    with log.stage("test recommendation") as step:
        step.given(len(obligations))
        prescribed = recommend_tests(
            obligations, defect_sets, pair_mapping.verdicts, change_set, client, unusable
        )
        recommendations = prescribed.recommendations
        # Re-applied after the recommendation stage, not only before it (#275).
        # The first call above runs at strength time, and an obligation this
        # stage was asked about and got no answer for is marked `indeterminate`
        # here — after that first pass. Without the second application the mark
        # would be recorded in the log and never reach the obligation, so the
        # verdict would read the strength the classifier assigned and come back
        # clean over a prescription nobody obtained.
        obligations = _apply_indeterminate(obligations, unusable)
        if prior is not None:
            # No findings are carried any more, and that is a consequence of
            # #293 rather than an omission. Findings here are coverage findings,
            # and coverage is now classified for every obligation on every run —
            # so there is no obligation this run failed to re-examine, and
            # nothing whose gap could be silently dropped. The wholesale
            # `merge_carried_forward` that used to do this had nothing left to
            # carry once that narrowing went.
            #
            # Recommendations are the exception, and since #316 they are carried
            # on the DEFECT axis. Every criterion is classified on every run now
            # and every uncovered defect is prescribed for on every run, so the
            # case this used to cover — a criterion keeping a stored rating and
            # therefore never asked about — no longer exists. What is left is a
            # defect the stage asked about and got no answer for (#275); the
            # prior run's prescription for that same defect is still the right
            # instruction, and without this one omitted answer would delete a
            # still-open instruction from the report.
            prescribed_ids = {recommendation.defect_id for recommendation in recommendations}
            recommendations = recommendations + [
                recommendation
                for recommendation in carried_recommendations(prior, prescribed.unobtained)
                if recommendation.defect_id not in prescribed_ids
            ]
        step.produced(len(recommendations))
        step.output(
            RecommendationOutput(
                prescribed=prescribed,
                carried=recommendations[len(prescribed.recommendations) :],
                obligations=obligations,
            )
        )

    with log.stage("declaration comparison") as step:
        if declaration_text is not None:
            declaration = parse_declaration(declaration_text)
            step.given(len(obligations))
            mismatches = compare_declaration(
                declaration, obligations, change_set, test_evidence, client
            )
            step.produced(len(mismatches))
        else:
            declaration = None
            mismatches = []
            step.skipped("no declaration was supplied")
        step.output(DeclarationOutput(declaration=declaration, mismatches=mismatches))

    with log.stage("verdict") as step:
        obligations_by_id = {obligation.id: obligation for obligation in obligations}
        findings = [
            coverage_finding(obligations_by_id[coverage.obligation_id], coverage)
            for coverage in coverages
            if coverage.status != CoverageStatus.ADDRESSED
        ]
        findings.extend(unrequested_finding(change) for change in dispositioned)
        findings.extend(unusable_answer_finding(answer) for answer in unusable.answers)
        if declaration is not None:
            findings.extend(declaration_mismatch_finding(m) for m in mismatches)
        else:
            findings.append(declaration_absent_finding())
        step.given(len(findings))

        completion = derive_verdict(
            obligations, findings, open_questions, claim_set, synthesis.uncited
        )
        delta = None
        if prior is not None:
            delta = compute_delta(prior, obligations, completion.verdict.value)

        review = Review(
            mode="local",
            reviewed_revision=reviewed_revision,
            task_source=task_source_for(task_text, task_identifier),
            delta=delta,
            # Stamped here, at the end, rather than accepted from the caller:
            # only after the calls have run does the client know which
            # determinism controls the provider honoured (#160).
            provenance=provenance_for(client),
            obligation_map=obligations,
            # Synthesis's output before linking, kept as provenance (#144). No
            # reader sees it; it is what makes a movement in `obligation_map`
            # attributable to synthesis or to linking rather than ambiguous
            # between them.
            derived_obligation_map=synthesis.obligations,
            claim_set=claim_set,
            synthesized_obligations=synthesis.obligations,
            uncited_claims=synthesis.uncited,
            open_questions=open_questions,
            defect_sets=defect_sets,
            # Both provenances, in one list, distinguished by `PairVerdict.tier`.
            # Storing only the judged half would leave a stored review unable to
            # reproduce its own rating, since the executed verdicts are what
            # several criteria rest on.
            pair_verdicts=verdicts,
            unjudged_pairs=pair_mapping.unjudged,
            mutation_attempts=attempts,
            set_aside_tests=set_aside_tests,
            execution_decision=execution_decision,
            change_set=change_set,
            declaration=declaration,
            findings=findings,
            recommendations=recommendations,
            unobtained_recommendations=prescribed.unobtained,
            completion=completion,
        )
        step.produced(1)
        # The whole Review is saved by the step that stores it; this step's own
        # file is what it derived.
        step.output(VerdictOutput(findings=findings, completion=completion, delta=delta))
    return review


def parsed_block_count(parsed) -> int:
    """How many blocks the task file parse routed, across all its fields."""
    return sum(
        len(blocks)
        for blocks in (
            parsed.behavior,
            parsed.constraints,
            parsed.scope_exclusions,
            parsed.completion_expectations,
            parsed.context,
            parsed.unclaimed,
        )
    )


def _defect_count(defect_sets: list[DefectSet]) -> int:
    return sum(len(defect_set.defects) for defect_set in defect_sets)
