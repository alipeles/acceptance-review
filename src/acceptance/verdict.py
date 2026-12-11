"""Completion verdict derivation (M7.2, §10.1 step 11, §3.7).

Rolls the findings up into one overall result:
no-material-gaps / incomplete / needs-clarification / needs-non-code-review /
unable-to-determine.

This is a **deterministic, pure function of the findings** — never a model
call. The headline result is the product's most consequential output, so it
must be auditable: it traces to the exact obligations/findings that produced
it, not a free-text conclusion a model asserted (§13.6, "no free-text
conclusions"). "Trying harder" on a hard case belongs upstream — resolving an
`indeterminate` finding via deeper retrieval or execution raises its evidence,
and then this same function re-derives cleanly. `escalation_candidates` names
exactly where that extra effort would matter, so the seam for a future
"try harder" loop is explicit while the rollup stays a stable function.

Materiality is strict here: any coverage gap or any non-strong test evidence
blocks a positive verdict ("positive results are bounded," §3.7 — decision A).
Severity/importance-weighted materiality (a low-severity gap on a normal-
importance obligation counting as immaterial) is a deliberate future
refinement, not built now.

Advisory findings never move the verdict: an `unrequested_change` (real code,
scored on its own axis) and a `declaration_mismatch` (a bogus claim about
undone work) are flagged but do not block acceptance of the delivered change
(DR-081, issue #31) — so a change whose obligations are all strongly supported
is `no_material_gaps` even alongside an advisory declaration overclaim.

One exception (DR-485): an unrequested change labelled **risky** blocks a
positive verdict. It turns what would have been `no_material_gaps` into
`needs_non_code_review`, because whether a risky change was wanted is a
question of intent that neither the code nor the tests can settle — a test can
be edited to expect the new behaviour — so a human has to look. A verdict that
is already negative is left as it is; the risky change is still listed among
the findings.
"""

from __future__ import annotations

from collections.abc import Sequence

from acceptance.review_state import (
    UNREQUESTED_CHANGE,
    ClaimSet,
    CompletionResult,
    CompletionVerdict,
    Finding,
    MandateCoverage,
    Obligation,
    OpenQuestion,
    RequiredEvidence,
    UncitedClaim,
)

# §9.3 classes that are a real evidence gap short of strong support (decision A).
_WEAK_EVIDENCE = {"partially_supported", "nominally_supported", "unsupported"}

_POSITIVE_CAVEAT = (
    "No material gaps found at the achievable evidence tier — not proof of "
    "correctness. The full application was not independently executed (§3.7)."
)
_STATIC_CAVEAT = (
    "Judgments are static inferences unless a higher tier is recorded; the "
    "full application was not independently executed."
)


def assess_mandate_coverage(
    claim_set: ClaimSet | None,
    obligations: list[Obligation],
    uncited_claims: Sequence[UncitedClaim] = (),
) -> MandateCoverage | None:
    """How much of the mandate this review was able to judge (#214, #449).

    Measured over claims (`docs/DR-449-uncited-claims.md`), and decided from
    citations and stated reasons, never from reading a claim's text:

    - cited by an obligation in the final set: judged.
    - cited by none, with a reason synthesis gave: **taken at face value** and
      disclosed, as a requirement declined with a reason was. Whether the reason
      was CORRECT is decomposition quality; re-judging it here would put a
      second, weaker synthesizer inside the verdict.
    - cited by none and given no reason: the review cannot speak to it and
      nothing says why. This bounds the verdict.

    Read over the FINAL obligations, after linking: a merge keeps the union of
    the cluster's claims, so linking can never make a claim look uncited.
    """
    if claim_set is None or not claim_set.claims:
        return None

    cited = {ref.id for obligation in obligations for ref in obligation.claims}
    with_reason = {entry.claim_id for entry in uncited_claims}
    declined: list[str] = []
    silent: list[str] = []
    for claim in claim_set.claims:
        if claim.id in cited:
            continue
        (declined if claim.id in with_reason else silent).append(claim.id)

    return MandateCoverage(
        total_claims=len(claim_set.claims),
        declined_claims=declined,
        uncited_claims=silent,
        background_units=sum(1 for unit in claim_set.units if not unit.feeds),
    )


