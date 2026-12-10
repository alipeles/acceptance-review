"""`--continue` carries claims and reports the obligation set's change (#443).

The unit-level tests build claims twice, the second time continuing the first,
each time with a FRESH client: a fresh client has an empty transcript store, so
any call the continued run makes reaches the test's completion function and is
counted. A shared client could answer a repeated request from its own store and
hide the call.

The CLI tests go through `main`, so they show the commands actually use the
carry, not only that the helper works.
"""

from __future__ import annotations

import json
import re

import pytest

from acceptance import cli
from acceptance.config import RunConfig
from acceptance.pipeline import run_review
from acceptance.requirement.changes import compare_obligations, render_changes
from acceptance.requirement.claims import build_claims, split_units, unit_carry_key
from acceptance.requirement.ledger import LedgerEntry
from acceptance.requirement.task_file import parse_task_file
from acceptance.review_state import (
    ChangeSet,
    Claim,
    ClaimSet,
    Obligation,
    ObligationType,
    Reference,
    TextSpan,
    UnitDecision,
)
from acceptance.serialization import canonical_json
from tests.support import _fake_response, _supplied_enum, client_dispatching, model_client_with

_MANDATE = """\
# Task
The export writes dates in local time today. Make it write them in UTC.

## Constraints
- Implement the change using the existing clock module.

## Acceptance
- Every exported date ends in Z.
"""


def _client(decision: str, asked: list[list[str]], seed: int | None = None):
    """A fresh client answering every unit it is asked about with `decision`.

    Appends the unit ids of each call to `asked`, one list per call.
    """

    def completion_fn(**kwargs):
        ids = _supplied_enum("unit_id", **kwargs)
        asked.append(ids)
        return _fake_response(
            json.dumps(
                {"decisions": [{"unit_id": i, "reason": "r", "decision": decision} for i in ids]}
            )
        )

    client = model_client_with(completion_fn)
    client.seed = seed
    return client


def _entry(claim_set: ClaimSet, client, obligations=()) -> LedgerEntry:
    return LedgerEntry(
        run_id="run-1",
        claim_set=claim_set,
        claim_carry_key=unit_carry_key(client),
        obligations=list(obligations),
    )


def _first_run(mandate: str = _MANDATE, decision: str = "feeds"):
    asked: list[list[str]] = []
    client = _client(decision, asked)
    claim_set = build_claims(parse_task_file(mandate), client)
    assert len(asked) == 1
    return claim_set, client


# --- Acceptance 1: an unchanged mandate ------------------------------------


def test_an_unchanged_mandate_carries_byte_identical_claims_and_makes_no_call():
    first, client = _first_run()

    asked: list[list[str]] = []
    second = build_claims(
        parse_task_file(_MANDATE), _client("background", asked), prior=_entry(first, client)
    )

    assert asked == []
    assert canonical_json(second.to_dict()) == canonical_json(first.to_dict())


def test_without_a_prior_the_same_mandate_is_asked_about_again():
    """The control for the test above: the fresh client does call when nothing
    is carried, so its silence there is the carry and not the double."""
    asked: list[list[str]] = []
    build_claims(parse_task_file(_MANDATE), _client("feeds", asked))

    assert len(asked) == 1 and len(asked[0]) == len(split_units(parse_task_file(_MANDATE)))


# --- Acceptance 2: a mandate changed on one line ---------------------------


def test_a_mandate_changed_on_one_line_asks_about_that_unit_only():
    first, client = _first_run()
    changed = _MANDATE.replace("ends in Z.", "ends in Z or +00:00.")

    asked: list[list[str]] = []
    second = build_claims(
        parse_task_file(changed), _client("unsure", asked), prior=_entry(first, client)
    )

    edited = next(u for u in second.units if "+00:00" in u.span.text)
    assert asked == [[edited.id]]
    # The edited unit carries this run's answer; every other unit the first
    # run's, word for word and decision for decision.
    assert edited.decision is UnitDecision.UNSURE
    before = {u.span.text: u for u in first.units}
    for unit in second.units:
        if unit.id != edited.id:
            assert unit == before[unit.span.text]


def test_a_line_added_above_carries_the_rest_at_their_new_lines():
    first, client = _first_run()
    changed = _MANDATE.replace("# Task\n", "# Task\nDates are user-visible.\n\n")

    asked: list[list[str]] = []
    second = build_claims(
        parse_task_file(changed), _client("feeds", asked), prior=_entry(first, client)
    )

    added = next(u for u in second.units if "user-visible" in u.span.text)
    assert asked == [[added.id]]
    for claim in second.claims:
        assert changed[claim.span.start : claim.span.end] == claim.text
        assert claim.line == changed.count("\n", 0, claim.span.start) + 1


