"""Mandate coverage bounds the completion verdict (#214), measured over claims (#449).

The defect #214 fixed: text of the mandate that produced no obligation reached
none of `derive_verdict`'s inputs, so a decomposer that dropped requirements
scored *better*. Since #449 the measure is over claims (`docs/DR-449-uncited-
claims.md`): a claim no obligation cites is disclosed, and it bounds the verdict
only when synthesis gave no reason for leaving it uncited.

The tests of obligations derived from resolved open questions stay here: they
are #214's other half and still reach the verdict through the same path.
"""

from __future__ import annotations

import pytest

from acceptance.coverage.open_questions import (
    OpenQuestionResolution,
    derive_obligations,
    derived_obligation_id,
)
from acceptance.coverage.prompt import DiffRef
from acceptance.review_state import (
    Claim,
    ClaimSet,
    CompletionVerdict,
    MandateUnit,
    Obligation,
    ObligationType,
    OpenQuestion,
    Reference,
    Review,
    UncitedClaim,
    UnitDecision,
)
from acceptance.source_ref import TextSpan
from acceptance.verdict import assess_mandate_coverage, derive_verdict


def _span(text: str = "some mandate text") -> TextSpan:
    return TextSpan(start=0, end=len(text), text=text)


def _claims(*texts: str, background: int = 0) -> ClaimSet:
    """A claim set with one claim per text, plus `background` units set aside."""
    units = [
        MandateUnit(
            id=f"unit-{n:02d}",
            line=n,
            span=_span(text),
            decision=UnitDecision.FEEDS,
        )
        for n, text in enumerate(texts, start=1)
    ] + [
        MandateUnit(
            id=f"unit-{n:02d}",
            line=n,
            span=_span("how things are today"),
            decision=UnitDecision.BACKGROUND,
        )
        for n in range(len(texts) + 1, len(texts) + 1 + background)
    ]
    claims = [
        Claim(id=f"claim-{n:02d}", unit_id=f"unit-{n:02d}", line=n, span=_span(text))
        for n, text in enumerate(texts, start=1)
    ]
    return ClaimSet(units=units, claims=claims)


def _obligation(
    obligation_id: str,
    *claim_ids: str,
    evidence_class: str | None = "strongly_supported",
) -> Obligation:
    return Obligation(
        id=obligation_id,
        description=f"description for {obligation_id}",
        type=ObligationType.REQUESTED_BEHAVIOR,
        importance="normal",
        explicit=True,
        observable_behavior=f"behavior for {obligation_id}",
        claims=[Reference(kind="claim", id=cid) for cid in (claim_ids or ("claim-01",))],
        evidence_class=evidence_class,
        coverage_status="addressed",
    )


def _reason(claim_id: str, reason: str = "An aside about the codebase.") -> UncitedClaim:
    return UncitedClaim(claim_id=claim_id, reason=reason)


def _resolution(question_id: str, behavior: str, *, resolved: bool = True, cited: bool = True):
    return OpenQuestionResolution(
        question_id=question_id,
        resolved=resolved,
        rationale="what the diff shows",
        diff_refs=[DiffRef(file="pkg.py", hunk_header="0")] if cited else [],
        implemented_behavior=behavior,
    )


def _question(question_id: str, importance: str = "normal") -> OpenQuestion:
    return OpenQuestion(
        id=question_id,
        question=f"question {question_id}?",
        importance=importance,
        source_spans=[_span("the ambiguous text")],
    )


# --- a claim left uncited with a reason does not count against coverage -----


def test_an_uncited_claim_with_a_reason_does_not_count_against_coverage():
    """The reason is a decision synthesis made and stated, so it is taken at
    face value, as #214 took a requirement declined with a reason."""
    claim_set = _claims("Export dates in UTC.", "See the wiki for history.")

    coverage = assess_mandate_coverage(
        claim_set, [_obligation("o1", "claim-01")], [_reason("claim-02")]
    )

    assert coverage.declined_claims == ["claim-02"]
    assert coverage.uncited_claims == []
    assert coverage.complete is True


