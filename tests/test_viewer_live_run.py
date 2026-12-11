"""Watching a run in the viewer while it is still going (#463).

Covers the issue's Acceptance items:

- a run appears in the Runs list before it finishes: a `check` run through the
  real pipeline is held part-way and the API is read over HTTP mid-run;
- the current step's completed-call count on the screen equals the lines
  appended to `calls.jsonl` for it at that moment;
- when the run ends, the page shows the final state without a reload: the
  screen's own polling loop (`poll.js`) is driven over views read mid-run and
  after the end;
- a run directory with a start and no end, whose process is gone, is listed as
  interrupted, with the last step it reached: a child process starts a run and
  is killed in the middle of a step;
- running the viewer changes nothing about a run: its report and review are
  byte-identical with the server up or down;
- nothing about a run's timing or spend appears on stdout.

Also: `check` and `decompose` print the viewer address of their run on stderr
when a viewer is running, the viewer leaves and removes the file that says so,
and a half-written last line of a `.jsonl` file is left out, not an error.
"""

from __future__ import annotations

import http.client
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from acceptance.cli import main, run_check
from acceptance.config import RunConfig
from acceptance.review_store import ReviewStore
from acceptance.run_record import CALLS_FILE, RUN_FILE, STAGES_FILE, RunStore
from acceptance.runs import Runs, process_alive, read_calls, run_status
from acceptance.runs_text import render_run, render_run_list
from acceptance.stages import STAGE_BY_NAME, stages_for
from acceptance.ui_address import ADDRESS_FILE, run_address, running_viewer, write_address
from acceptance.viewer.server import make_server
from tests.support import client_finding_nothing
from tests.viewer_live import SlowRun

REPO = Path(__file__).resolve().parents[1]
STATIC = REPO / "src" / "acceptance" / "viewer" / "static"
RUN_FORMAT_JS = STATIC / "js" / "screens" / "run-format.js"
RUNS_FORMAT_JS = STATIC / "js" / "screens" / "runs-format.js"
POLL_JS = STATIC / "js" / "poll.js"
RUN_HARNESS = Path(__file__).resolve().parent / "viewer_run_format_harness.mjs"
RUNS_HARNESS = Path(__file__).resolve().parent / "viewer_format_harness.mjs"
POLL_HARNESS = Path(__file__).resolve().parent / "viewer_poll_harness.mjs"


# --- helpers ------------------------------------------------------------------


def _node() -> str:
    node = shutil.which("node")
    if node is None:
        if os.environ.get("CI"):
            pytest.fail("CI must run the viewer formatting tests; no `node` on PATH")
        pytest.skip("no `node` on PATH")
    return node


def _node_json(harness: Path, args: list[Path], payload: dict) -> dict:
    out = subprocess.run(
        [_node(), str(harness), *map(str, args)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "TZ": "UTC"},
    )
    return json.loads(out.stdout)


@pytest.fixture
def server_for():
    servers = []

    def start(runs_root: Path, repo: Path):
        server = make_server(port=0, repo=repo, runs_root=runs_root)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        servers.append(server)
        return server

    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


def _get(server, path: str):
    host, port = server.server_address[:2]
    conn = http.client.HTTPConnection(host, port, timeout=10)
    try:
        conn.request("GET", path)
        response = conn.getresponse()
        assert response.status == 200, response.read()
        return json.loads(response.read())
    finally:
        conn.close()


def _lines(path: Path) -> list[dict]:
    """A `.jsonl` file's complete lines, read here, not by the read layer."""
    text = path.read_text(encoding="utf-8")
    return [json.loads(line) for line in text.split("\n")[:-1] if line]


def _calls_on_disk_for(directory: Path, step: str) -> int:
    """Lines in `calls.jsonl` whose call label belongs to `step`, read here."""
    labels = set(STAGE_BY_NAME[step].calls)
    return sum(1 for line in _lines(directory / CALLS_FILE) if line["stage"] in labels)


