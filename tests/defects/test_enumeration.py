"""Defect enumeration: what is recorded, what is never shown, what carries (#313).

The stage records — per criterion, before any test is looked at — the concrete
ways the delivered code could plausibly fail that criterion. Three properties
carry the design and each has its own test below:

- **the stage is never shown a test**, which is the #252 mitigation and the
  reason the whole thing is worth building;
- **an empty set is a real answer**, carrying its reason, rather than an
  invitation to invent a defect (#270);
- **a set carries** while its criterion's text and the contents of the regions
  it implicates are both unchanged, and re-derives wholesale when either moves.

The last group is the wiring: the pipeline really calls this, the ledger really
carries it, and nothing it records moves a verdict or a rating.
"""

from __future__ import annotations

from acceptance.change.diff import extract_change_set
from acceptance.defects.enumeration import (
    enumerate_defects,
    non_test_changes,
    obligation_text,
)
from acceptance.defects.taxonomy import CHECKLIST, CORE, checklist_for, enumerable
from acceptance.pipeline import run_review
from acceptance.report import render_report
from acceptance.review_state import (
    ChangeSet,
    DefectType,
    DiffHunk,
    FileChange,
    Obligation,
    ObligationType,
)
from tests.support import client_dispatching

_PRORATE = "+def prorate(monthly, days):\n+    return monthly / 30\n"
_TEST_SOURCE = "+def test_prorate():\n+    assert prorate(300, 31) > 0\n"


def _hunk(content: str) -> DiffHunk:
    return DiffHunk(
        header="@@ -1 +1 @@", old_start=1, old_lines=1, new_start=1, new_lines=2, content=content
    )


def _change_set(source: str = _PRORATE, with_test: bool = True) -> ChangeSet:
    files = [
        FileChange(path="billing.py", status="modified", category="source", hunks=[_hunk(source)])
    ]
    if with_test:
        files.append(
            FileChange(
                path="test_billing.py",
                status="added",
                category="test",
                hunks=[_hunk(_TEST_SOURCE)],
            )
        )
    return ChangeSet(base_revision="base", head_revision="head", files=files)


def _obligation(
    obligation_id: str = "daily-rate",
    description: str = "The daily rate is the monthly price divided by the days in that month.",
    obligation_type: ObligationType = ObligationType.REQUESTED_BEHAVIOR,
) -> Obligation:
    return Obligation(
        id=obligation_id,
        description=description,
        type=obligation_type,
        importance="normal",
        explicit=True,
        observable_behavior="prorate(300, 31) uses 31 as the divisor",
    )


def _answer(defects: list[dict], reason: str = "") -> dict:
    return {"_Enumeration": {"obligation_id": "", "defects": defects, "reason": reason}}


def _defect(
    slug: str = "thirty-day-month",
    defect_type: str = DefectType.QUALIFIER_IGNORED.value,
    code_refs: list[str] | None = None,
) -> dict:
    return {
        "slug": slug,
        "expected_behavior": "the code behaves as the criterion requires",
        "defective_behavior": "the code behaves as this defect describes",
        "type": defect_type,
        "description": "The divisor is hard-coded to 30, so February is wrong.",
        "code_refs": ["billing.py#0"] if code_refs is None else code_refs,
    }


# --- the stage is never shown a test ---------------------------------------


def test_the_enumerator_is_given_no_test():
    """The #252 mitigation, asserted on the request as sent.

    A denominator chosen by something that can see what is already covered
    drifts toward it, and a thin enumeration then earns a strong rating. So this
    checks the prompt the stage actually built, not that a filter function
    exists: a correct filter the stage forgets to call reads identically from
    the outside.
    """
    capture: list = []
    client = client_dispatching(_answer([_defect()]), capture=capture)

    enumerate_defects([_obligation()], _change_set(with_test=True), client)

    assert capture, "the stage issued no call, so there is no request to inspect"
    prompt = capture[0]["prompt"]
    assert "billing.py" in prompt, "the production change was not shown either"
    assert "test_billing.py" not in prompt
    assert "test_prorate" not in prompt


