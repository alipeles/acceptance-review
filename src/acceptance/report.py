"""§16 CLI report rendering (M0.6 skeleton; filled in and restructured by M7.4).

Renders a Review as a numbered, per-obligation report: each obligation is a
block carrying BOTH review axes beneath it — code evidence (§9.2, "does the
code respond") and test evidence (§9.3, "do the tests discriminate"). Grouping
by obligation keeps a criterion's two axes together, where a flat pair of
sections made the reader join them by eye.

Every line is numbered so a reader can refer to one precisely ("evidence 2.3",
"unrequested change 1"). Numbering is positional within a report — for a
stable cross-run handle, obligations also carry their `id` in the data model.

Status is stated in words, not symbols, and every evidence line carries its
§8.1 tier: a static inference is never presented as execution-confirmed.
"""

from __future__ import annotations

from acceptance.evidence_tier import EvidenceTier
from acceptance.mutation.attempt import MutationAttempt, MutationOutcomeKind, RepairCorroboration
from acceptance.review_state import (
    UNREQUESTED_CHANGE,
    ClaimSet,
    CompletionVerdict,
    DefectSet,
    MandateCoverage,
    Obligation,
    Review,
    TestRecommendation,
    UncitedClaim,
    UnjudgedCause,
    UnjudgedPair,
    UnobtainedRecommendation,
)

_EMPTY = "  (none)"
_NO_CODE = "(no corresponding change)"
_NO_TESTS = "(no mapped test)"


def _not_required(obligation: Obligation) -> str:
    """The "this axis was not owed" line, with the reason that justifies it.

    Deliberately not phrased as an absence. "(no mapped test)" under such an
    obligation would read as a gap (#153), and "not applicable" on its own is an
    assertion a reader cannot argue with — which is what makes an incorrect one
    invisible. The reason is the argument (#266), so a reader who believes a test
    IS owed here has a specific sentence to disagree with.
    """
    reason = obligation.required_evidence_reason.strip()
    return f"not required — {reason}" if reason else "not required"


def _examined_claim(scope_examined: list[str]) -> str:
    """The non-violation claim, stated over the scope it actually covered.

    Names the number of changes and files compared rather than asserting
    "everything": the change set is itself filtered, so "everything" would claim
    more than was inspected. With nothing examined there is no claim to make —
    an empty diff cannot evidence non-violation, and saying so is the honest
    answer rather than a vacuous pass.
    """
    if not scope_examined:
        return "(no changes were examined — non-violation is not established)"
    files = {ref.split("#", 1)[0] for ref in scope_examined}
    changes = "change" if len(scope_examined) == 1 else "changes"
    file_word = "file" if len(files) == 1 else "files"
    return (
        f"examined {len(scope_examined)} {changes} across {len(files)} {file_word}; "
        "none breaches this boundary"
    )


