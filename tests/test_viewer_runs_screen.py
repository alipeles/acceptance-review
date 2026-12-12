"""The Runs screen and the API under it (#457), over real run records.

Covers the Acceptance items that need run data:

- every API route returns exactly the read layer's structure;
- every field the Runs screen reads is present in `acceptance runs --json`;
- verdict wording reaches the screen unchanged, and a bounded positive result
  is never shown as passed or proven;
- the screen's cells for a completed check, a completed decompose, a failed
  run, a fully replayed run, and a run recorded before figures existed; and
  the filter counts.

The cell formatting is the browser's own module, `runs-format.js`, run under
Node by `tests/viewer_format_harness.mjs`. The repository adds no Node
toolchain: the harness imports nothing outside Node itself.
"""

from __future__ import annotations

import http.client
import json
import os
import shutil
import subprocess
import threading
from pathlib import Path

import pytest

from acceptance import cli
from acceptance.review_state import CompletionVerdict
from acceptance.runs import Runs
from acceptance.viewer.server import make_server
from tests.viewer_runs import FIXTURE_RUNS, write_screen_states

REPO = Path(__file__).resolve().parents[1]
FORMAT_JS = REPO / "src" / "acceptance" / "viewer" / "static" / "js" / "screens" / "runs-format.js"
HARNESS = Path(__file__).resolve().parent / "viewer_format_harness.mjs"

CHECK_FIXTURE = "20261209-fixture-check"


@pytest.fixture
def repo(tmp_path):
    """A repository whose `.acceptance/runs/` holds every Runs-screen state."""
    write_screen_states(tmp_path / ".acceptance" / "runs")
    return tmp_path


@pytest.fixture
def runs(repo):
    return Runs(root=repo / ".acceptance" / "runs")


@pytest.fixture
def server(repo):
    server = make_server(port=0, repo=repo)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()


def _get(server, path: str) -> tuple[int, object]:
    host, port = server.server_address[:2]
    conn = http.client.HTTPConnection(host, port, timeout=5)
    try:
        conn.request("GET", path)
        response = conn.getresponse()
        return response.status, json.loads(response.read())
    finally:
        conn.close()


# --- the API is the read layer, dumped -----------------------------------------


def _a_call_key() -> str:
    first = (FIXTURE_RUNS / CHECK_FIXTURE / "calls.jsonl").read_text().splitlines()[0]
    return json.loads(first)["key"]


def test_every_api_route_returns_exactly_the_read_layer_structure(server, runs):
    key = _a_call_key()
    cases = {
        "/api/runs": runs.list_runs(),
        "/api/runs?command=check": runs.list_runs(command="check"),
        "/api/runs?outcome=failed": runs.list_runs(outcome="failed"),
        "/api/runs?task=current-task": runs.list_runs(task="current-task"),
        f"/api/runs/{CHECK_FIXTURE}": runs.run(CHECK_FIXTURE),
        f"/api/runs/{CHECK_FIXTURE}/stages/defect%20enumeration": runs.stage(
            CHECK_FIXTURE, "defect enumeration"
        ),
        f"/api/runs/{CHECK_FIXTURE}/calls/{key}": runs.call(CHECK_FIXTURE, key),
        f"/api/runs/{CHECK_FIXTURE}/obligations/equal-payments": runs.obligation(
            CHECK_FIXTURE, "equal-payments"
        ),
    }
    for path, model in cases.items():
        status, body = _get(server, path)
        assert status == 200, path
        assert body == model.model_dump(mode="json"), path


def test_a_run_the_read_layer_does_not_hold_is_a_404(server):
    for path in (
        "/api/runs/no-such-run",
        f"/api/runs/{CHECK_FIXTURE}/obligations/no-such-obligation",
        f"/api/runs/{CHECK_FIXTURE}/stages/no-such-step",
        "/api/runs/..%2F..%2Fetc",
    ):
        status, body = _get(server, path)
        assert status == 404, path
        assert body["error"] == "not found"


def test_a_run_in_an_unknown_format_is_reported_not_crashed(server, repo):
    directory = repo / ".acceptance" / "runs" / "future-run"
    shutil.copytree(FIXTURE_RUNS / CHECK_FIXTURE, directory)
    record = json.loads((directory / "run.json").read_text())
    record.update(run_id="future-run", format_version=99)
    (directory / "run.json").write_text(json.dumps(record))
    status, body = _get(server, "/api/runs/future-run")
    assert status == 422
    assert "format 99" in body["detail"]