def test_a_carried_background_decision_stays_background():
    first, client = _first_run(decision="background")
    assert first.claims == []

    asked: list[list[str]] = []
    second = build_claims(
        parse_task_file(_MANDATE), _client("feeds", asked), prior=_entry(first, client)
    )

    assert asked == []
    assert second.claims == []


def test_a_unit_the_continued_run_left_undecided_is_asked_again():
    first, client = _first_run()
    undecided_id = first.units[1].id
    first = first.model_copy(
        update={
            "units": [
                u.model_copy(update={"decided": False}) if u.id == undecided_id else u
                for u in first.units
            ]
        }
    )

    asked: list[list[str]] = []
    build_claims(parse_task_file(_MANDATE), _client("feeds", asked), prior=_entry(first, client))

    assert asked == [[undecided_id]]


def test_a_different_seed_carries_nothing():
    first, client = _first_run()

    asked: list[list[str]] = []
    build_claims(
        parse_task_file(_MANDATE),
        _client("feeds", asked, seed=12345),
        prior=_entry(first, client),
    )

    assert len(asked) == 1 and len(asked[0]) == len(first.units)


def test_an_entry_without_claims_carries_nothing():
    """An entry written before #443 has no claim set; every unit is asked."""
    asked: list[list[str]] = []
    build_claims(parse_task_file(_MANDATE), _client("feeds", asked), prior=LedgerEntry(run_id="x"))

    assert len(asked) == 1


def test_the_pipeline_passes_the_continued_run_to_claim_construction(tmp_path):
    """Wiring: `run_review` makes no unit-classification call when it continues
    a run over the same mandate."""
    first, client = _first_run()
    capture: list[dict] = []
    review = run_review(
        task_text=_MANDATE,
        change_set=ChangeSet(base_revision="a", head_revision="b"),
        repo=tmp_path,
        client=client_dispatching({}, capture=capture),
        reviewed_revision="b",
        ledger_prior=_entry(first, client),
    )

    assert "_UnitDecisions" not in [call["schema"] for call in capture]
    assert canonical_json(review.claim_set.to_dict()) == canonical_json(first.to_dict())


# --- Acceptance 3: the change report ---------------------------------------


def _claim(number: int, text: str) -> Claim:
    return Claim(
        id=f"claim-{number:02d}",
        unit_id=f"unit-{number:02d}",
        line=number,
        span=TextSpan(start=0, end=len(text), text=text),
    )


def _obligation(oid: str, description: str, *claim_ids: str) -> Obligation:
    return Obligation(
        id=oid,
        description=description,
        type=ObligationType.REQUESTED_BEHAVIOR,
        importance="normal",
        explicit=True,
        observable_behavior="...",
        claims=[Reference(kind="claim", id=c) for c in claim_ids],
    )


def test_added_removed_and_reworded_obligations_are_listed_with_their_claim_ids():
    utc, zulu, clock = "Write dates in UTC.", "Dates end in Z.", "Use the clock module."
    before_claims = ClaimSet(claims=[_claim(1, utc), _claim(2, zulu)])
    # A line inserted above renumbers every claim; the comparison must not
    # read that as a change.
    after_claims = ClaimSet(claims=[_claim(2, utc), _claim(3, zulu), _claim(4, clock)])
    before = [
        _obligation("obl-1", "Dates are written in UTC.", "claim-01"),
        _obligation("obl-2", "Each date ends in Z.", "claim-02"),
    ]
    after = [
        _obligation("obl-1", "Exported dates are in UTC.", "claim-02"),
        _obligation("obl-3", "The clock module supplies the time.", "claim-04"),
    ]

    changes = compare_obligations(before, before_claims, after, after_claims)

    assert [(c.obligation_id, c.claim_ids) for c in changes.added] == [("obl-3", ["claim-04"])]
    assert [(c.obligation_id, c.claim_ids) for c in changes.removed] == [("obl-2", ["claim-02"])]
    assert [
        (c.previous_id, c.obligation_id, c.previous_description, c.description, c.claim_ids)
        for c in changes.reworded
    ] == [
        ("obl-1", "obl-1", "Dates are written in UTC.", "Exported dates are in UTC.", ["claim-02"])
    ]
    rendered = render_changes(changes)
    assert "1 added, 1 removed, 1 reworded" in rendered
    assert "obl-3" in rendered and "claim-04" in rendered


def test_the_same_obligation_under_another_id_is_not_a_change():
    claims = ClaimSet(claims=[_claim(1, "Write dates in UTC.")])
    changes = compare_obligations(
        [_obligation("obl-a", "Dates are in UTC.", "claim-01")],
        claims,
        [_obligation("obl-b", "Dates are in UTC.", "claim-01")],
        claims,
    )

    assert changes.empty
    assert render_changes(changes) == "Obligation changes since the continued run: none\n"