def render_report(review: Review) -> str:
    lines: list[str] = [f"Task completion: {_completion_status(review)}", ""]

    completion = review.completion
    if completion is not None and completion.rationale:
        lines.append(completion.rationale)
        lines.append("")

    lines.append("Obligations:")
    if review.obligation_map:
        by_obligation = {rec.obligation_id: rec for rec in review.recommendations}
        unobtained = {rec.obligation_id: rec for rec in review.unobtained_recommendations}
        reasons = _coverage_reasons(review)
        present = _present_by_obligation(review)
        for index, obligation in enumerate(review.obligation_map, start=1):
            lines.append("")
            lines.extend(
                _obligation_block(
                    index,
                    obligation,
                    review.claim_set,
                    by_obligation.get(obligation.id),
                    unobtained.get(obligation.id),
                    coverage_reason=reasons.get(obligation.description),
                    already_present=present.get(obligation.id, []),
                )
            )
    else:
        lines.append(_EMPTY)
    lines.append("")

    coverage_lines = (
        _mandate_coverage_block(
            review.claim_set,
            completion.mandate_coverage if completion is not None else None,
            review.uncited_claims,
        )
        if review.claim_set is not None
        else []
    )
    if coverage_lines:
        lines.extend(coverage_lines)
        lines.append("")

    lines.append("Unrequested changes:")
    unrequested = [f for f in review.findings if f.type == UNREQUESTED_CHANGE]
    if unrequested:
        for index, finding in enumerate(unrequested, start=1):
            disposition = finding.disposition.value if finding.disposition else "unclassified"
            label = f"{disposition}, risky" if finding.risky else disposition
            lines.append(f"  {index}. [{label}] {finding.description}")
            if finding.risky:
                lines.append(f"       risky: {finding.risk_rationale}")
            for link in finding.links:
                lines.append(f"       {link.ref}")
    else:
        lines.append(_EMPTY)
    lines.append("")

    if review.defect_sets:
        lines.extend(_defect_block(review.defect_sets, review))
        lines.append("")

    # Only when there is something unjudged to disclose. The block used to run
    # whenever any pair existed, because it carried the shadow comparison for
    # every criterion; all it carries now is the exceptions (#316).
    if review.unjudged_pairs:
        lines.extend(_pair_block(review))
        lines.append("")

    # Both only when the execution tier ran. A review that did not run the tests
    # renders exactly as it did before M8.4, rather than carrying two empty
    # headings that a reader would have to learn to ignore.
    # The review's own decision about running the project's tests, and why.
    # Rendered whenever it was made, including when it decided against: the
    # mandate asks the review to say which it chose, and a silent absence reads
    # as a stage that was never reached.
    if review.execution_decision is not None:
        lines.append("Running the project's tests:")
        lines.append(f"  {review.execution_decision.reason}")
        lines.append("")

    if review.mutation_attempts:
        lines.extend(_mutation_block(review))
        lines.append("")

    if any(a.outcome is MutationOutcomeKind.ALREADY_PRESENT for a in review.mutation_attempts):
        lines.extend(_already_present_block(review))
        lines.append("")

    if review.set_aside_tests:
        lines.extend(_set_aside_block(review))
        lines.append("")

    if review.delta is not None:
        lines.extend(_delta_block(review.delta))
        lines.append("")

    if review.open_questions:
        lines.append("Open questions:")
        for index, question in enumerate(review.open_questions, start=1):
            state = "resolved" if question.resolved else "open"
            lines.append(f"  {index}. [{state}] {question.question}")
            if question.resolved and question.resolution_rationale:
                lines.append(f"       {question.resolution_rationale}")
        lines.append("")

    # No recommendations block. Each one renders inside the obligation it
    # explains (`_obligation_block`), per §16's rule that a criterion's axes sit
    # together rather than in separate lists joined by eye.

    if completion is not None and completion.limitations:
        lines.append("Evidence limitations:")
        for index, limitation in enumerate(completion.limitations, start=1):
            lines.append(f"  {index}. {limitation}")
        lines.append("")

    # A command, never a file (M7.3.r1). The artifact this used to name was
    # written speculatively and never cleaned up, so a clean run printed
    # "(none)" while a stale file on disk still asserted gaps. Pointing at a
    # command that reads current review state cannot go out of date.
    if _has_gaps(review):
        lines.append(
            "Next: retrieve a criterion's full recommendation with\n"
            "  acceptance recommendation --criterion <id>"
        )
    else:
        lines.append("Recommended next instruction: (none)")

    return "\n".join(lines)


def _denominator(obligation: Obligation) -> str:
    """The count the criterion's rating was reduced over, never the class alone.

    DR-312 resolved question 3: a bare "strongly supported" over an enumeration
    of one claims far more than it has, so every rendering of a class carries
    the base it came from — including the honest thin case, "1 of 1". A reader
    given the number can weigh a thin enumeration; a reader given only the class
    cannot.

    Two cases have no number and each says so in words rather than as "0 of 0",
    which is arithmetic a reader would have to interpret. They are different
    facts and must not render alike: the enumeration considered the criterion and
    stood behind finding nothing, or nothing was enumerated for it at all. A
    class rendered bare would leave a reader unable to tell either from a
    denominator that simply was not shown.

    A criterion with no class at all is a third thing and gets nothing: there is
    no rating for a denominator to qualify, and appending one would dress an
    absent judgement as a measured result.
    """
    if obligation.evidence_class is None:
        return ""
    if obligation.evidence_class == "no_plausible_defect":
        return " — no plausible static defect enumerated; test evidence is not obtainable here"
    if not obligation.enumerated_defects:
        return " — no way this change could fail the criterion was enumerated for it"
    # The tier sits beside this on the same line, so the wording must not
    # contradict it. `DEFECT_KILLED` is reached only when every defect was
    # settled by injection; anything less rests on at least one prediction.
    basis = (
        "observed under injection"
        if obligation.achieved_evidence_tier is EvidenceTier.DEFECT_KILLED
        else "static prediction"
    )
    return (
        f" — kills {obligation.covered_defects} of {obligation.enumerated_defects} "
        f"enumerated defects ({basis})"
    )