def test_the_filter_removes_test_files_and_keeps_everything_else():
    """`non_test_changes` on its own, so a failure says which half broke."""
    filtered = non_test_changes(_change_set(with_test=True))

    assert [file.path for file in filtered.files] == ["billing.py"]


# --- an empty set is a real answer -----------------------------------------


def test_a_criterion_with_no_plausible_defect_yields_an_empty_set_with_its_reason():
    """#270's shape: an obligation true by construction earns no defect.

    The failure this guards against is an invented defect — one that would be
    counted in a denominator and make the criterion look better tested than it
    is. So it asserts both halves: nothing invented, and a reason present.
    """
    client = client_dispatching(
        _answer([], reason="The type system makes this true by construction.")
    )

    sets = enumerate_defects([_obligation()], _change_set(), client)

    assert len(sets) == 1
    assert sets[0].defects == []
    assert sets[0].reason == "The type system makes this true by construction."


def test_an_empty_set_with_no_reason_is_recorded_as_one_rather_than_left_blank():
    """ "Found nothing, here is why" and "answered nothing" must stay apart.

    An empty set with a blank reason is indistinguishable from a stage that did
    not run, which is the failure #275 names on the recommendation stage.
    """
    client = client_dispatching(_answer([], reason="   "))

    sets = enumerate_defects([_obligation()], _change_set(), client)

    assert sets[0].defects == []
    assert sets[0].reason, "an empty set was recorded with no reason at all"


def test_a_set_that_found_defects_carries_no_empty_set_reason():
    """The reason field belongs to the empty case alone; carrying one alongside
    defects would read as a caveat on findings that have none."""
    client = client_dispatching(_answer([_defect()], reason="left over"))

    sets = enumerate_defects([_obligation()], _change_set(), client)

    assert sets[0].defects
    assert sets[0].reason == ""


# --- the records themselves -------------------------------------------------


def test_both_behaviours_reach_the_stored_defect():
    """Typed fields rather than one sentence, so the mutation stage can read
    which way to edit instead of inferring it from wording."""
    answer = _defect()
    answer["expected_behavior"] = "  the divisor is the month's own length  "
    answer["defective_behavior"] = "the divisor is always 30"
    client = client_dispatching(_answer([answer]))

    (defect,) = enumerate_defects([_obligation()], _change_set(), client)[0].defects

    assert defect.expected_behavior == "the divisor is the month's own length"
    assert defect.defective_behavior == "the divisor is always 30"


def test_every_defect_id_is_unique_within_the_review():
    """Uniqueness is composed in code, not taken from the answer.

    Two criteria about the same code invite the same model-chosen slug, and a
    duplicate id would let a later consumer that refers to defects by id join
    one criterion's defect onto another's.
    """
    client = client_dispatching(_answer([_defect(slug="same"), _defect(slug="same")]))

    sets = enumerate_defects(
        [_obligation("first"), _obligation("second", description="A different criterion.")],
        _change_set(),
        client,
    )

    ids = [defect.id for entry in sets for defect in entry.defects]
    assert len(ids) == 4
    assert len(set(ids)) == 4, f"ids collided: {ids}"


def test_each_defect_carries_its_criterion_a_type_a_description_and_its_code_regions():
    client = client_dispatching(_answer([_defect()]))

    defect = enumerate_defects([_obligation()], _change_set(), client)[0].defects[0]

    assert defect.obligation_id == "daily-rate"
    assert defect.type is DefectType.QUALIFIER_IGNORED
    assert defect.description
    assert defect.code_refs == ["billing.py#0"]


def test_a_code_reference_the_change_set_does_not_contain_is_dropped():
    """A defect may cite only regions it was actually shown, so a link is a link
    to something (§13.6)."""
    client = client_dispatching(_answer([_defect(code_refs=["billing.py#0", "invented.py#9"])]))

    defect = enumerate_defects([_obligation()], _change_set(), client)[0].defects[0]

    assert defect.code_refs == ["billing.py#0"]


# --- the checklist ----------------------------------------------------------