def derive_verdict(
    obligations: list[Obligation],
    findings: list[Finding],
    open_questions: list[OpenQuestion],
    claim_set: ClaimSet | None = None,
    uncited_claims: Sequence[UncitedClaim] = (),
) -> CompletionResult:
    """Deterministically roll the review up into one completion verdict."""
    coverage = assess_mandate_coverage(claim_set, obligations, uncited_claims)
    if not obligations:
        return _bounded(
            CompletionResult(
                verdict=CompletionVerdict.UNABLE_TO_DETERMINE,
                rationale="No obligations were derived from the task; nothing to assess.",
                limitations=[_STATIC_CAVEAT],
            ),
            coverage,
        )

    gap_obligations = {
        finding.related_obligation
        for finding in findings
        if finding.type == "coverage_gap" and finding.related_obligation is not None
    }

    material_gaps: list[str] = []
    weak_evidence: list[str] = []
    non_code: list[str] = []
    indeterminate: list[str] = []
    code_only: list[str] = []
    for obligation in obligations:
        if obligation.description in gap_obligations:
            material_gaps.append(obligation.id)  # code missing/partial — a coverage gap
            continue
        if obligation.required_evidence is RequiredEvidence.NEITHER:
            # The repository cannot settle this one at all (#266). Neither axis
            # applies, so neither can clear it — it is routed to the same
            # non-code review as `requires_other_evidence`, which is the honest
            # answer and never a pass.
            non_code.append(obligation.id)
            continue
        if not obligation.required_evidence.requires_tests:
            code_only.append(obligation.id)
            # #153: the test-evidence axis does not apply, so no value on it —
            # including None — is a gap. It still reached the coverage-gap check
            # above, which is the axis that DOES apply: a breached boundary is a
            # material gap like any other. Skipping the whole obligation instead
            # would make an exclusion unfalsifiable.
            #
            # #266: such an obligation is SATISFIED once the code evidence is in,
            # not unmeasured. Its evidence requirement was decided deliberately
            # and recorded with a reason, so there is nothing left outstanding —
            # `indeterminate` would say the review failed to judge something it
            # in fact judged.
            continue
        evidence = obligation.evidence_class
        if evidence == "requires_other_evidence":
            non_code.append(obligation.id)
        elif evidence in _WEAK_EVIDENCE:
            weak_evidence.append(obligation.id)  # present but non-discriminating tests
        elif evidence == "indeterminate" or evidence is None:
            indeterminate.append(obligation.id)
        # strongly_supported -> no gap

    unresolved = [q.id for q in open_questions if not q.resolved]
    risky = _risky_changes(findings)

    # Precedence: an unresolved material ambiguity undermines every other
    # judgment, so it comes first; a definite gap (code or evidence) outranks
    # mere uncertainty (indeterminate); advisory findings never appear here,
    # except a risky unrequested change, which only blocks the positive verdict.
    if unresolved:
        return _bounded(
            CompletionResult(
                verdict=CompletionVerdict.NEEDS_CLARIFICATION,
                rationale=(
                    f"{len(unresolved)} open question(s) remain unresolved by the diff; "
                    "the delivered behavior cannot be judged until they are answered."
                ),
                limitations=[_STATIC_CAVEAT],
                escalation_candidates=indeterminate,
            ),
            coverage,
        )
    if material_gaps or weak_evidence:
        return _bounded(
            CompletionResult(
                verdict=CompletionVerdict.INCOMPLETE,
                rationale=_incomplete_rationale(material_gaps, weak_evidence),
                limitations=[_STATIC_CAVEAT],
                escalation_candidates=indeterminate,
            ),
            coverage,
        )
    if non_code:
        return _bounded(
            CompletionResult(
                verdict=CompletionVerdict.NEEDS_NON_CODE_REVIEW,
                rationale=(
                    f"{len(non_code)} obligation(s) require evidence the code and tests "
                    "cannot provide (docs, runtime, or deploy behavior)."
                    + (f" {_risky_rationale(risky)}" if risky else "")
                ),
                limitations=[_STATIC_CAVEAT],
                escalation_candidates=indeterminate,
            ),
            coverage,
        )
    if indeterminate:
        return _bounded(
            CompletionResult(
                verdict=CompletionVerdict.UNABLE_TO_DETERMINE,
                rationale=(
                    f"{len(indeterminate)} obligation(s) could not be classified from static "
                    "evidence; deeper retrieval or execution would be needed to decide."
                ),
                limitations=[_STATIC_CAVEAT],
                escalation_candidates=indeterminate,
            ),
            coverage,
        )
    if risky:
        # DR-485: every obligation is met, but a risky unrequested change still
        # needs a human to decide whether it was wanted.
        return _bounded(
            CompletionResult(
                verdict=CompletionVerdict.NEEDS_NON_CODE_REVIEW,
                rationale=_risky_rationale(risky),
                limitations=[_STATIC_CAVEAT],
            ),
            coverage,
        )
    # Only the obligations the test-evidence axis applies to can be described as
    # test-supported. Saying "every obligation" while a boundary was confirmed by
    # the absence of work would claim discriminating tests that do not and cannot
    # exist — the §3.7 bound on positive results, applied to the sentence itself.
    if code_only:
        rationale = (
            f"{len(obligations) - len(code_only)} obligation(s) addressed and strongly "
            f"supported by discriminating tests; {len(code_only)} boundary "
            "obligation(s) confirmed from code evidence, which is the only kind "
            "that applies to them."
        )
    else:
        rationale = "Every obligation is addressed and strongly supported by discriminating tests."
    return _bounded(
        CompletionResult(
            verdict=CompletionVerdict.NO_MATERIAL_GAPS,
            rationale=rationale,
            limitations=[_POSITIVE_CAVEAT],
        ),
        coverage,
    )