def _pair_block(review: Review) -> list[str]:
    """The pairs left unjudged, and why (#314).

    **This used to be a comparison and is now a disclosure.** While pair mapping
    ran in shadow, the block put the class the verdicts implied beside the class
    the review actually gave, so a discrepancy was visible against a stable
    baseline (DR-312 decision 5). #316 flipped the review onto that derivation,
    so the two columns are one column: every criterion's rating renders with its
    denominator where the criterion itself renders, and there is no second
    opinion left to disagree with it.

    What survives is the part that was never a comparison. A pair nothing judged
    is indistinguishable from a verdict of *survives* unless it is stated, and a
    defect wrongly un-covered that way produces a prescription for a test that
    already exists — DR-164's silent id filter, and #250 and #287's shape.
    """
    # Both causes are shown, and shown apart. A pair the filter proved unreachable
    # and one the judge was asked about and never answered are different failures
    # with opposite remedies, and DR-164's silent id filter is the precedent for
    # why neither may be left invisible.
    #
    # `PASSED_UNDER_EDIT` is counted per defect rather than listed per pair, and
    # that is a §16 requirement rather than a convenience. Measured on #340's own
    # Gate 2: 1,526 of them, one pair and one reason line each, which was 636 KB
    # of a 768 KB report — 83% of the document, burying every finding in it. The
    # two individually-listed causes stay individual because they are rare and
    # each one names a specific failure; this one is a bulk decision about a
    # defect, so the defect is the level it reads at. Every pair is still in
    # review state for anyone who needs the list.
    lines = [
        "Pairs left unjudged (a criterion's rating cannot account for these):",
    ]
    routed: dict[str, list[UnjudgedPair]] = {}
    covered: dict[str, list[UnjudgedPair]] = {}
    for entry in review.unjudged_pairs:
        if entry.cause is UnjudgedCause.PASSED_UNDER_EDIT:
            routed.setdefault(entry.defect_id, []).append(entry)
            continue
        if entry.cause is UnjudgedCause.DEFECT_ALREADY_COVERED:
            covered.setdefault(entry.defect_id, []).append(entry)
            continue
        lines.append(f"  [{entry.cause.value}] {entry.defect_id} x {entry.test_id}")
        lines.append(f"    {entry.reason}")
    for defect_id, entries in routed.items():
        lines.append(
            f"  [{UnjudgedCause.PASSED_UNDER_EDIT.value}] {defect_id} "
            f"x {len(entries)} candidate test(s)"
        )
        # The reason once, not once per pair: it is the same sentence for every
        # pair of one defect, because it is a fact about that defect's edit.
        lines.append(f"    {entries[0].reason}")
    # #348's skips, per defect for the same reason as #340's: a defect covered at
    # rank 2 of 280 leaves 278 of them, and one line each would bury the report.
    # The covering tests are named, because they are what the skip rests on.
    for defect_id, entries in covered.items():
        ranks = sorted(entry.rank or 0 for entry in entries)
        lines.append(
            f"  [{UnjudgedCause.DEFECT_ALREADY_COVERED.value}] {defect_id} "
            f"x {len(entries)} candidate test(s), ranked {ranks[0]} to {ranks[-1]}"
        )
        lines.append(
            "    not asked: the defect was already covered by " + ", ".join(entries[0].covered_by)
        )
    return lines


def _pair_counts(review: Review, defect_id: str) -> tuple[int, int]:
    """How many of a defect's pairs were put to the model, and how many were
    skipped because it was already covered (#348).

    Asked counts every pair the judge was offered, answered or not: a pair that
    came back unanswered still cost the call. A verdict observed by running the
    tests is not counted, because the model was never asked about it.
    """
    asked = sum(
        1
        for verdict in review.pair_verdicts
        if verdict.defect_id == defect_id and verdict.tier is not EvidenceTier.DEFECT_KILLED
    ) + sum(
        1
        for entry in review.unjudged_pairs
        if entry.defect_id == defect_id and entry.cause is UnjudgedCause.UNANSWERED
    )
    skipped = sum(
        1
        for entry in review.unjudged_pairs
        if entry.defect_id == defect_id and entry.cause is UnjudgedCause.DEFECT_ALREADY_COVERED
    )
    return asked, skipped