def test_the_runs_route_equals_acceptance_runs_json(server, repo, monkeypatch, capsys):
    """Anything the viewer shows is reachable from the CLI, in the same shape."""
    monkeypatch.chdir(repo)
    assert cli.main(["runs", "--json"]) == 0
    from_cli = json.loads(capsys.readouterr().out)
    status, from_api = _get(server, "/api/runs")
    assert status == 200
    assert from_api == from_cli
    assert len(from_cli["runs"]) == 6


# --- the screen's cells, from the browser's own formatting module ------------------


def _node() -> str:
    node = shutil.which("node")
    if node is None:
        if os.environ.get("CI"):
            pytest.fail("CI must run the Runs-screen formatting tests; no `node` on PATH")
        pytest.skip("no `node` on PATH")
    return node


def _format(listing: dict, now: str = "2026-12-09T20:00:00+00:00") -> dict:
    out = subprocess.run(
        [_node(), str(HARNESS), str(FORMAT_JS)],
        input=json.dumps({"listing": listing, "now": now}),
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "TZ": "UTC"},
    )
    return json.loads(out.stdout)


@pytest.fixture
def cli_listing(repo, monkeypatch, capsys):
    monkeypatch.chdir(repo)
    assert cli.main(["runs", "--json"]) == 0
    return json.loads(capsys.readouterr().out)


@pytest.fixture
def screen(cli_listing):
    formatted = _format(cli_listing)
    by_id = {
        entry["run"]["run_id"]: row
        for entry, row in zip(cli_listing["runs"], formatted["rows"], strict=True)
    }
    return formatted, by_id


def _present(listing: dict, path: str) -> bool:
    """`path` names a key that some entry of the listing has (its value may be null)."""
    *parents, last = path.split(".")
    for entry in listing["runs"]:
        node = entry
        for part in parents:
            node = node.get(part) if isinstance(node, dict) else None
        if isinstance(node, dict) and last in node:
            return True
    return False


def test_every_field_the_runs_screen_reads_is_in_acceptance_runs_json(cli_listing, screen):
    formatted, _ = screen
    accessed = formatted["accessed"]
    # Sanity: the recording saw the figures, not just the top level.
    assert "run.totals.provider_calls" in accessed
    assert "run.error.stage" in accessed
    missing = [path for path in accessed if not _present(cli_listing, path)]
    assert missing == []


def test_the_result_reaches_the_screen_exactly_as_stored(cli_listing, screen):
    formatted, _ = screen
    for entry, row in zip(cli_listing["runs"], formatted["rows"], strict=True):
        assert row["result"]["text"] == entry["result"]


def _entry_with_verdict(verdict: str) -> dict:
    return {
        "run": {
            "run_id": f"run-{verdict}",
            "command": "check",
            "started_at": "2026-12-09T10:00:00+00:00",
            "status": "completed",
            "outcome": {"verdict": verdict},
            "error": None,
            "totals": None,
            "task_path": "t.md",
            "base": "a" * 40,
            "head": "b" * 40,
            "continues": None,
        },
        "result": verdict,
        "wall_seconds": 1.0,
        "format_supported": True,
    }


def test_no_verdict_is_reworded_and_none_is_shown_as_passed_or_proven():
    listing = {"runs": [_entry_with_verdict(v.value) for v in CompletionVerdict]}
    rows = _format(listing)["rows"]
    for verdict, row in zip(CompletionVerdict, rows, strict=True):
        assert row["result"]["text"] == verdict.value
        words = f"{row['result']['text']} {row['result']['detail']}".lower()
        assert "pass" not in words and "proven" not in words and "correct" not in words


def test_a_bounded_positive_result_says_it_is_bounded():
    (row,) = _format({"runs": [_entry_with_verdict("no_material_gaps")]})["rows"]
    assert row["result"] == {
        "text": "no_material_gaps",
        "tone": "ok",
        "detail": "at the achievable evidence tier",
    }


def test_a_completed_check(screen):
    _, rows = screen
    row = rows["a41c09e77d2b5f10"]
    assert row["started"] == "Today 14:02"
    assert row["command"] == "check"
    # Its saved task text has no Task section, so the fallback is the file name.
    assert row["task"] == {
        "title": "current-task.md",
        "file": None,
        "sub": "run a41c09e77d2b5f10 · continues 27526bbc",
    }
    assert row["revisions"] == "9527671 → 48220c4"
    assert row["result"] == {"text": "incomplete", "tone": "warn", "detail": ""}
    assert row["model_calls"]["text"] == "1,724 live · 3 replayed"
    assert row["model_calls"]["livePct"] == pytest.approx(100 * 1724 / 1727)
    assert (row["time"], row["spent"], row["evidence_cost"]) == ("7m 38s", "$1.8038", "$1.8619")