def _dead_pid() -> int:
    """The id of a process that has exited and been reaped."""
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait()
    return child.pid


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# --- a run appears in the list before it finishes (real pipeline, held) -------


class _Held:
    """Holds every model call from the `n`th on until released, so a real
    `check` run stops part-way with its files as the writer left them."""

    def __init__(self, client, n: int) -> None:
        self.reached = threading.Event()
        self.release = threading.Event()
        inner = client._completion_fn
        seen = {"calls": 0}
        lock = threading.Lock()

        def completion_fn(**kwargs):
            with lock:
                seen["calls"] += 1
                mine = seen["calls"]
            if mine >= n:
                self.reached.set()
                assert self.release.wait(60), "the test never released the run"
            return inner(**kwargs)

        client._completion_fn = completion_fn


def test_a_check_run_is_listed_as_running_before_it_finishes(
    git_repo, fixture_task_path, tmp_path, server_for
):
    runs_root = tmp_path / "runs"
    client = client_finding_nothing()
    held = _Held(client, 3)
    outcome = {}

    def run():
        outcome["review"] = run_check(
            fixture_task_path,
            git_repo["base"],
            git_repo["head"],
            RunConfig(),
            ReviewStore(tmp_path / "reviews"),
            client=client,
            run_id="held-check",
            runs=RunStore(runs_root),
        )

    thread = threading.Thread(target=run)
    thread.start()
    try:
        assert held.reached.wait(60), "the run never reached its third model call"
        # Every call before the held one has completed and been appended.
        deadline = time.monotonic() + 10
        while len(client.observed_calls) < 2 and time.monotonic() < deadline:
            time.sleep(0.01)
        server = server_for(runs_root, Path(git_repo["path"]))
        directory = runs_root / "held-check"
        run_json = json.loads((directory / RUN_FILE).read_text())

        listing = _get(server, "/api/runs")
        [entry] = listing["runs"]
        assert entry["run"]["run_id"] == "held-check"
        assert entry["run"]["ended_at"] is None
        assert entry["status"] == "running"
        assert entry["result"] == "running"
        assert entry["process_alive"] is True
        assert entry["stage"] == run_json["current_stage"]["name"]
        assert entry["totals_so_far"]["calls"] == len(_lines(directory / CALLS_FILE)) == 2

        view = _get(server, "/api/runs/held-check")
        progress = view["progress"]
        current = progress["current"]
        finished = [line["name"] for line in _lines(directory / STAGES_FILE)]
        assert current["name"] == run_json["current_stage"]["name"]
        assert current["name"] not in finished
        assert current["calls"] == _calls_on_disk_for(directory, current["name"])
        assert [s["name"] for s in progress["upcoming"]] == [
            s.name
            for s in stages_for("check")
            if s.name not in finished and s.name != current["name"]
        ]
        assert view["summary"]["totals"]["calls"] == 2
    finally:
        held.release.set()
        thread.join(60)

    assert "review" in outcome
    listing = _get(server, "/api/runs")
    [entry] = listing["runs"]
    assert entry["status"] == "completed"
    assert entry["totals_so_far"] is None
    done = _get(server, "/api/runs/held-check")["progress"]
    assert done == {
        "status": "completed",
        "process_alive": None,
        "current": None,
        "upcoming": [],
        # The label step runs last (#492).
        "last_stage": "run labelling",
    }


# --- the current step's call count equals the lines on disk -------------------