def _defect_block(defect_sets: list[DefectSet], review: Review | None = None) -> list[str]:
    """The enumerated ways the change could fail each criterion (#313).

    **No longer advisory** (#316). While enumeration ran beside the old chain,
    the heading said so, because nothing here moved a rating and a reader would
    otherwise reasonably assume it had. These sets are now the denominator every
    rating is reduced over, so the heading says that instead — a reader weighing
    "kills 2 of 3" needs to be able to read the three.

    A set that was reused rather than produced again says so, per the mandate.
    A reader has to be able to tell which parts of a review are fresh — a
    carried set is a statement about an earlier head, and presenting it as
    current would overstate what this run examined.
    """
    lines = ["Ways the change could fail a criterion (what each rating is measured against):"]
    # Per defect, how many pairs the model was asked and how many the early stop
    # skipped (#348) — for EVERY defect, zeroes included, because "nothing was
    # skipped" and "not reported" read the same otherwise. Only once pairs have
    # been judged at all; a review that never reached that stage has no counts.
    counted = review is not None and bool(review.pair_verdicts or review.unjudged_pairs)
    for entry in defect_sets:
        reused = "  (reused from an earlier run)" if entry.carried_from else ""
        lines.append("")
        lines.append(f"  {entry.obligation_id}{reused}")
        if not entry.defects:
            # An empty set is a result, not a blank. Rendering the reason is what
            # makes it one a reader can disagree with.
            lines.append(f"    none enumerated: {entry.reason}")
            continue
        for defect in entry.defects:
            lines.append(f"    [{defect.type.value}] {defect.id}")
            lines.append(f"      {defect.description}")
            for ref in defect.code_refs:
                lines.append(f"      {ref}")
            if counted and review is not None:
                asked, skipped = _pair_counts(review, defect.id)
                lines.append(
                    f"      pairs: {asked} put to the model, {skipped} skipped once the "
                    "defect was covered"
                )
    return lines


def _mutation_block(review: Review) -> list[str]:
    """What was injected, and what each test did about it (M8.4).

    The injected text is rendered, not summarised, and that is the point.
    Showing exactly what was injected lets a reader who thinks a result is
    unfair see the edit and say so, and every observed result says whether its
    edit was verified — only a verified one counts.

    A defect execution could not settle renders with its reason. Those went to
    the static judge, and a reader comparing a criterion's executed and
    predicted parts needs to know which is which.
    """
    lines = ["Defects injected, and which tests caught them:"]
    for attempt in review.mutation_attempts:
        lines.append("")
        # The label carries the not-counted mark, not just the explanation two
        # lines below it. "[killed]" above "caught by (1)" reads as the
        # conclusion to anyone skimming, and for an unverified edit it is not
        # one — the explanation was there and still left the outcome word
        # standing on its own.
        mark = "" if attempt.verified or not attempt.observed else ", NOT COUNTED"
        lines.append(f"  [{attempt.outcome.value}{mark}] {attempt.defect_id}")
        lines.extend(_candidate_lines(attempt))
        descriptor = attempt.descriptor
        if descriptor is not None:
            span = f"{descriptor.start_line}-{descriptor.end_line}"
            lines.append(f"    injected at {descriptor.path} lines {span}:")
            lines.extend(_edit_lines(descriptor, "      "))
        if attempt.killing_tests:
            lines.append(f"    caught by ({len(attempt.killing_tests)}):")
            lines.extend(f"      {test_id}" for test_id in attempt.killing_tests)
        elif attempt.observed:
            lines.append(
                f"    no test caught it; {len(attempt.tests_run)} candidate test(s) ran "
                "and none failed"
            )
        # An observed result counts only once its edit is verified. Said on
        # every observed attempt, because "caught by" above reads as evidence
        # and an unverified one is not.
        if attempt.observed:
            if attempt.verified:
                lines.append("    edit verified to make the defect true; tier: defect-killed")
            else:
                lines.append(
                    "    edit NOT verified to make the defect true, so this result is not "
                    "counted; tier: static, and the defect went to the static judge"
                )
            if attempt.verification_reason:
                lines.append(f"    {attempt.verification_reason}")
        lines.extend(_pair_disposition(review, attempt.defect_id))
        if attempt.reason:
            lines.append(f"    {attempt.reason}")
    return lines


def _edit_lines(descriptor, indent: str) -> list[str]:
    """One edit as a diff reads: removed lines, then added ones.

    Without the removed side a deletion rendered as nothing at all. A
    descriptor stored before `original` existed falls back to the old rendering.
    """
    if descriptor.original:
        lines = [f"{indent}- {line}" for line in descriptor.original.splitlines()]
        lines += [f"{indent}+ {line}" for line in descriptor.replacement.splitlines()]
        if not descriptor.replacement:
            lines.append(f"{indent}(lines deleted)")
        return lines
    return [f"{indent}| {line}" for line in descriptor.replacement.splitlines() or [""]]