def test_the_checklist_walked_is_the_core_one_and_nothing_more():
    """Since DR-437's four types, a requested behaviour is walked through the
    core failure modes only; the per-type checks the ten old types added were
    removed with them (#466)."""
    capture: list = []
    client = client_dispatching(_answer([_defect()]), capture=capture)

    enumerate_defects(
        [_obligation(obligation_type=ObligationType.REQUESTED_BEHAVIOR)], _change_set(), client
    )

    prompt = capture[0]["prompt"]
    for defect_type in CORE:
        assert defect_type.value in prompt
    for removed in (DefectType.BOUNDARY_WRONG_SIDE, DefectType.ERROR_SWALLOWED):
        assert removed.value not in prompt, "a removed per-type check reached this call"


def test_the_core_checklist_is_walked_for_every_enumerable_type():
    for obligation_type in CHECKLIST:
        assert set(CORE) <= set(checklist_for(obligation_type)), obligation_type


def test_the_escape_is_offered_alongside_the_checklist():
    """DR-312 decision 4: a defect that fits no entry is recorded as `other`
    rather than forced into the nearest slot."""
    capture: list = []
    client = client_dispatching(_answer([_defect()]), capture=capture)

    enumerate_defects([_obligation()], _change_set(), client)

    assert DefectType.OTHER.value in capture[0]["prompt"]


def test_a_defect_typed_other_is_recorded_as_such():
    client = client_dispatching(_answer([_defect(defect_type=DefectType.OTHER.value)]))

    defect = enumerate_defects([_obligation()], _change_set(), client)[0].defects[0]

    assert defect.type is DefectType.OTHER


def test_a_test_demand_criterion_gets_no_set_at_all_rather_than_an_empty_one():
    """DR-313 decision 2, and the distinction it turns on.

    The enumerator may never see a test, and a `test_demand` obligation is about
    a test — so it is excluded. Excluded is not the same as empty: an empty set
    claims "looked, found no plausible static defect", which would be a false
    negative wearing a reason.
    """
    client = client_dispatching(_answer([_defect()]))

    sets = enumerate_defects(
        [
            _obligation("behaviour"),
            _obligation("demand", obligation_type=ObligationType.TEST_DELIVERABLE),
            _obligation("judgement", obligation_type=ObligationType.CONSTRAINT),
        ],
        _change_set(),
        client,
    )

    assert [entry.obligation_id for entry in sets] == ["behaviour"]
    assert not enumerable(ObligationType.TEST_DELIVERABLE)
    assert not enumerable(ObligationType.CONSTRAINT)


# --- carry ------------------------------------------------------------------


def _enumerated(client, obligations, change_set, prior=None):
    return enumerate_defects(obligations, change_set, client, prior=prior)


class _Counting:
    """A client that answers as `client_dispatching` does and counts the calls."""

    def __init__(self, answer: dict):
        self.calls = 0
        capture: list = []
        self._capture = capture
        self.client = client_dispatching(answer, capture=capture)
        original = self.client.complete

        def counted(*args, **kwargs):
            if kwargs.get("stage") == "defect enumeration":
                self.calls += 1
            return original(*args, **kwargs)

        self.client.complete = counted  # type: ignore[method-assign]


def test_a_set_is_reused_when_the_criterion_and_its_implicated_regions_are_unchanged():
    """The mandate's carry rule, exercised as two continued runs.

    Asserted on the call count, not only on the result: a set that came back
    identical because the stage re-asked and got the same answer is not a
    carried set, and the whole point of the carry is the call not being made.
    """
    counting = _Counting(_answer([_defect()]))
    obligations = [_obligation()]
    change_set = _change_set()

    first = _enumerated(counting.client, obligations, change_set)
    assert counting.calls == 1

    second = _enumerated(counting.client, obligations, change_set, prior=first)

    assert counting.calls == 1, "the set was produced again although nothing moved"
    assert second[0].carried_from, "a reused set does not say it was reused"
    assert [d.description for d in second[0].defects] == [d.description for d in first[0].defects]


def test_a_criterion_whose_text_changed_keeps_no_part_of_its_earlier_set():
    counting = _Counting(_answer([_defect()]))
    change_set = _change_set()

    first = _enumerated(counting.client, [_obligation()], change_set)
    reworded = [_obligation(description="The daily rate uses the calendar month's real length.")]
    second = _enumerated(counting.client, reworded, change_set, prior=first)

    assert counting.calls == 2, "a reworded criterion was not re-enumerated"
    assert second[0].carried_from is None
    assert second[0].carry_key != first[0].carry_key