def test_the_current_steps_call_count_on_the_screen_equals_the_lines_on_disk(tmp_path):
    runs_root = tmp_path / "runs"
    slow = SlowRun(runs_root, "slow-1")
    directory = runs_root / "slow-1"
    for name in slow.steps[:4]:
        slow.begin(name)
        if STAGE_BY_NAME[name].calls:
            slow.call(2)
        slow.end()
    step = slow.steps[4]
    assert STAGE_BY_NAME[step].calls, "the fifth step of a check must make model calls"
    slow.begin(step)
    try:
        for completed in (0, 3, 7):
            slow.call(completed - _calls_on_disk_for(directory, step))
            view = Runs(runs_root).run("slow-1").model_dump(mode="json")
            on_disk = _calls_on_disk_for(directory, step)
            assert on_disk == completed
            assert view["progress"]["current"]["calls"] == on_disk

            drawn = _node_json(RUN_HARNESS, [RUN_FORMAT_JS], {"view": view})["screen"]
            rows = drawn["timeline"]["rows"]
            [current] = [r for r in rows if r.get("current")]
            assert current["name"] == step
            assert current["callsSoFar"] == on_disk
            assert current["io"].startswith(f"{on_disk} call")
            assert current["io"].endswith("completed so far")
            # Steps still to come follow it, in order, greyed and not links.
            upcoming = [r for r in rows if r.get("upcoming")]
            assert [r["name"] for r in upcoming] == slow.steps[5:]
            assert all(r["href"] is None and r["io"] == "not started" for r in upcoming)
            # Finished steps come first, with their figures, as on a finished run.
            assert [r["name"] for r in rows[:4]] == slow.steps[:4]
            assert drawn["header"]["running"] is True
            assert drawn["header"]["result"]["text"] == "running"
            assert drawn["header"]["result"]["detail"].startswith(f"In {step} · ")
            assert drawn["header"]["totals"][3]["value"] == str(len(_lines(directory / CALLS_FILE)))
    finally:
        slow.end()


def test_a_half_written_last_line_is_left_out_until_it_is_finished(tmp_path):
    runs_root = tmp_path / "runs"
    slow = SlowRun(runs_root, "partial")
    slow.begin(slow.steps[0])
    slow.end()
    name = next(n for n in slow.steps if STAGE_BY_NAME[n].calls)
    slow.begin(name)
    slow.call(2)
    calls_file = runs_root / "partial" / CALLS_FILE
    whole = calls_file.read_text()
    with calls_file.open("a") as handle:
        handle.write('{"key": "half", "stage": "un')
    stages_file = runs_root / "partial" / STAGES_FILE
    with stages_file.open("a") as handle:
        handle.write('{"name": "half')

    runs = Runs(runs_root)
    assert len(read_calls(runs_root / "partial")) == 2
    view = runs.run("partial")
    assert view.progress.current.calls == 2
    assert [s.line.name for s in view.stages] == [slow.steps[0]]
    assert runs.list_runs().runs[0].totals_so_far.calls == 2

    # A broken line that is not the last is still an error.
    calls_file.write_text('{"broken\n' + whole)
    with pytest.raises(json.JSONDecodeError):
        read_calls(runs_root / "partial")
    calls_file.write_text(whole)
    slow.end()


# --- the page shows the final state without a reload --------------------------


def test_the_page_draws_the_final_state_when_the_run_ends_and_stops_reading(tmp_path):
    runs_root = tmp_path / "runs"
    slow = SlowRun(runs_root, "ends")
    runs = Runs(runs_root)
    views = []
    for name in slow.steps:
        slow.begin(name)
        if STAGE_BY_NAME[name].calls:
            slow.call(1)
        if name in (slow.steps[0], slow.steps[6]):
            views.append(runs.run("ends").model_dump(mode="json"))
        slow.end()
    slow.finish()
    views.append(runs.run("ends").model_dump(mode="json"))
    assert [v["progress"]["status"] for v in views] == ["running", "running", "completed"]

    out = _node_json(POLL_HARNESS, [POLL_JS, RUN_FORMAT_JS], {"views": views})
    assert out["result"] == "ended"
    assert out["reads"] == 2, "it reads until the run has ended, and no further"
    last = out["draws"][-1]
    assert last["watched"] is False
    assert last["header"]["running"] is False
    assert last["header"]["result"]["text"] == "incomplete"
    assert not any(r.get("current") or r.get("upcoming") for r in last["timeline"]["rows"])
    assert [r["name"] for r in last["timeline"]["rows"]] == slow.steps

    # Leaving the screen stops the reading, with nothing more drawn.
    left = _node_json(POLL_HARNESS, [POLL_JS, RUN_FORMAT_JS], {"views": views, "leave_after": 1})
    assert (left["result"], left["reads"], left["draws"]) == ("left", 1, [])