def _candidate_lines(attempt) -> list[str]:
    """How many candidate edits were asked for, which were set aside and why,
    and which was used (#334).

    Every refused candidate is rendered with its edit, for the reason the used
    edit is: a reader who thinks a refusal was wrong has to be able to see what
    was refused. Omitted only for an attempt that asked for no candidate — no
    region to edit, say — whose reason line already says why.
    """
    if not attempt.candidates_asked:
        return []
    used = (
        f"used candidate {attempt.candidate_used}"
        if attempt.candidate_used is not None
        else "none used"
    )
    aside = len(attempt.set_aside_candidates)
    lines = [
        f"    candidate edits: {attempt.candidates_asked} asked for, {aside} set aside, {used}"
    ]
    for number, candidate in enumerate(attempt.set_aside_candidates, start=1):
        lines.append(f"      {number}. set aside ({candidate.cause.value}): {candidate.reason}")
        if candidate.descriptor is not None:
            span = f"{candidate.descriptor.start_line}-{candidate.descriptor.end_line}"
            lines.append(f"         at {candidate.descriptor.path} lines {span}:")
            lines.extend(_edit_lines(candidate.descriptor, "           "))
    return lines


def _pair_disposition(review: Review, defect_id: str) -> list[str]:
    """Where this defect's pairs went: settled by the run, asked, or dropped.

    Three numbers rather than one, because they answer different questions and
    the middle one is the only one that cost money (#340). A reader who sees a
    large drop count and no saving is looking at the two-pass case — the defect's
    asked pairs produced no kill, so its dropped pairs were asked after all, and
    the drop count here is zero even though the run held some back.
    """
    settled = sum(
        1
        for verdict in review.pair_verdicts
        if verdict.defect_id == defect_id and verdict.tier is EvidenceTier.DEFECT_KILLED
    )
    dropped = sum(
        1
        for entry in review.unjudged_pairs
        if entry.defect_id == defect_id and entry.cause is UnjudgedCause.PASSED_UNDER_EDIT
    )
    # One count of asked pairs, shared with the defect block. Counting only the
    # answered ones here left an unanswered pair out, so a `not_mutable` defect
    # whose one pair the judge never answered read "0 put to the model" in this
    # section and "1" in the other (#350).
    asked, skipped = _pair_counts(review, defect_id)
    # No early return on three zeroes. The criterion is that the report states
    # these counts for every defect the stage was asked about, and #340's own Gate
    # 2 raised exactly this: a `not_mutable` defect has no pairs of its own here,
    # and omitting the line left the report silent about it rather than saying
    # zero. "Nothing to report" and "not reported" are the distinction this whole
    # project is about.
    return [
        (
            f"    pairs: {settled} settled by the run, {asked} put to the model, "
            f"{dropped} dropped as not worth asking, {skipped} skipped once the defect "
            "was covered"
        )
    ]


def _already_present_block(review: Review) -> list[str]:
    """Defects the delivered code was said to already have.

    Separate from the injection list because it is a different kind of claim.
    Every other outcome is about the tests; this one says the code itself fails
    the criterion. It comes from one model answer with no experiment behind it,
    so it is a lead for a person to check, not a conclusion — and it moves no
    rating, because the defect still goes to the static judge like any other
    that injection could not settle.
    """
    lines = [
        (
            "Defects the delivered code already has, as asserted by the model "
            "(static tier; needs human review):"
        )
    ]
    for attempt in review.mutation_attempts:
        if attempt.outcome is not MutationOutcomeKind.ALREADY_PRESENT:
            continue
        lines.append(f"  {attempt.defect_id}")
        lines.append(f"    {attempt.reason}")
        corroboration = attempt.repair_corroboration
        if corroboration is RepairCorroboration.A_TEST_ASSERTS_DEFECTIVE:
            # Said as an observation, not a conclusion. The repair edit is not
            # verified, and on #45's audit at least three repairs crashed, which
            # makes tests fail for a reason that says nothing about the claim.
            lines.append(
                "    the candidate tests were run on an edit meant to repair it, and these "
                "failed there. That fits tests asserting the defective behaviour, but the "
                "repair itself was not checked, so this does not confirm the claim:"
            )
            lines.extend(f"      {test_id}" for test_id in attempt.repair_failing_tests)
        elif corroboration is RepairCorroboration.NO_TEST_PINS_EXPECTED:
            lines.append(
                "    the candidate tests were run on an edit meant to repair it, and all "
                "passed. That fits no test pinning the expected behaviour, but the repair "
                "itself was not checked, so this does not confirm the claim"
            )
        elif corroboration is RepairCorroboration.NOT_RUN:
            lines.append("    no test run supports or contradicts this claim")
        if attempt.repair is not None:
            repair = attempt.repair
            lines.append(
                f"    repair at {repair.path} lines {repair.start_line}-{repair.end_line}:"
            )
            lines.extend(f"      - {line}" for line in repair.original.splitlines())
            lines.extend(f"      + {line}" for line in repair.replacement.splitlines())
    return lines