def test_a_reason_is_not_re_judged_even_when_the_claim_reads_like_a_requirement():
    """The discriminating version of the test above: the claim is a plain,
    checkable statement, so only an implementation that takes the stated
    reason at face value credits it."""
    claim_set = _claims("Export dates in UTC.", "Amounts are rounded to two decimal places.")

    coverage = assess_mandate_coverage(
        claim_set,
        [_obligation("o1", "claim-01")],
        [_reason("claim-02", "Restates claim-01; adds no separate expectation.")],
    )

    assert coverage.declined_claims == ["claim-02"]
    assert coverage.complete is True


def test_a_review_whose_only_uncited_claim_has_a_reason_stays_positive():
    claim_set = _claims("Export dates in UTC.", "See the wiki for history.")

    result = derive_verdict(
        [_obligation("o1", "claim-01")], [], [], claim_set, [_reason("claim-02")]
    )

    assert result.verdict is CompletionVerdict.NO_MATERIAL_GAPS
    assert result.mandate_coverage.complete is True


def test_background_units_are_disclosed_and_never_bound():
    claim_set = _claims("Export dates in UTC.", background=2)

    result = derive_verdict([_obligation("o1", "claim-01")], [], [], claim_set)

    assert result.verdict is CompletionVerdict.NO_MATERIAL_GAPS
    assert result.mandate_coverage.background_units == 2


# --- a claim cited by none and given no reason bounds the verdict -----------


def test_a_claim_cited_by_none_with_no_reason_prevents_a_positive_verdict():
    claim_set = _claims("Export dates in UTC.", "Amounts are rounded to two decimal places.")

    result = derive_verdict([_obligation("o1", "claim-01")], [], [], claim_set)

    assert result.verdict is CompletionVerdict.UNABLE_TO_DETERMINE
    assert result.mandate_coverage.uncited_claims == ["claim-02"]
    assert "claim-02" in result.rationale
    assert "no reason was given" in result.rationale


def test_a_claim_cited_by_a_merged_obligation_counts_as_cited():
    """Linking keeps the union of a cluster's claims, so coverage read over the
    final set sees a claim the absorbed obligation cited."""
    claim_set = _claims("Export dates in UTC.", "Dates end in Z.")

    coverage = assess_mandate_coverage(claim_set, [_obligation("o1", "claim-01", "claim-02")])

    assert coverage.uncited_claims == []
    assert coverage.judged_claims == 2


# --- coverage is recorded, and only ever bounds -------------------------------


def test_identical_evidence_with_different_coverage_differs_in_the_result():
    obligations = [_obligation("o1", "claim-01")]

    full = derive_verdict(obligations, [], [], _claims("Export dates in UTC."))
    partial = derive_verdict(obligations, [], [], _claims("Export dates in UTC.", "Round amounts."))

    assert full != partial
    assert full.verdict is CompletionVerdict.NO_MATERIAL_GAPS
    assert partial.verdict is CompletionVerdict.UNABLE_TO_DETERMINE


def test_coverage_is_recorded_even_when_complete():
    result = derive_verdict([_obligation("o1", "claim-01")], [], [], _claims("Export dates."))

    assert result.mandate_coverage is not None
    assert result.mandate_coverage.total_claims == 1
    assert result.mandate_coverage.judged_claims == 1


def test_a_shortfall_never_improves_an_already_negative_verdict():
    weak = [_obligation("o1", "claim-01", evidence_class="unsupported")]

    result = derive_verdict(weak, [], [], _claims("Export dates in UTC.", "Round amounts."))

    assert result.verdict is CompletionVerdict.INCOMPLETE
    assert any("Mandate coverage" in limitation for limitation in result.limitations)


