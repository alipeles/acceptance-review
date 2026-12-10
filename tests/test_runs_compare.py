"""Comparing two runs (#464): the read layer's `Runs.compare`, the CLI's
`acceptance run <id> --compare <other>`, the viewer's API route and the
Compare screen's formatting.

Covers the Acceptance items that can be checked without a person:

- for two fixture runs with one reworded obligation and one moved rating, the
  comparison lists exactly those two differences;
- two replayed runs over the same input compare as identical in results, with
  differences only in time;
- a changed rating shows both chains and marks the first step at which they
  differ;
- when inputs are identical and results differ, the comparison says so in one
  sentence at the top, and when they are not, it names the inputs that differ;
- `--compare --json` is exactly the read-layer structure the screen is drawn from.

"The owner signs off the screen against an approved mockup" is a person's
judgement and is not tested here. The runs are written into a temporary store
by `tests/viewer_runs.py`.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from acceptance.runs import Runs
from acceptance.runs_compare import NotComparable, StepState, headline
from acceptance.viewer.server import make_server
from tests.viewer_runs import (
    COMPARE_RUN,
    D466_RUN,
    FIXTURE_CHECK,
    MOVED,
    OTHER_HEAD,
    RENAMED,
    REPLAY_FIRST,
    REPLAY_SECOND,
    REWORDED,
    _copy_run,
    _rewrite,
    write_call_states,
    write_compare_states,
)

REPO = Path(__file__).resolve().parents[1]
FORMAT_JS = (
    REPO / "src" / "acceptance" / "viewer" / "static" / "js" / "screens" / "compare-format.js"
)
HARNESS = Path(__file__).resolve().parent / "viewer_call_format_harness.mjs"
PAIRS = [(COMPARE_RUN, FIXTURE_CHECK), (REPLAY_SECOND, REPLAY_FIRST), (OTHER_HEAD, FIXTURE_CHECK)]


@pytest.fixture(scope="module")
def repo(tmp_path_factory):
    root = tmp_path_factory.mktemp("repo")
    runs = root / ".acceptance" / "runs"
    write_call_states(runs, tmp_path_factory.mktemp("transcripts"))
    write_compare_states(runs)
    return root


@pytest.fixture(scope="module")
def runs(repo) -> Runs:
    return Runs(repo / ".acceptance" / "runs")


def _cli(repo: Path, *argv: str, check: bool = True) -> subprocess.CompletedProcess:
    entry = "import sys; from acceptance.cli import main; sys.exit(main())"
    return subprocess.run(
        [sys.executable, "-c", entry, *argv], cwd=repo, capture_output=True, text=True, check=check
    )


# --- the two-difference fixture ---------------------------------------------------


def test_the_fixture_pair_lists_exactly_the_reworded_obligation_and_the_moved_rating(runs):
    c = runs.compare(COMPARE_RUN, FIXTURE_CHECK)
    assert c.differences == 2
    assert c.counts.model_dump() == {
        "in_both": 2,
        "added": 0,
        "removed": 0,
        "reworded": 1,
        "changed": 1,
        "unchanged": 0,
    }
    assert not c.added and not c.removed
    reworded = [m for m in c.matched if m.reworded]
    changed = [m for m in c.matched if m.changes]
    assert [(m.first_id, m.second_id, m.matched_by) for m in reworded] == [
        ("equal-payments", RENAMED, "claims")
    ]
    assert reworded[0].second_description == REWORDED
    assert not reworded[0].changes
    assert [(m.second_id, m.changes) for m in changed] == [(MOVED, ["rating", "recommendation"])]
    assert (changed[0].first.evidence_class, changed[0].second.evidence_class) == (
        "partially_supported",
        "strongly_supported",
    )
    # Every run-level result that counts is the same.
    assert all(v.same for v in c.run_level if v.counted)


def test_the_earlier_run_is_first_whichever_was_named(runs):
    one = runs.compare(COMPARE_RUN, FIXTURE_CHECK)
    two = runs.compare(FIXTURE_CHECK, COMPARE_RUN)
    assert one.model_dump() == two.model_dump()
    assert one.first.run.run_id == FIXTURE_CHECK
    assert one.continues is True


def test_a_reworded_obligation_under_the_same_id_is_matched_by_id(tmp_path):
    root = tmp_path / "runs"
    shutil.copytree(
        REPO / "tests" / "fixtures" / "run-records" / "runs" / FIXTURE_CHECK, root / FIXTURE_CHECK
    )
    directory = _copy_run(root, "same-id-reworded", started_at="2026-12-10T08:00:00+00:00")

    def reword(value):
        if (
            isinstance(value, dict)
            and value.get("id") == "equal-payments"
            and "observable_behavior" in value
        ):
            return value | {"description": "Each payment is equal"}
        return value

    _rewrite(directory, reword)
    c = Runs(root).compare("same-id-reworded", FIXTURE_CHECK)
    assert [(m.second_id, m.matched_by, m.reworded) for m in c.matched if m.reworded] == [
        ("equal-payments", "id", True)
    ]
    assert c.differences == 1


# --- two replayed runs over the same input ------------------------------------------


def test_two_replayed_runs_over_the_same_input_differ_only_in_time(runs):
    c = runs.compare(REPLAY_SECOND, REPLAY_FIRST)
    assert c.inputs_identical and c.results_identical
    assert c.differences == 0
    assert c.usage_differs == ["time"]
    assert c.headline == "The inputs are identical and so are the results; only the time differs."
    assert all(not m.changes and not m.reworded for m in c.matched)
    assert all(s.replayed == s.second_calls and s.asked_again == 0 for s in c.stages)


# --- both chains and the first differing step ---------------------------------------


def test_a_changed_rating_shows_both_chains_and_marks_the_first_differing_step(runs):
    c = runs.compare(COMPARE_RUN, FIXTURE_CHECK)
    moved = next(m for m in c.matched if m.second_id == MOVED)
    states = {s.title: s.state for s in moved.chain}
    assert [s.n for s in moved.chain if s.state is StepState.FIRST] == [5]
    assert states["Pair verdicts"] is StepState.FIRST
    assert states["Rating"] is StepState.ALSO
    assert states["Defects listed"] is StepState.SAME
    pairs = next(s for s in moved.chain if s.n == 5)
    assert pairs.stage == "defect-to-test pair mapping"
    assert pairs.changed == ["wrong-amount × test_loan.py::test_returns_a_payment_for_each_month"]
    before = {i.key: i.value for i in pairs.first.items}
    after = {i.key: i.value for i in pairs.second.items}
    assert before[pairs.changed[0]] == "does not kill"
    assert after[pairs.changed[0]] == "kills"
    # Each side links the calls of its own run's step.
    assert pairs.first.calls and pairs.second.calls
    # Obligations whose results did not change carry no chain.
    assert all(not m.chain for m in c.matched if not m.changes)


# --- the sentence at the top --------------------------------------------------------


def test_identical_inputs_and_different_results_are_said_in_one_sentence(runs):
    c = runs.compare(COMPARE_RUN, FIXTURE_CHECK)
    assert c.inputs_identical and not c.results_identical
    assert c.headline == (
        "The inputs are identical and the results differ in 2 places, so the difference is "
        "the tool's own variance."
    )


def test_different_inputs_are_named_and_rule_out_the_variance_sentence(runs):
    c = runs.compare(OTHER_HEAD, FIXTURE_CHECK)
    assert not c.inputs_identical
    assert c.differing_inputs == ["head", "tool version"]
    assert "own variance alone" in c.headline and "head and tool version" in c.headline
    assert "so the difference is the tool's own variance" not in c.headline


def test_a_different_tool_version_alone_rules_out_the_variance_sentence():
    said = headline(False, ["tool version"], 3, [])
    assert said.startswith("The inputs differ (tool version)")
    assert "so the difference is the tool's own variance." not in said


def test_mode_and_continues_are_shown_and_not_counted(runs):
    c = runs.compare(COMPARE_RUN, FIXTURE_CHECK)
    rows = {r.name: r for r in c.inputs}
    assert not rows["continues"].same and not rows["continues"].counted
    assert not rows["mode"].counted
    assert {r.name for r in c.inputs if r.counted} == {
        "task digest",
        "base",
        "head",
        "model",
        "embedding model",
        "seed",
        "temperature",
        "tests per batch",
        "stop after kills",
        "link distance",
        "tool version",
    }


# --- the steps' time, calls and spend ------------------------------------------------


def test_the_second_runs_calls_are_split_into_replayed_reused_and_asked_again(runs):
    c = runs.compare(COMPARE_RUN, FIXTURE_CHECK)
    by = {s.name: s for s in c.stages}
    enumeration = by["defect enumeration"]
    assert (enumeration.first_calls, enumeration.second_calls) == (2, 1)
    assert (enumeration.replayed, enumeration.reused, enumeration.asked_again) == (1, 1, 0)
    mapping = by["defect-to-test pair mapping"]
    assert mapping.asked_again == 3 and mapping.replayed == 4
    assert c.second.totals.run_spend_usd == pytest.approx(sum(s.second_spend_usd for s in c.stages))


# --- the pairs offered ----------------------------------------------------------------


def test_the_pairs_offered_come_in_the_owners_order(runs):
    offered = runs.compare_choices(COMPARE_RUN).choices
    relations = [c.relation for c in offered]
    assert offered[0].run_id == FIXTURE_CHECK and relations[0] == "continued"
    assert relations == sorted(
        relations, key=["continued", "same head", "same task", "same command"].index
    )
    assert {c.run_id for c in offered if c.relation == "same head"} >= {REPLAY_FIRST, REPLAY_SECOND}
    assert [c.run_id for c in offered if c.relation == "same task"] == [OTHER_HEAD]
    assert all(c.run_id != COMPARE_RUN for c in offered)


def test_two_commands_or_one_run_are_not_compared(runs, repo):
    with pytest.raises(NotComparable):
        runs.compare(COMPARE_RUN, COMPARE_RUN)
    with pytest.raises(NotComparable):
        runs.compare(COMPARE_RUN, D466_RUN)
    out = _cli(repo, "run", COMPARE_RUN, "--compare", D466_RUN, check=False)
    assert out.returncode == 1 and "same command" in out.stderr


# --- the CLI, the API and the screen show the same structure ---------------------------


@pytest.mark.parametrize("pair", PAIRS)
def test_compare_json_is_exactly_the_read_layer_structure(repo, runs, pair):
    out = _cli(repo, "run", pair[0], "--compare", pair[1], "--json").stdout
    assert out.strip() == runs.compare(*pair).model_dump_json(indent=2)
    choices = _cli(repo, "run", pair[0], "--compare", "--json").stdout
    assert choices.strip() == runs.compare_choices(pair[0]).model_dump_json(indent=2)


def test_the_api_serves_the_same_structure(repo, runs):
    server = make_server(port=0, repo=repo)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        host, port = server.server_address[:2]
        conn = http.client.HTTPConnection(host, port)
        for a, b in PAIRS:
            conn.request("GET", f"/api/runs/{a}/compare/{b}")
            response = conn.getresponse()
            assert response.status == 200
            assert json.loads(response.read()) == runs.compare(a, b).model_dump(mode="json")
        conn.request("GET", f"/api/runs/{COMPARE_RUN}/compare")
        response = conn.getresponse()
        assert json.loads(response.read()) == runs.compare_choices(COMPARE_RUN).model_dump(
            mode="json"
        )
        conn.request("GET", f"/runs/{COMPARE_RUN}/compare/{FIXTURE_CHECK}")
        response = conn.getresponse()
        assert response.status == 200 and b"compare.css" in response.read()
    finally:
        server.shutdown()
        server.server_close()


def test_the_text_leads_with_the_same_sentence(repo, runs):
    text = _cli(repo, "run", COMPARE_RUN, "--compare", FIXTURE_CHECK).stdout
    c = runs.compare(COMPARE_RUN, FIXTURE_CHECK)
    assert text.splitlines()[0] == c.headline
    assert "5. Pair verdicts (defect-to-test pair mapping): FIRST DIFFERENCE" in text
    assert f"reworded: equal-payments -> {RENAMED} (matched by claims)" in text


def test_comparing_writes_nothing(repo, runs):
    root = repo / ".acceptance" / "runs"

    def digest() -> str:
        h = hashlib.sha256()
        for path in sorted(root.rglob("*")):
            if path.is_file():
                h.update(path.as_posix().encode() + path.read_bytes())
        return h.hexdigest()

    before = digest()
    for pair in PAIRS:
        runs.compare(*pair)
    assert digest() == before


def _node() -> str:
    node = shutil.which("node")
    if node is None:
        if os.environ.get("CI"):
            pytest.fail("CI must run the Compare-screen formatting tests; no `node` on PATH")
        pytest.skip("no `node` on PATH")
    return node


def _harness(value: dict, function: str = "screen") -> dict:
    out = subprocess.run(
        [_node(), str(HARNESS), str(FORMAT_JS), function],
        input=json.dumps(value),
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "TZ": "UTC"},
    )
    return json.loads(out.stdout)


def _exists(value, path: str) -> bool:
    for part in path.split("."):
        if isinstance(value, list) and part.isdigit() and int(part) < len(value):
            value = value[int(part)]
        elif isinstance(value, dict) and part in value:
            value = value[part]
        else:
            return False
    return True


@pytest.mark.parametrize("pair", PAIRS)
def test_the_screen_reads_only_fields_of_the_json_and_says_its_headline(repo, pair):
    detail = json.loads(_cli(repo, "run", pair[0], "--compare", pair[1], "--json").stdout)
    result = _harness(detail)
    missing = [p for p in result["accessed"] if not _exists(detail, p)]
    assert not missing, missing
    assert result["screen"]["header"]["headline"]["text"] == detail["headline"]


def test_the_screen_marks_the_first_difference_and_draws_reuse_as_its_own_kind(repo):
    detail = json.loads(_cli(repo, "run", COMPARE_RUN, "--compare", FIXTURE_CHECK, "--json").stdout)
    screen = _harness(detail)["screen"]
    assert screen["header"]["headline"]["tone"] == "variance"
    changed = [m["changed"] for m in screen["differences"]["matched"] if m["changed"]]
    chain = changed[0]["chain"]
    assert [s["n"] for s in chain if s["state"] == "first-difference"] == [5]
    assert next(s for s in chain if s["n"] == 6)["mark"]["text"] == "also differs, after step 5"
    rows = {r["name"]: r for r in screen["stages"]["rows"]}
    kinds = [s["kind"] for s in rows["defect enumeration"]["segments"]]
    assert kinds == ["replayed", "reused"]
    reworded = next(m["reworded"] for m in screen["differences"]["matched"] if m["reworded"])
    assert reworded["words"] == [
        {"op": "del", "text": "Every monthly "},
        {"op": "ins", "text": "Each month's "},
        {"op": "same", "text": "payment is the same amount"},
    ]


def test_the_choices_screen_offers_the_continued_run_first(repo):
    listing = json.loads(_cli(repo, "run", COMPARE_RUN, "--compare", "--json").stdout)
    screen = _harness(listing, "choices")["screen"]
    assert screen["items"][0]["runId"] == FIXTURE_CHECK
    assert screen["items"][0]["href"] == f"/runs/{COMPARE_RUN}/compare/{FIXTURE_CHECK}"