def _set_aside_block(review: Review) -> list[str]:
    """Candidate tests that took no part in any conclusion, and why.

    An exclusion nobody can see is indistinguishable from a test that was never
    a candidate, and the two mean opposite things about the suite.
    """
    lines = ["Candidate tests set aside (no conclusion rests on these):"]
    for test in review.set_aside_tests:
        label = test.kind.value if not test.error_type else f"{test.kind.value}: {test.error_type}"
        lines.append(f"  [{label}] {test.test_id}")
        lines.append(f"    {test.reason}")
        # What actually happened to THIS test, as distinct from the category the
        # line above puts it in. Without it every failure renders identically and
        # a reader cannot tell one cause from another, which is what made #340's
        # 76 set-aside tests undiagnosable.
        if test.detail:
            lines.append(f"    it failed with: {test.detail}")
    return lines


def _has_gaps(review: Review) -> bool:
    """Whether there is anything for the next iteration to act on.

    Keyed off M7.2's verdict so there is no second definition of what counts as
    material — but a non-positive verdict is not sufficient on its own. A review
    with no obligations is `unable_to_determine` and has nothing to pull, so
    pointing it at the retrieval command would advertise detail that does not
    exist. Both conditions, exactly as the pushed instruction required them
    before it was removed.
    """
    if review.completion is None:
        return False
    if review.completion.verdict is CompletionVerdict.NO_MATERIAL_GAPS:
        return False
    # A review with no obligations is `unable_to_determine` because there was
    # nothing to assess, not because something is wrong — the one non-positive
    # verdict with nothing to pull.
    return bool(review.obligation_map)


def _short(revision: str) -> str:
    """Abbreviate a sha; leave a non-sha marker like `<working-tree>` alone."""
    return revision[:8] if len(revision) == 40 and revision.isalnum() else revision


def _verdict(value: str | None) -> str:
    return value.replace("_", "-").upper() if value else "INDETERMINATE"


def _movement(previous: str | None, current: str | None) -> str:
    before = (previous or "unclassified").replace("_", " ")
    after = (current or "unclassified").replace("_", " ")
    return f"{before} -> {after}"


def _delta_block(delta) -> list[str]:
    """What moved since the prior review this run built on (M7.5, §13.5 #9).

    Closed gaps lead, because that is the answer to the question the previous
    review posed — it told the agent what to fix, and this is whether it did.
    """
    lines = [f"Changes since {_short(delta.prior_reviewed_revision)}:"]

    closed = delta.closed_gaps()
    if closed:
        lines.append("  closed:")
        for change in closed:
            lines.append(f"    - {change.description}")
            lines.append(
                f"        code evidence: {_movement(change.previous_coverage_status, change.coverage_status)}"
            )
            lines.append(
                f"        test evidence: {_movement(change.previous_evidence_class, change.evidence_class)}"
            )

    remaining = [change for change in delta.obligation_changes if not change.closed_gap()]
    if remaining:
        lines.append("  moved:")
        for change in remaining:
            lines.append(f"    - {change.description}")
            if change.previous_coverage_status != change.coverage_status:
                lines.append(
                    f"        code evidence: {_movement(change.previous_coverage_status, change.coverage_status)}"
                )
            if change.previous_evidence_class != change.evidence_class:
                lines.append(
                    f"        test evidence: {_movement(change.previous_evidence_class, change.evidence_class)}"
                )

    if not delta.obligation_changes:
        lines.append("  no obligation changed status.")

    if delta.previous_verdict != delta.verdict:
        # Same spelling as the §16 headline (`_completion_status`), so the
        # movement reads as the same vocabulary the reader just saw at the top.
        before = _verdict(delta.previous_verdict)
        after = _verdict(delta.verdict)
        lines.append(f"  verdict: {before} -> {after}")

    if delta.carried_forward_obligation_ids:
        count = len(delta.carried_forward_obligation_ids)
        lines.append(
            f"  {count} obligation(s) carried forward unchanged — "
            "their code and tests were untouched by this work."
        )

    return lines