def test_changing_one_criterion_leaves_every_other_criterion_s_set_reused():
    """The carry is per criterion, so one rewording costs one call.

    This is the property that makes `--continue` worth having: without it a
    single edited bullet re-enumerates the whole mandate, and the figures either
    side of the edit stop being comparable.
    """
    counting = _Counting(_answer([_defect()]))
    change_set = _change_set()
    first_run = [_obligation("a"), _obligation("b", description="A second criterion entirely.")]

    first = _enumerated(counting.client, first_run, change_set)
    assert counting.calls == 2

    second_run = [_obligation("a"), _obligation("b", description="A second criterion, reworded.")]
    second = _enumerated(counting.client, second_run, change_set, prior=first)

    assert counting.calls == 3, "an untouched criterion was re-enumerated"
    by_id = {entry.obligation_id: entry for entry in second}
    assert by_id["a"].carried_from
    assert by_id["b"].carried_from is None


def test_a_set_is_produced_again_when_the_contents_of_its_implicated_region_change():
    """The other half of the rule, and the half a file-touch comparison misses.

    #293 deleted the touched-file test because it fires when a byte-identical
    region moves within a file. This is keyed on the region's CONTENTS, so it
    fires when — and only when — the implicated code really changed.
    """
    counting = _Counting(_answer([_defect()]))

    first = _enumerated(counting.client, [_obligation()], _change_set())
    moved = _change_set(source="+def prorate(monthly, days):\n+    return monthly / days\n")
    second = _enumerated(counting.client, [_obligation()], moved, prior=first)

    assert counting.calls == 2
    assert second[0].carried_from is None


def test_a_carried_set_is_re_identified_onto_this_run_s_criterion_id():
    """Ids are model-chosen and move; the carry matches on text.

    Without the re-identification a carried set would keep the previous run's
    obligation id and every consumer that joins by id would silently lose it.
    """
    counting = _Counting(_answer([_defect()]))
    change_set = _change_set()

    first = _enumerated(counting.client, [_obligation("old-id")], change_set)
    second = _enumerated(counting.client, [_obligation("new-id")], change_set, prior=first)

    assert counting.calls == 1
    assert second[0].obligation_id == "new-id"
    assert {defect.obligation_id for defect in second[0].defects} == {"new-id"}


def test_the_carry_identity_is_the_text_the_enumerator_was_shown():
    """Neither more nor less: a field the prompt never renders would
    re-enumerate on a change that could not have altered the answer."""
    same = obligation_text(_obligation("one"))
    renamed = obligation_text(_obligation("two"))
    reworded = obligation_text(_obligation("one", description="Something else."))

    assert same == renamed
    assert same != reworded


# --- wiring -----------------------------------------------------------------


_TASK = (
    "# Task\nThe billing export prorates a partial month.\n\n"
    "## Constraints\n- The daily rate is the monthly price divided by the days in that month\n"
)

_QUOTE = "The daily rate is the monthly price divided by the days in that month"

# The decomposition the wiring tests run over. Supplied rather than left to the
# double's empty default: with no obligations the pipeline has nothing to
# enumerate against, and every assertion below would pass vacuously on a review
# that never reached this stage.
_DECOMPOSITION = {
    "obligations": [
        {
            "id": "daily-rate",
            "description": f"{_QUOTE}.",
            "type": "requested_behavior",
            "importance": "normal",
            "explicit": True,
            "observable_behavior": "prorate(300, 31) divides by 31",
            "source_quote": _QUOTE,
        }
    ],
    "open_questions": [],
    "requirement_dispositions": [],
}


def _repo(tmp_path):
    import subprocess

    repo = tmp_path / "repo"
    repo.mkdir(parents=True)

    def git(*args):
        return subprocess.run(
            ["git", *args], cwd=repo, capture_output=True, text=True, check=True
        ).stdout.strip()

    git("init", "-q")
    git("config", "user.email", "t@example.com")
    git("config", "user.name", "t")
    (repo / "billing.py").write_text("def prorate(monthly, days):\n    return monthly\n")
    git("add", "-A")
    git("commit", "-qm", "base")
    base = git("rev-parse", "HEAD")
    (repo / "billing.py").write_text("def prorate(monthly, days):\n    return monthly / 30\n")
    git("add", "-A")
    git("commit", "-qm", "head")
    return repo, base, git("rev-parse", "HEAD")