def test_both_screens_read_again_through_the_polling_loop():
    """Wiring: the Runs and Run screens hand their reads to `keepCurrent`, and
    neither opens a held connection."""
    for screen in ("run.js", "runs.js"):
        source = (STATIC / "js" / "screens" / screen).read_text()
        assert "keepCurrent({" in source
        assert "watched:" in source
    shipped = "".join(p.read_text() for p in (STATIC / "js").rglob("*.js"))
    for held in ("EventSource", "WebSocket", "keepalive"):
        assert held not in shipped


def test_the_runs_list_shows_a_running_run_with_its_figures_so_far(tmp_path):
    runs_root = tmp_path / "runs"
    slow = SlowRun(runs_root, "listed")
    name = next(n for n in slow.steps if STAGE_BY_NAME[n].calls)
    slow.begin(name)
    slow.call(5)
    listing = Runs(runs_root).list_runs().model_dump(mode="json")
    out = _node_json(RUNS_HARNESS, [RUNS_FORMAT_JS], {"listing": listing, "now": _now_iso()})
    [row] = out["rows"]
    assert row["result"]["text"] == "running"
    assert row["result"]["detail"] == f"In {name}"
    assert row["model_calls"]["text"] == "5 live · 0 replayed"
    assert row["spent"] == "$0.0105"
    assert row["time"] != "—"
    slow.end()


# --- a run whose process is gone is interrupted, with the last step reached ---


_CHILD = """
import os, signal, sys
from pathlib import Path
from tests.viewer_live import SlowRun

run = SlowRun(Path(sys.argv[1]), "killed")
run.begin("input reading")
run.end()
run.begin("diff resolution")
os.kill(os.getpid(), signal.SIGKILL)
"""


def test_a_run_whose_process_died_is_listed_as_interrupted_with_the_last_step(tmp_path):
    runs_root = tmp_path / "runs"
    child = subprocess.run(
        [sys.executable, "-c", _CHILD, str(runs_root)],
        check=False,
        cwd=REPO,
        env={**os.environ, "PYTHONPATH": str(REPO)},
        capture_output=True,
        text=True,
    )
    assert child.returncode == -signal.SIGKILL, child.stderr
    record = json.loads((runs_root / "killed" / RUN_FILE).read_text())
    assert record["status"] == "running" and record["ended_at"] is None
    assert record["pid"] != os.getpid()
    assert process_alive(record["pid"], record["host"]) is False

    runs = Runs(runs_root)
    [entry] = runs.list_runs().runs
    assert (entry.status, entry.result, entry.stage) == (
        "interrupted",
        "interrupted",
        "diff resolution",
    )
    assert entry.process_alive is False
    # Its figures as far as it got stand in for the totals it never wrote.
    assert entry.totals_so_far is not None and entry.run.totals is None
    assert runs.list_runs(outcome="interrupted").runs
    assert not runs.list_runs(outcome="running").runs

    view = runs.run("killed")
    assert view.summary.result == "interrupted"
    assert view.progress.status == "interrupted"
    assert view.progress.last_stage == "diff resolution"
    assert view.progress.upcoming == []
    assert "interrupted in diff resolution" in render_run_list(runs.list_runs())
    assert "interrupted in diff resolution: its process" in render_run(view)

    drawn = _node_json(RUN_HARNESS, [RUN_FORMAT_JS], {"view": view.model_dump(mode="json")})[
        "screen"
    ]
    assert drawn["header"]["error"]["where"] == "Interrupted in diff resolution"
    assert drawn["watched"] is False
    rows = drawn["timeline"]["rows"]
    assert [r["name"] for r in rows] == ["input reading", "diff resolution"]
    assert rows[-1]["failed"] is True and rows[-1]["status"] == "interrupted"
    # The record itself is unchanged: reading it is not writing it.
    assert json.loads((runs_root / "killed" / RUN_FILE).read_text()) == record