def _mandate_coverage_block(
    claim_set: ClaimSet,
    coverage: MandateCoverage | None,
    uncited_claims: list[UncitedClaim],
) -> list[str]:
    """Which claims of the mandate no obligation cites (#449, DR-449).

    This section exists because its absence was the defect (M1.2.r1): text that
    produced nothing used simply not to appear anywhere in the review, so a
    breakdown covering part of the mandate read exactly like one covering all of
    it. Rendering the empty case is the point: an uncited claim is a statement
    about the REVIEW, not about the code.

    Measured over claims since #449. A claim synthesis left uncited with a
    reason is listed with that reason and does not bound the verdict; one it
    left uncited with no reason does.
    """
    if coverage is None or not coverage.total_claims:
        return []

    by_id = {claim.id: claim for claim in claim_set.claims}
    reasons = {entry.claim_id: entry.reason for entry in uncited_claims}
    cited = coverage.total_claims - len(coverage.declined_claims) - len(coverage.uncited_claims)
    lines = [f"Mandate coverage: {cited} of {coverage.total_claims} claims cited by an obligation"]
    if coverage.declined_claims:
        lines.append(
            f"  {len(coverage.declined_claims)} cited by none, with a reason; taken at "
            "face value and not counted against coverage"
        )
    if coverage.uncited_claims:
        lines.append(
            f"  {len(coverage.uncited_claims)} cited by none, with no reason "
            f"({', '.join(coverage.uncited_claims)}) — this bounds the verdict"
        )
    if coverage.background_units:
        lines.append(
            f"  {coverage.background_units} unit(s) of the mandate set aside as background"
        )
    listed = [*coverage.declined_claims, *coverage.uncited_claims]
    if not listed:
        lines.append(_EMPTY)
        return lines

    order = {claim.id: index for index, claim in enumerate(claim_set.claims)}
    for index, claim_id in enumerate(sorted(listed, key=order.__getitem__), start=1):
        claim = by_id[claim_id]
        text = " ".join(claim.text.split())
        lines.append(f"  {index}. {claim_id} (line {claim.line}): {text}")
        lines.append(f"       reason: {reasons.get(claim_id, '(none given)')}")
    return lines


def _coverage_reasons(review: Review) -> dict[str, str]:
    """The coverage classification's reason for each obligation it found a gap
    in, keyed by obligation text as the finding links it (#524). The stored
    review keeps the reason only on a gap's finding, so an addressed obligation
    has none here."""
    reasons: dict[str, str] = {}
    for finding in review.findings:
        if finding.type == "coverage_gap" and finding.related_obligation is not None:
            reasons.setdefault(finding.related_obligation, finding.description)
    return reasons


def _present_by_obligation(review: Review) -> dict[str, list[MutationAttempt]]:
    """Each obligation's `already_present` attempts, in the stored order: the
    defects the mutation stage found the delivered code already has (#524)."""
    owner = {
        defect.id: defect.obligation_id
        for defect_set in review.defect_sets
        for defect in defect_set.defects
    }
    found: dict[str, list[MutationAttempt]] = {}
    for attempt in review.mutation_attempts:
        if attempt.outcome is MutationOutcomeKind.ALREADY_PRESENT and attempt.defect_id in owner:
            found.setdefault(owner[attempt.defect_id], []).append(attempt)
    return found


def _present_lines(attempts: list[MutationAttempt]) -> list[str]:
    """One line per defect the code already has, and the lines its repair edit
    would change. The model's claim at the static tier, as the block at the foot
    of the report says; it moves no rating."""
    lines = []
    for attempt in attempts:
        reason = " ".join(attempt.reason.split())
        lines.append(f"         already in the code: {attempt.defect_id} — {reason}")
        repair = attempt.repair
        if repair is not None:
            span = (
                f"line {repair.start_line}"
                if repair.start_line == repair.end_line
                else f"lines {repair.start_line}-{repair.end_line}"
            )
            quoted = " / ".join(
                line.strip() for line in repair.original.splitlines() if line.strip()
            )
            lines.append(f"           at {repair.path} {span}: {quoted}")
    return lines