def _review_over(built, answer: dict | None = None):
    """One review over an already-built repo.

    Two reviews that must agree byte for byte have to run over the SAME repo.
    Building one each would compare reviews whose `reviewed_revision` differs:
    the two repos hold identical content but their commits are stamped with the
    time they were made, so the head SHAs match only when both landed inside the
    same second. That is a test that passes most of the time, which is worse
    than one that does not exist.
    """
    repo, base, head = built
    client = client_dispatching(
        {"_Decomposition": _DECOMPOSITION, **(answer or _answer([_defect(code_refs=[])]))}
    )
    return run_review(
        task_text=_TASK,
        change_set=extract_change_set(repo, base, head),
        repo=repo,
        client=client,
        reviewed_revision=head,
    )


def _reviewed(tmp_path, answer: dict | None = None):
    return _review_over(_repo(tmp_path), answer)


def test_the_pipeline_really_calls_the_enumerator(tmp_path):
    """The wiring, not the function.

    Defect injection has repeatedly found a helper with a good unit test that
    the pipeline never calls (CLAUDE.md), so the acceptance is asserted on a
    real `run_review` rather than on `enumerate_defects` alone.
    """
    review = _reviewed(tmp_path)

    assert review.defect_sets, "the pipeline produced no defect sets"
    assert any(entry.defects for entry in review.defect_sets)


def test_the_review_reports_the_recorded_ways_of_failing(tmp_path):
    review = _reviewed(tmp_path)

    rendered = render_report(review)

    assert "Ways the change could fail a criterion" in rendered
    for entry in review.defect_sets:
        for defect in entry.defects:
            assert defect.id in rendered, "a defect is not named by its identifier in the report"
            assert defect.type.value in rendered


def test_the_report_says_when_a_set_was_reused_rather_than_produced_again(tmp_path):
    review = _reviewed(tmp_path)
    carried = review.model_copy(
        update={
            "defect_sets": [
                entry.model_copy(update={"carried_from": "an-earlier-key"})
                for entry in review.defect_sets
            ]
        }
    )

    assert "reused from an earlier run" in render_report(carried)
    assert "reused from an earlier run" not in render_report(review)


def test_a_reasoned_empty_enumeration_takes_its_own_class_rather_than_an_extreme(tmp_path):
    """What the enumeration reaches, now that it reaches the rating (#316).

    This used to assert the opposite: that two reviews differing only in whether
    the enumerator found anything were identical everywhere but `defect_sets`.
    That advisory guarantee is what the cutover ends, and the interesting case is
    the one DR-312 resolved question 3 names — a criterion nobody could think of
    a way to break is neither strongly supported nor unsupported.

    Both extremes are wrong for opposite reasons. `strongly_supported` would let
    looking least earn the strongest rating, which is #252. `unsupported` would
    prescribe a test for a failure nobody believes can happen.
    """
    built = _repo(tmp_path)
    with_defects = _review_over(built, _answer([_defect(code_refs=[])]))
    without = _review_over(built, _answer([], reason="Nothing plausible."))

    assert any(entry.defects for entry in with_defects.defect_sets)
    assert not any(entry.defects for entry in without.defect_sets)

    def classes(review):
        return {
            obligation.evidence_class
            for obligation in review.obligation_map
            if obligation.required_evidence.requires_tests
        }

    assert classes(without) == {"no_plausible_defect"}
    assert "no_plausible_defect" not in classes(with_defects)