def test_a_completed_decompose(screen):
    _, rows = screen
    row = rows["71b7cce4f5e19e64"]
    assert row["command"] == "decompose"
    assert row["revisions"] == "no revisions"
    assert row["result"] == {"text": "18 obligations", "tone": "plain", "detail": ""}
    assert row["model_calls"]["text"] == "2 live · 1 replayed"
    assert (row["time"], row["spent"], row["evidence_cost"]) == ("34.6s", "$0.0430", "$0.0581")


def test_a_failed_run_shows_where_it_stopped(screen):
    _, rows = screen
    row = rows["0d5e81c3a7f92b46"]
    assert row["started"] == "Yesterday 17:30"
    assert row["result"] == {
        "text": "failed",
        "tone": "fail",
        "detail": "Stopped at defect enumeration: rate limit",
    }


def test_a_failed_run_outside_every_step_says_so(screen):
    _, rows = screen
    row = rows["20261101-older-layout"]
    assert row["result"]["detail"] == "Stopped before its first step: the provider went away"


def test_a_fully_replayed_run(screen):
    _, rows = screen
    row = rows["6e234f89dd0be6a8"]
    assert row["model_calls"]["livePct"] == 0
    assert row["model_calls"]["text"] == "0 live · 66 replayed"
    assert row["spent"] == "$0.0000"
    assert row["evidence_cost"] == "$0.3918"
    assert row["time"] == "2.1s"


def test_a_run_recorded_before_figures_existed_says_so_plainly(screen):
    _, rows = screen
    row = rows["20261101-older-layout"]
    assert row["model_calls"] == {"missing": True, "text": "not recorded for this run"}
    assert (row["spent"], row["evidence_cost"]) == ("—", "—")
    assert row["started"] == "1 Nov 09:00"


def test_a_run_from_another_year_shows_the_year():
    entry = _entry_with_verdict("incomplete")
    entry["run"]["started_at"] = "2025-03-04T10:00:00+00:00"
    (row,) = _format({"runs": [entry]})["rows"]
    assert row["started"] == "4 Mar 2025"


def test_the_filter_buttons_count_and_select_runs(screen):
    formatted, _ = screen
    assert formatted["counts"] == {"all": 6, "check": 5, "decompose": 1, "failed": 2}
    assert set(formatted["filtered"]["failed"]) == {"0d5e81c3a7f92b46", "20261101-older-layout"}
    assert formatted["filtered"]["decompose"] == ["71b7cce4f5e19e64"]


# --- what each run is about (#492) ------------------------------------------------


def test_a_run_with_a_stored_label_shows_it_with_the_task_file_beside_it():
    entry = _entry_with_verdict("incomplete")
    entry["label"] = {
        "text": "Coupon codes with a capped discount",
        "source": "model",
        "task_file": "t.md",
    }
    (row,) = _format({"runs": [entry]})["rows"]
    assert row["task"]["title"] == "Coupon codes with a capped discount"
    assert row["task"]["file"] == "t.md"


def test_an_old_run_shows_its_first_task_sentence_and_one_without_saved_text_its_file(screen):
    _, rows = screen
    # The committed fixture check predates labels; its saved task text has a
    # Task section, so it shows that section's first sentence.
    assert rows[CHECK_FIXTURE]["task"]["title"] == (
        "The schedule pays the loan off in equal monthly payments."
    )
    assert rows[CHECK_FIXTURE]["task"]["file"] == "task.md"
    # The older layout saved no task text, so only its file name is left.
    assert rows["20261101-older-layout"]["task"]["title"] == "task.md"
    assert rows["20261101-older-layout"]["task"]["file"] is None


def test_only_a_run_with_no_task_section_to_read_is_titled_by_its_file_name(cli_listing, screen):
    formatted, _ = screen
    for entry, row in zip(cli_listing["runs"], formatted["rows"], strict=True):
        if entry["label"]["source"] == "file name":
            assert row["task"]["title"] == entry["run"]["task_path"]
        else:
            assert row["task"]["title"] == entry["label"]["text"] != entry["run"]["task_path"]
            assert row["task"]["file"] == entry["run"]["task_path"]


def test_no_runs_at_all(tmp_path):
    listing = Runs(root=tmp_path / "none").list_runs().model_dump(mode="json")
    assert listing == {"runs": [], "unreadable": [], "disk_bytes": 0}
    formatted = _format(listing)
    assert formatted["rows"] == []
    assert formatted["counts"] == {"all": 0, "check": 0, "decompose": 0, "failed": 0}