def _bounded(result: CompletionResult, coverage: MandateCoverage | None) -> CompletionResult:
    """Record mandate coverage on the result, and let a shortfall CAP it (#214).

    Applied after the derivation above rather than as another branch inside it,
    which is what makes "a decomposer that drops requirements scores worse,
    never better" true mechanically instead of by inspection. A bound can only
    ever move the verdict away from `no_material_gaps`; it can never move one
    toward it, and it never re-orders the existing precedence. Dropping a
    requirement therefore cannot launder a known gap into a softer-sounding
    result — an `incomplete` review stays `incomplete` and gains a disclosure.

    The shortfall lands on `unable_to_determine` because that is already what
    this function returns when NO obligations were derived. That is this same
    rule at its limit, so generalizing from "covered none of the mandate" to
    "covered part of it" keeps one meaning rather than inventing a second, and
    it matches the standing invariant that uncertainty is first-class: a
    requirement the review could not judge is uncertainty, not a pass.

    The figure is recorded on EVERY result, including complete ones. Two reviews
    with identical obligation-level evidence and different mandate coverage must
    not be the same result, and when both would otherwise be positive the enum
    alone cannot express that.
    """
    if coverage is None:
        return result
    result = result.model_copy(update={"mandate_coverage": coverage})
    if coverage.complete:
        return result

    shortfall = _shortfall(coverage)
    if result.verdict is CompletionVerdict.NO_MATERIAL_GAPS:
        return result.model_copy(
            update={
                "verdict": CompletionVerdict.UNABLE_TO_DETERMINE,
                "rationale": (
                    f"{result.rationale} But {shortfall} — so the review speaks to part "
                    "of the mandate only, and cannot report that it found no material "
                    "gaps."
                ),
                "limitations": [_STATIC_CAVEAT],
            }
        )
    # Already non-positive: the bound changes nothing about the verdict, but the
    # shortfall is still disclosed. Suppressing it because the verdict was
    # negative anyway would hide it exactly when the review is being revised.
    return result.model_copy(
        update={"limitations": [*result.limitations, f"Mandate coverage: {shortfall}."]}
    )


def _shortfall(coverage: MandateCoverage) -> str:
    return (
        f"{len(coverage.uncited_claims)} of {coverage.total_claims} claim(s) of the "
        "mandate are cited by no obligation and no reason was given "
        f"({', '.join(coverage.uncited_claims)})"
    )


def _incomplete_rationale(material_gaps: list[str], weak_evidence: list[str]) -> str:
    parts = []
    if material_gaps:
        parts.append(
            f"{len(material_gaps)} obligation(s) not fully implemented ({', '.join(material_gaps)})"
        )
    if weak_evidence:
        parts.append(
            f"{len(weak_evidence)} obligation(s) with non-discriminating test evidence "
            f"({', '.join(weak_evidence)})"
        )
    return "; ".join(parts) + "."


def _risky_changes(findings: list[Finding]) -> list[str]:
    """The location of each unrequested change labelled risky (DR-485)."""
    return [
        ", ".join(link.ref for link in finding.links)
        for finding in findings
        if finding.type == UNREQUESTED_CHANGE and finding.risky
    ]


def _risky_rationale(risky: list[str]) -> str:
    return (
        f"{len(risky)} unrequested change(s) labelled risky ({'; '.join(risky)}); "
        "whether they were wanted cannot be settled by the code or the tests, so a "
        "human must review them."
    )