def test_liveness_cannot_be_told_without_a_process_id_or_on_another_machine(tmp_path):
    slow = SlowRun(tmp_path / "runs", "unknown")
    record = slow.recorder.record
    assert record.pid == os.getpid() and record.host == socket.gethostname()
    assert run_status(record) == ("running", True)
    assert run_status(record.model_copy(update={"pid": None, "host": None})) == ("running", None)
    assert run_status(record.model_copy(update={"host": "elsewhere"})) == ("running", None)
    assert run_status(record.model_copy(update={"pid": _dead_pid()})) == ("interrupted", False)
    # A run that ended keeps its stored status, whatever its process does now.
    ended = record.model_copy(update={"status": "completed", "pid": _dead_pid()})
    assert run_status(ended) == ("completed", None)


def test_a_record_written_without_a_process_id_reads_as_it_was_stored(tmp_path):
    runs_root = tmp_path / "runs"
    # Kept referenced: a collected run closes its record as failed.
    slow = SlowRun(runs_root, "older")
    path = runs_root / "older" / RUN_FILE
    record = json.loads(path.read_text())
    for field in ("pid", "host", "current_stage"):
        record.pop(field)
    path.write_text(json.dumps(record))
    [entry] = Runs(runs_root).list_runs().runs
    assert (entry.status, entry.process_alive, entry.stage) == ("running", None, None)
    listing = {"runs": [entry.model_dump(mode="json")], "unreadable": []}
    out = _node_json(RUNS_HARNESS, [RUNS_FORMAT_JS], {"listing": listing, "now": _now_iso()})
    assert out["rows"][0]["result"]["detail"] == "Still going, or ended without a record"
    assert out["rows"][0]["time"] == "—", "no time that grows for ever"
    assert slow.run_id == "older"


# --- the run never depends on the viewer --------------------------------------


def _check_args(task: str, base: str, head: str) -> list[str]:
    return ["check", "--task", task, "--base", base, "--head", head]


def _stored_review(repo: Path) -> bytes:
    [review_file] = (repo / ".acceptance" / "cache" / "reviews").rglob("*.json")
    return review_file.read_bytes()


def test_the_report_and_review_are_byte_identical_with_the_viewer_up_or_down(
    git_repo, fixture_task_path, capsys, monkeypatch
):
    monkeypatch.setattr(
        RunConfig,
        "build_client",
        lambda self, completion_fn=None: client_finding_nothing(model=self.model, seed=self.seed),
    )
    repo = Path(git_repo["path"])
    args = _check_args(fixture_task_path, git_repo["base"], git_repo["head"])

    # The viewer down.
    assert main(args) == 0
    down_out, down_err = capsys.readouterr()
    down_review = _stored_review(repo)

    # The viewer up, announced, and read over HTTP the whole time the run goes.
    # Each run starts from an empty `.acceptance`, so the second does not build
    # on the first's stored review.
    shutil.rmtree(repo / ".acceptance")
    server = make_server(port=0, repo=repo)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    host, port = server.server_address[:2]
    write_address(f"http://{host}:{port}/", repo)
    stop = threading.Event()
    reads = {"n": 0}

    def read_while_it_runs():
        while not stop.is_set():
            try:
                for entry in _get(server, "/api/runs")["runs"]:
                    _get(server, f"/api/runs/{entry['run']['run_id']}")
                reads["n"] += 1
            except (AssertionError, OSError):
                pass

    reader = threading.Thread(target=read_while_it_runs, daemon=True)
    reader.start()
    try:
        assert main(args) == 0
        up_out, up_err = capsys.readouterr()
        up_review = _stored_review(repo)
    finally:
        stop.set()
        reader.join(10)
        server.shutdown()
        server.server_close()

    assert reads["n"] > 0
    assert up_out == down_out
    assert up_review == down_review
    run_id = next(
        line.split()[1].rstrip(":") for line in up_err.splitlines() if line.startswith("run ")
    )
    assert f"run {run_id}: watch it at http://{host}:{port}/runs/{run_id}" in up_err
    assert "watch it at" not in down_err