@pytest.mark.parametrize(
    "evidence_class, expected",
    [
        ("strongly_supported", CompletionVerdict.NO_MATERIAL_GAPS),
        ("unsupported", CompletionVerdict.INCOMPLETE),
    ],
)
def test_dropping_a_claim_never_produces_a_better_verdict(evidence_class, expected):
    """#214's defect, over claims: a synthesis that silently drops a claim must
    score worse, never better."""
    claim_set = _claims("Export dates in UTC.", "Round amounts.")
    kept = [
        _obligation("o1", "claim-01", evidence_class=evidence_class),
        _obligation("o2", "claim-02", evidence_class=evidence_class),
    ]
    dropped = kept[:1]

    with_all = derive_verdict(kept, [], [], claim_set)
    with_dropped = derive_verdict(dropped, [], [], claim_set)

    assert with_all.verdict is expected
    assert with_dropped.verdict is not CompletionVerdict.NO_MATERIAL_GAPS
    assert with_dropped.mandate_coverage.judged_claims < with_all.mandate_coverage.judged_claims


def test_the_report_states_the_same_coverage_the_result_carries():
    """Recorded on the result AND stated in the report, each uncited claim named
    with its line and its reason, or the absence of one."""
    from acceptance.report import render_report

    claim_set = _claims("Export dates in UTC.", "See the wiki.", "Round amounts.")
    uncited = [_reason("claim-02", "A reference for the reader.")]
    obligations = [_obligation("o1", "claim-01")]
    completion = derive_verdict(obligations, [], [], claim_set, uncited)
    review = Review(
        mode="local",
        reviewed_revision="deadbeef",
        obligation_map=obligations,
        claim_set=claim_set,
        uncited_claims=uncited,
        completion=completion,
    )

    rendered = render_report(review)

    assert "Mandate coverage: 1 of 3 claims cited by an obligation" in rendered
    assert "1 cited by none, with a reason" in rendered
    assert "1 cited by none, with no reason (claim-03) — this bounds the verdict" in rendered
    assert "claim-02 (line 2): See the wiki." in rendered
    assert "reason: A reference for the reader." in rendered
    assert "reason: (none given)" in rendered
    assert "claims: claim-01 (line 1)" in rendered


def test_no_claim_set_leaves_the_verdict_untouched():
    result = derive_verdict([_obligation("o1")], [], [])

    assert result.verdict is CompletionVerdict.NO_MATERIAL_GAPS
    assert result.mandate_coverage is None


# --- a resolved question yields a derived obligation (#214) -------------------


def test_a_resolved_question_yields_an_obligation_stating_the_chosen_behavior():
    derived = derive_obligations(
        [_question("q-1")], [_resolution("q-1", "Retries use exponential backoff.")]
    )

    assert len(derived) == 1
    assert derived[0].description == "Retries use exponential backoff."
    assert derived[0].observable_behavior == "Retries use exponential backoff."
    assert derived[0].explicit is False


def test_a_derived_obligation_is_addressed_and_cites_what_resolved_it():
    derived = derive_obligations(
        [_question("q-1")], [_resolution("q-1", "Retries use exponential backoff.")]
    )

    assert derived[0].coverage_status == "addressed"
    assert derived[0].coverage_refs == ["pkg.py#0"]
    assert derived[0].source_spans


def test_an_unresolved_question_yields_no_obligation():
    derived = derive_obligations(
        [_question("q-1")], [_resolution("q-1", "", resolved=False, cited=False)]
    )

    assert derived == []


def test_a_resolution_without_a_citation_yields_no_obligation():
    derived = derive_obligations(
        [_question("q-1")], [_resolution("q-1", "Retries use backoff.", cited=False)]
    )

    assert derived == []


def test_a_derived_obligation_id_is_stable_across_runs():
    first = derive_obligations([_question("q-1")], [_resolution("q-1", "Retries use backoff.")])
    second = derive_obligations([_question("q-1")], [_resolution("q-1", "Retries use backoff.")])

    assert first[0].id == second[0].id == derived_obligation_id("q-1")


def test_an_untested_derived_obligation_prevents_a_positive_verdict():
    derived = derive_obligations(
        [_question("q-1")], [_resolution("q-1", "Retries use exponential backoff.")]
    )
    derived[0] = derived[0].model_copy(update={"evidence_class": "unsupported"})

    result = derive_verdict(
        [_obligation("o1", "claim-01"), *derived],
        [],
        [_question("q-1").model_copy(update={"resolved": True})],
        _claims("Export dates in UTC."),
    )

    assert result.verdict is CompletionVerdict.INCOMPLETE
    assert derived[0].id in result.rationale