def test_an_obligation_citing_nothing_is_never_paired_as_reworded():
    claims = ClaimSet()
    changes = compare_obligations(
        [_obligation("obl-a", "One thing.")], claims, [_obligation("obl-b", "Another.")], claims
    )

    assert [c.obligation_id for c in changes.added] == ["obl-b"]
    assert [c.obligation_id for c in changes.removed] == ["obl-a"]
    assert changes.reworded == []


# --- Through the CLI --------------------------------------------------------


@pytest.fixture
def scripted(monkeypatch):
    """`main`'s client, answering synthesis from `state["synthesis"]`.

    Each `main` call builds a fresh client (fresh transcript store), so every
    call it makes is captured in `state["calls"]`.
    """
    state: dict = {"synthesis": {"obligations": []}, "calls": []}

    def build(self, completion_fn=None):
        return client_dispatching(
            {"_Synthesis": state["synthesis"]},
            model=self.model,
            temperature=self.temperature,
            seed=self.seed,
            capture=state["calls"],
        )

    monkeypatch.setattr(RunConfig, "build_client", build)
    return state


def _obligations(*pairs: tuple[str, str, str]) -> dict:
    """A synthesis answer: (id, description, quote of the claim it cites)."""
    return {
        "obligations": [
            {"id": oid, "description": description, "source_quote": quote}
            for oid, description, quote in pairs
        ]
    }


def _run_id(err: str) -> str:
    match = re.search(r"^run (\w+)$", err, re.MULTILINE)
    assert match, err
    return match.group(1)


def test_decompose_continued_carries_claims_and_reports_the_change(
    tmp_path, monkeypatch, capsys, scripted
):
    monkeypatch.chdir(tmp_path)
    task = tmp_path / "task.md"
    task.write_text(_MANDATE)

    scripted["synthesis"] = _obligations(
        ("obl-utc", "Dates are written in UTC.", "Make it write them in UTC."),
        ("obl-z", "Each date ends in Z.", "Every exported date ends in Z."),
    )
    assert cli.main(["decompose", "--task", str(task)]) == 0
    first_run = _run_id(capsys.readouterr().err)
    assert "_UnitDecisions" in [c["schema"] for c in scripted["calls"]]

    scripted["calls"].clear()
    scripted["synthesis"] = _obligations(
        ("obl-utc", "Exported dates are in UTC.", "Make it write them in UTC."),
        ("obl-clock", "The clock module supplies the time.", "existing clock module"),
    )
    assert cli.main(["decompose", "--task", str(task), "--continue", first_run]) == 0
    out = capsys.readouterr().out

    assert "_UnitDecisions" not in [c["schema"] for c in scripted["calls"]]
    assert "_Synthesis" in [c["schema"] for c in scripted["calls"]]
    assert "Obligation changes since the continued run: 1 added, 1 removed, 1 reworded" in out
    assert re.search(r"added\s+obl-clock: The clock module supplies the time\.", out)
    assert re.search(r"removed\s+obl-z: Each date ends in Z\.", out)
    assert re.search(r"reworded\s+obl-utc \(was obl-utc\)", out)
    assert "claims: claim-" in out


def test_decompose_without_continue_reports_no_change_section(
    tmp_path, monkeypatch, capsys, scripted
):
    monkeypatch.chdir(tmp_path)
    task = tmp_path / "task.md"
    task.write_text(_MANDATE)

    assert cli.main(["decompose", "--task", str(task)]) == 0

    assert "Obligation changes" not in capsys.readouterr().out


def test_check_continued_carries_claims_and_reports_the_change_on_stderr(
    git_repo, tmp_path, capsys, scripted
):
    task = tmp_path / "task.md"
    task.write_text(_MANDATE)
    args = ["check", "--task", str(task), "--base", git_repo["base"], "--head", git_repo["head"]]

    scripted["synthesis"] = _obligations(
        ("obl-z", "Each date ends in Z.", "Every exported date ends in Z."),
    )
    assert cli.main(args) == 0
    first_run = _run_id(capsys.readouterr().err)

    scripted["calls"].clear()
    task.write_text(_MANDATE.replace("ends in Z.", "ends in Z or +00:00."))
    scripted["synthesis"] = _obligations(
        ("obl-z", "Each date ends in Z or +00:00.", "ends in Z or +00:00."),
    )
    assert cli.main([*args, "--continue", first_run]) == 0
    err = capsys.readouterr().err

    unit_calls = [c for c in scripted["calls"] if c["schema"] == "_UnitDecisions"]
    assert len(unit_calls) == 1
    # Only the edited line's unit was offered.
    asked = re.findall(r"^\[(unit-\d+)\]", unit_calls[0]["prompt"], re.MULTILINE)
    assert len(asked) == 1
    assert "Obligation changes since the continued run: 0 added, 0 removed, 1 reworded" in err
    assert "now: Each date ends in Z or +00:00." in err