def test_nothing_about_a_runs_timing_or_spend_appears_on_stdout(
    git_repo, fixture_task_path, capsys, monkeypatch
):
    monkeypatch.setattr(
        RunConfig,
        "build_client",
        lambda self, completion_fn=None: client_finding_nothing(model=self.model, seed=self.seed),
    )
    repo = Path(git_repo["path"])
    write_address("http://127.0.0.1:8765/", repo)
    for command in (
        ["check", "--task", fixture_task_path, "--base", git_repo["base"]],
        ["decompose", "--task", fixture_task_path, "--mode", "replay"],
    ):
        assert main(command) == 0
        out, err = capsys.readouterr()
        run_id = next(
            line.split()[1].rstrip(":") for line in err.splitlines() if line.startswith("run ")
        )
        record = json.loads((repo / ".acceptance" / "runs" / run_id / RUN_FILE).read_text())
        assert f"watch it at http://127.0.0.1:8765/runs/{run_id}" in err
        for about_the_run in (
            run_id,
            "http://",
            "$",
            record["started_at"][:19],
            record["ended_at"][:19],
            str(record["pid"]),
        ):
            assert about_the_run not in out


# --- the address `check` and `decompose` print --------------------------------


def test_the_address_is_printed_only_while_a_viewer_is_running(tmp_path):
    assert running_viewer(tmp_path) is None
    write_address("http://127.0.0.1:9999/", tmp_path)
    assert run_address("abc", tmp_path) == "http://127.0.0.1:9999/runs/abc"

    path = tmp_path / ADDRESS_FILE
    stale = json.loads(path.read_text()) | {"pid": _dead_pid()}
    path.write_text(json.dumps(stale))
    assert run_address("abc", tmp_path) is None

    path.write_text("{not json")
    assert run_address("abc", tmp_path) is None


def test_acceptance_ui_writes_its_address_and_removes_it_when_it_stops(tmp_path):
    ui = subprocess.Popen(
        [
            sys.executable,
            "-c",
            "import sys; from acceptance.cli import main; sys.exit(main())",
            "ui",
            "--port",
            "0",
        ],
        cwd=tmp_path,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        printed = ui.stdout.readline()
        deadline = time.monotonic() + 10
        while not (tmp_path / ADDRESS_FILE).is_file() and time.monotonic() < deadline:
            time.sleep(0.02)
        written = json.loads((tmp_path / ADDRESS_FILE).read_text())
        assert written["pid"] == ui.pid
        assert written["url"] in printed
        assert running_viewer(tmp_path) == written["url"].rstrip("/")
    finally:
        ui.send_signal(signal.SIGINT)
        ui.wait(10)
    assert not (tmp_path / ADDRESS_FILE).exists()


# --- the writer -----------------------------------------------------------------


def test_each_step_is_named_in_run_json_as_it_starts(tmp_path):
    runs_root = tmp_path / "runs"
    slow = SlowRun(runs_root, "named")
    path = runs_root / "named" / RUN_FILE
    assert json.loads(path.read_text())["current_stage"] is None
    for name in slow.steps[:3]:
        slow.begin(name)
        current = json.loads(path.read_text())["current_stage"]
        assert current["name"] == name
        slow.end()
        [line] = [
            line for line in _lines(runs_root / "named" / STAGES_FILE) if line["name"] == name
        ]
        assert line["started_at"] == current["started_at"]
    slow.finish()
    record = json.loads(path.read_text())
    assert record["status"] == "completed"
    assert record["current_stage"]["name"] == slow.steps[2]