def test_an_empty_enumeration_and_a_populated_one_do_not_produce_the_same_review(tmp_path):
    """The difference the cutover creates, stated as a difference.

    The guarantee this replaces was that the two reviews agreed byte for byte
    outside `defect_sets`. Asserting only the classes above would still pass if
    the enumeration reached the rating and nothing else; this fails unless the
    enumeration genuinely propagates.
    """
    built = _repo(tmp_path)
    with_defects = _review_over(built, _answer([_defect(code_refs=[])]))
    without = _review_over(built, _answer([], reason="Nothing plausible."))

    def apart(review):
        return review.model_copy(update={"defect_sets": []}).to_canonical_json()

    assert apart(with_defects) != apart(without)


def test_the_enumerated_sets_survive_a_round_trip_through_persisted_state(tmp_path):
    """Defects persist with the rest of the review, unchanged."""
    from acceptance.review_state import Review

    review = _reviewed(tmp_path)

    reloaded = Review.model_validate_json(review.to_canonical_json())

    assert reloaded.defect_sets == review.defect_sets
    assert reloaded.to_canonical_json() == review.to_canonical_json()


_EXCLUSION_QUOTE = "The invoice layout is unchanged"

_TASK_WITH_EXCLUSION = _TASK + f"\n## Scope exclusions\n- {_EXCLUSION_QUOTE}\n"

# Two criteria, one owed tests and one owed none. The descriptions are distinct
# phrases so a prompt can be searched for either without matching the other.
_DECOMPOSITION_WITH_EXCLUSION = {
    **_DECOMPOSITION,
    "obligations": [
        *_DECOMPOSITION["obligations"],
        {
            "id": "invoice-layout-unchanged",
            "description": f"{_EXCLUSION_QUOTE}.",
            "type": "compatibility",
            "importance": "normal",
            "explicit": True,
            "observable_behavior": "the invoice template is not edited",
            "source_quote": _EXCLUSION_QUOTE,
            "required_evidence": "code_only",
            "required_evidence_reason": "no test can assert that excluded work was not done",
        },
    ],
}


def test_a_criterion_owed_no_test_is_never_offered_to_the_enumerator(tmp_path):
    """#327, asserted on the requests as sent rather than on the output.

    An obligation offered to the enumerator and then dropped reads the same
    from the output as one never offered (#266), and the cost is the call.
    The criterion owed tests is the control: without it, a pipeline that
    enumerated nothing at all would pass.
    """
    repo, base, head = _repo(tmp_path)
    capture: list = []
    client = client_dispatching(
        {"_Decomposition": _DECOMPOSITION_WITH_EXCLUSION, **_answer([_defect(code_refs=[])])},
        capture=capture,
    )

    review = run_review(
        task_text=_TASK_WITH_EXCLUSION,
        change_set=extract_change_set(repo, base, head),
        repo=repo,
        client=client,
        reviewed_revision=head,
    )

    by_id = {o.id: o for o in review.obligation_map}
    assert not by_id["invoice-layout-unchanged"].required_evidence.requires_tests
    assert by_id["daily-rate"].required_evidence.requires_tests

    enumeration = [call["prompt"] for call in capture if call["schema"] == "_Enumeration"]
    assert any(_QUOTE in prompt for prompt in enumeration), "the control was not enumerated"
    assert not any(_EXCLUSION_QUOTE in prompt for prompt in enumeration)
    assert {entry.obligation_id for entry in review.defect_sets} == {"daily-rate"}


def test_two_runs_over_the_same_input_agree_byte_for_byte(tmp_path):
    """M0.5, over the stage this issue adds."""
    built = _repo(tmp_path)
    first = _review_over(built)
    second = _review_over(built)

    assert first.to_canonical_json() == second.to_canonical_json()
    assert render_report(first) == render_report(second)


def test_a_requested_behavior_is_walked_through_the_four_general_modes_only():
    """#449: a synthesized behaviour says only that it is a behaviour, so no
    type-specific failure mode applies; the other three synthesized types are
    not enumerated at all (a constraint and a scope exclusion are owed no test,
    and a test deliverable is about a test the enumerator may not see)."""
    assert checklist_for(ObligationType.REQUESTED_BEHAVIOR) == CORE
    assert len(CORE) == 4
    for obligation_type in (
        ObligationType.CONSTRAINT,
        ObligationType.SCOPE_EXCLUSION,
        ObligationType.TEST_DELIVERABLE,
    ):
        assert not enumerable(obligation_type), obligation_type