def _obligation_block(
    index: int,
    obligation: Obligation,
    claim_set: ClaimSet | None = None,
    recommendation: TestRecommendation | None = None,
    unobtained: UnobtainedRecommendation | None = None,
    coverage_reason: str | None = None,
    already_present: list[MutationAttempt] | None = None,
) -> list[str]:
    """One numbered obligation with both evidence axes nested beneath it, and
    the test recommendation that explains a weak one.

    Evidence items are numbered `<obligation>.<item>` continuously across both
    axes, so every citation in the report has a unique handle."""
    lines = [f"  {index}. {obligation.description}"]
    item = 0

    # Which claims this obligation rests on (#449). Before M1.2.r1 the trace ran
    # one way and only to a character offset, so auditing a breakdown meant
    # reconciling obligations against the task file by hand.
    if obligation.claims:
        by_id = {claim.id: claim for claim in claim_set.claims} if claim_set else {}
        cited = [
            f"{ref.id} (line {by_id[ref.id].line})" if ref.id in by_id else ref.id
            for ref in obligation.claims
        ]
        lines.append(f"       claims: {', '.join(cited)}")

    # A carried-forward judgment is evidence about an OLDER head. Saying so on
    # the obligation itself, not only in the delta section, is what stops a
    # reader taking it as something this run checked (M7.5).
    if obligation.carried_forward_from is not None:
        lines.append(
            f"       [carried forward from {_short(obligation.carried_forward_from)}"
            " — not re-derived for this head]"
        )

    if obligation.required_evidence.requires_code:
        coverage = (obligation.coverage_status or "unclassified").replace("_", " ")
        lines.append(f"       code evidence: {coverage}")
        if coverage_reason:
            lines.append(f"         reason: {' '.join(coverage_reason.split())}")
        if obligation.coverage_refs:
            for ref in obligation.coverage_refs:
                item += 1
                lines.append(f"         {index}.{item}  {ref}")
        elif obligation.satisfied_by_absence:
            # #153: one completeness claim over the examined set, never a listing.
            # Printing every hunk here would read as "these changes support the
            # obligation" when the claim is "these were checked and none breaches
            # it" — and under a boundary obligation that is the whole diff, which
            # is noise on top of being wrong. The count is what makes the claim
            # auditable: it says how much "none of them" ranged over.
            lines.append(f"         {_examined_claim(obligation.scope_examined)}")
        else:
            lines.append(f"         {_NO_CODE}")
        lines.extend(_present_lines(already_present or []))
    else:
        lines.append(f"       code evidence: {_not_required(obligation)}")

    # An obligation that requires no test evidence has no test axis to render.
    # Printing "test evidence: unsupported / no tests" under it is not merely
    # noise — it reads identically to a requirement whose tests are missing,
    # which is the distinction this line exists to preserve (#153). State
    # instead that none is required, and why (#266): the reason is what a reader
    # who thinks a test IS owed here can argue with, and without it the line is
    # an assertion rather than a claim.
    if not obligation.required_evidence.requires_tests:
        lines.append(f"       test evidence: {_not_required(obligation)}")
    else:
        evidence = (obligation.evidence_class or "unclassified").replace("_", " ")
        tier = obligation.achieved_evidence_tier
        tier_name = tier.name.lower().replace("_", "-") if tier is not None else "none"
        lines.append(
            f"       test evidence: {evidence}{_denominator(obligation)}  [tier: {tier_name}]"
        )
        if obligation.test_evidence:
            for test_id in obligation.test_evidence:
                item += 1
                lines.append(f"         {index}.{item}  {test_id}")
        else:
            lines.append(f"         {_NO_TESTS}")

    # The recommendation belongs to the axis it explains. It used to render in a
    # separate block at the foot of the report, identified only by a
    # `--criterion` slug that appeared nowhere in this block — the "separate
    # lists the reader must join by eye" §16 exists to prevent, and a real cost:
    # CLAUDE.md requires reading the recommendation BEFORE judging a weak
    # obligation, which the old layout made a manual cross-reference.
    if recommendation is not None:
        lines.append(f"         recommended test: {recommendation.criterion}")
        lines.append(f"           inputs:  {recommendation.required_inputs}")
        lines.append(f"           detects: {recommendation.plausible_defect}")
        # §9.5's single-iteration goal depends on the agent KNOWING the full
        # prescription exists, at the moment it decides to act on this criterion.
        lines.append(
            "           full detail: acceptance recommendation "
            f"--criterion {recommendation.obligation_id}"
        )

    # A criterion the stage was asked about and returned nothing for (#275).
    # It renders where its prescription would have been, because that is where
    # a reader looks for one, and it says the prescription is MISSING rather
    # than absent — distinct from the `test evidence: not required (reason)`
    # line above, which is the tool's own settled decision that no test is owed.
    # One is "we decided you need nothing here"; this is "we asked and did not
    # find out".
    if unobtained is not None:
        lines.append("         recommended test: NOT OBTAINED — no prescription was produced")
        lines.append(f"           why: {unobtained.reason}")

    return lines


def _completion_status(review: Review) -> str:
    """The M7.2 verdict, rendered as the §16 headline. A review with no
    computed verdict is honestly INDETERMINATE (§9.3) rather than assumed
    good — uncertainty is a first-class result."""
    if review.completion is None:
        return "INDETERMINATE"
    return review.completion.verdict.value.replace("_", "-").upper()
