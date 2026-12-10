"""The Call screen (#460): what was sent to the model, what came back, and what used the answer.

Covers the Acceptance items that can be checked without a person:

- the Fields view shows only records the run saved, never re-derived from the
  prompt text; a subject with no saved record says so and points to Messages;
- the Messages view is byte-for-byte the recording's messages;
- the controls requested and the controls the provider applied are both shown
  when they differ;
- a call whose recording has been deleted says so, and still shows its usage,
  time and subjects from the run record;
- a 20,000-token request opens without freezing the page: long regions start
  collapsed;
- "What used this answer" is built from the subjects in the run record, and
  each entry links to a real stage or call.

Also: `acceptance run <id> --call <n> --json` is the read layer's structure,
and the text form shows what the screen shows. The formatting is the browser's
own module, `call-format.js`, run under Node by
`tests/viewer_call_format_harness.mjs`. "The owner signs off against the
mockup" is a person's judgement and is not tested here.

The recordings are fakes written into a temporary store by
`tests/viewer_runs.py::write_call_states`; none is committed.
"""

from __future__ import annotations

import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from urllib.parse import unquote

import pytest

from acceptance import call_text
from acceptance.runs import Runs
from acceptance.stages import QUESTIONS, STAGES
from acceptance.viewer.server import make_server
from tests.viewer_runs import (
    CHECK_RUN,
    D466_RUN,
    LONG_DIFF_CHARACTERS,
    call_recordings,
    write_call_states,
)

REPO = Path(__file__).resolve().parents[1]
STATIC = REPO / "src" / "acceptance" / "viewer" / "static"
FORMAT_JS = STATIC / "js" / "screens" / "call-format.js"
SCREEN_JS = STATIC / "js" / "screens" / "call.js"
HARNESS = Path(__file__).resolve().parent / "viewer_call_format_harness.mjs"

# Calls by their number in the run (from 1).
UNIT = (D466_RUN, "1")  # unit classification; its recording is deleted
SYNTHESIS = (D466_RUN, "2")  # a completion about the whole mandate and 9 claims
LINKING = (D466_RUN, "3")  # an embedding
LONG = (CHECK_RUN, "4")  # defect enumeration, call 1 of 8: about 20,000 tokens of diff
ENUMERATION = (CHECK_RUN, "9")  # defect enumeration, call 6 of 8
AGREE = (CHECK_RUN, "11")  # defect enumeration, call 8 of 8: controls applied as requested
CASES = [UNIT, SYNTHESIS, LINKING, LONG, ENUMERATION, AGREE]


@pytest.fixture(scope="module")
def repo(tmp_path_factory):
    root = tmp_path_factory.mktemp("repo")
    write_call_states(root / ".acceptance" / "runs", tmp_path_factory.mktemp("transcripts"))
    return root


def _cli(repo: Path, *argv: str) -> str:
    entry = "import sys; from acceptance.cli import main; sys.exit(main())"
    out = subprocess.run(
        [sys.executable, "-c", entry, *argv],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    )
    return out.stdout


@pytest.fixture(scope="module")
def details(repo) -> dict[tuple[str, str], dict]:
    """`acceptance run <id> --call <n> --json`, for every case, as the CLI prints it."""
    return {
        (run_id, n): json.loads(_cli(repo, "run", run_id, "--call", n, "--json"))
        for run_id, n in CASES
    }


def _node() -> str:
    node = shutil.which("node")
    if node is None:
        if os.environ.get("CI"):
            pytest.fail("CI must run the Call-screen formatting tests; no `node` on PATH")
        pytest.skip("no `node` on PATH")
    return node


def _harness(detail: dict) -> dict:
    out = subprocess.run(
        [_node(), str(HARNESS), str(FORMAT_JS)],
        input=json.dumps(detail),
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "TZ": "UTC"},
    )
    return json.loads(out.stdout)


@pytest.fixture(scope="module")
def screens(details) -> dict[tuple[str, str], dict]:
    return {case: _harness(detail) for case, detail in details.items()}


def _flat(text: str) -> str:
    return " ".join(text.split())


def _saved_records(repo: Path, run_id: str) -> list[dict]:
    """Every dict anywhere in the run's saved step outputs, read from disk here,
    independently of the read layer."""
    found: list[dict] = []

    def walk(value):
        if isinstance(value, dict):
            found.append(value)
            for v in value.values():
                walk(v)
        elif isinstance(value, list):
            for v in value:
                walk(v)

    for path in sorted((repo / ".acceptance" / "runs" / run_id / "outputs").glob("*.json")):
        walk(json.loads(path.read_text()))
    return found


# --- Fields -----------------------------------------------------------------------


@pytest.mark.parametrize(("run_id", "n"), CASES)
def test_every_field_is_a_record_the_run_saved(repo, details, run_id, n):
    """Each record the Fields view shows is, field for field, inside a record of
    the run's saved outputs: nothing in it came from the prompt text."""
    saved = _saved_records(repo, run_id)
    for field in details[(run_id, n)]["fields"]:
        record = field["record"]
        if record is None:
            continue
        # A hunk is shown with its file's fields beside it, so it is checked
        # through its two parts.
        parts = [record]
        if field["kind"] == "hunk":
            parts = [record["hunk"], {k: v for k, v in record.items() if k != "hunk"}]
        for part in parts:
            assert any(part.items() <= s.items() for s in saved), (field["kind"], field["id"])


def test_the_synthesis_call_shows_the_mandate_and_each_claim_from_their_steps(screens):
    fields = screens[SYNTHESIS]["screen"]["fields"]
    assert [(f["kind"], f["id"]) for f in fields] == [("whole", "mandate")] + [
        ("claim", f"claim-{i:02d}") for i in range(5, 14)
    ]
    assert fields[0]["from"]["href"] == f"/runs/{D466_RUN}/stages/input%20reading"
    assert all(
        f["from"]["href"] == f"/runs/{D466_RUN}/stages/unit%20classification" for f in fields[1:]
    )


def test_a_subject_with_no_saved_record_says_so_and_points_to_messages(screens, details):
    """The check at scale saved no obligations, so the enumeration call's
    obligation has no record: the field says so and the screen offers Messages."""
    (field,) = screens[ENUMERATION]["screen"]["fields"]
    assert field["kind"] == "obligation"
    assert field["rows"] == [] and field["blocks"] == []
    assert "saved no record" in field["missing"]
    assert "Messages" in field["missing"]
    assert details[ENUMERATION]["fields"][0]["record"] is None
    js = SCREEN_JS.read_text()
    assert "Open Messages" in js


def test_the_saved_record_is_not_re_derived_from_the_prompt(details):
    """The data message names the obligation; the read layer still reports no
    record for it rather than lifting one out of the text."""
    detail = details[ENUMERATION]
    obligation = detail["call"]["subjects"]["items"][0]["id"]
    assert obligation in detail["recording"]["request"]["messages"][2]["content"]
    assert detail["fields"][0]["record"] is None


# --- Messages -------------------------------------------------------------------


@pytest.mark.parametrize("case", [SYNTHESIS, LONG, ENUMERATION, AGREE])
def test_the_messages_are_byte_for_byte_the_recording(screens, details, case):
    recorded = call_recordings()[details[case]["call"]["key"]]["request"]["messages"]
    shown = screens[case]["screen"]["messages"]
    assert [m["text"] for m in shown] == [m["content"] for m in recorded]
    assert [m["role"] for m in shown] == [m["role"] for m in recorded]


@pytest.mark.parametrize("case", [SYNTHESIS, ENUMERATION])
def test_the_cli_prints_the_messages_exactly(repo, details, case):
    text = _cli(repo, "run", case[0], "--call", case[1])
    recorded = call_recordings()[details[case]["call"]["key"]]["request"]["messages"]
    for m in recorded:
        assert m["content"] in text
    assert "--- end of messages ---" in text


def test_instructions_shared_by_every_call_of_the_step_are_marked(screens):
    shown = screens[ENUMERATION]["screen"]["messages"]
    assert [m["shared"] for m in shown] == [True, True, False]
    assert shown[0]["sharing"] == "the same in all 8 defect enumeration calls"
    assert [m["index"] for m in screens[ENUMERATION]["screen"]["instructions"]] == [0, 1]


# --- controls -------------------------------------------------------------------


def test_requested_and_applied_controls_are_both_shown_when_they_differ(screens, details):
    recording = details[ENUMERATION]["recording"]
    assert recording["controls_requested"] == {"temperature": 0.0, "seed": 0}
    assert recording["controls_applied"] == {"temperature": None, "seed": None}
    controls = screens[ENUMERATION]["screen"]["header"]["controls"]
    assert controls["differ"] is True
    assert [(c["label"], c["value"]) for c in controls["lines"]] == [
        ("controls requested", "seed 0 · temperature 0"),
        ("controls applied", "seed none · temperature none"),
    ]
    assert "not sent" in controls["note"]


def test_controls_applied_as_requested_are_shown_once(screens):
    controls = screens[AGREE]["screen"]["header"]["controls"]
    assert controls["differ"] is False
    assert [(c["label"], c["value"]) for c in controls["lines"]] == [
        ("controls", "seed 0 · temperature 0")
    ]


@pytest.mark.parametrize(("run_id", "n"), CASES)
def test_the_figures_equal_the_json(screens, details, run_id, n):
    """Each figure the header shows, checked against `--json` by the CLI's own
    formatter, a second implementation of the same rules."""
    shown = [
        (f["label"], f["value"])
        for f in screens[(run_id, n)]["screen"]["header"]["figures"]
        if f["key"] != "recording"
    ]
    assert shown == call_text.figures(details[(run_id, n)])


def test_the_cli_shows_both_control_sets(repo):
    text = _flat(_cli(repo, "run", CHECK_RUN, "--call", "9"))
    assert "controls requested: seed 0 · temperature 0" in text
    assert "controls applied: seed none · temperature none" in text


# --- a deleted recording ---------------------------------------------------------


def test_a_call_whose_recording_is_deleted_says_so_and_keeps_its_record(screens, details):
    detail = details[UNIT]
    assert detail["recording_missing"] is True and detail["recording"] is None
    screen = screens[UNIT]["screen"]
    assert "has been deleted" in screen["header"]["missing"]
    figures = {f["key"]: f["value"] for f in screen["header"]["figures"]}
    assert figures["time"] == "10.8s"
    assert figures["tokens"] == "1,853 in · 778 out"
    assert figures["spent"] == "$0.0115"
    assert screen["header"]["question"] == (
        "Which units of the whole mandate state something the change must do?"
    )
    assert [(f["kind"], f["id"]) for f in screen["fields"]] == [("whole", "mandate")]
    assert screen["messages"] == [] and screen["messagesMissing"]
    assert screen["answer"]["missing"]


def test_a_deleted_recording_still_lists_what_used_the_answer(screens):
    rows = screens[UNIT]["screen"]["usedBy"]["rows"]
    assert [r["stage"] for r in rows] == ["synthesis"]
    assert [c["href"] for c in rows[0]["calls"]] == [f"/runs/{D466_RUN}/calls/2"]


def test_the_cli_says_the_recording_is_deleted(repo):
    text = _flat(_cli(repo, "run", D466_RUN, "--call", "1"))
    assert "has been deleted" in text
    assert "1,853 in · 778 out" in text


# --- a long request ---------------------------------------------------------------


def test_a_20000_token_request_starts_collapsed(screens, details):
    data = screens[LONG]["screen"]["messages"][2]
    assert data["characters"] > LONG_DIFF_CHARACTERS
    assert data["characters"] // 4 >= 20_000
    assert data["long"] is True
    assert len(data["preview"]) <= 600
    assert data["text"] == details[LONG]["recording"]["request"]["messages"][2]["content"]
    # The instructions every call shares start folded; the call's own data shows
    # its opening and a button for the rest.
    assert all(m["collapsed"] for m in screens[LONG]["screen"]["messages"][:2])


def test_the_page_draws_only_the_preview_of_a_long_text_until_asked():
    js = SCREEN_JS.read_text()
    store = js[js.index("function storedText") :]
    store = store[: store.index("\n}\n")]
    assert "t.preview" in store
    assert "Show all" in store
    # The full text enters the page only inside the button's handler.
    assert store.index("t.text", store.index("addEventListener")) > 0


# --- what used this answer ---------------------------------------------------------


def _stage_names(repo: Path, run_id: str) -> set[str]:
    path = repo / ".acceptance" / "runs" / run_id / "stages.jsonl"
    return {json.loads(line)["name"] for line in path.read_text().splitlines()}


def _call_count(repo: Path, run_id: str) -> int:
    path = repo / ".acceptance" / "runs" / run_id / "calls.jsonl"
    return len(path.read_text().splitlines())


@pytest.mark.parametrize(("run_id", "n"), CASES)
def test_every_used_by_link_is_a_real_stage_or_call(repo, screens, run_id, n):
    used = screens[(run_id, n)]["screen"]["usedBy"]
    stages = _stage_names(repo, run_id)
    calls = _call_count(repo, run_id)
    for row in used["rows"]:
        prefix = f"/runs/{run_id}/stages/"
        assert row["href"].startswith(prefix)
        assert unquote(row["href"][len(prefix) :]) in stages
        for link in row["calls"]:
            number = re.fullmatch(rf"/runs/{run_id}/calls/(\d+)", link["href"])
            assert number and 1 <= int(number.group(1)) <= calls


def test_used_by_is_built_from_the_subjects_in_the_run_record(repo, details):
    """Every call listed as using the enumeration call's answer names, in its
    subjects in calls.jsonl, a defect the enumeration call produced."""
    detail = details[ENUMERATION]
    produced = set(detail["produced"])
    assert produced
    lines = (repo / ".acceptance" / "runs" / CHECK_RUN / "calls.jsonl").read_text().splitlines()
    records = [json.loads(line) for line in lines]
    for used in detail["used_by"]:
        for link in used["calls"]:
            subjects = records[link["number"] - 1].get("subjects") or {}
            named = {item["id"] for item in subjects.get("items") or []}
            assert produced & named, link


def test_the_synthesis_answer_is_used_by_the_later_steps(screens):
    rows = screens[SYNTHESIS]["screen"]["usedBy"]["rows"]
    assert rows[0]["stage"] == "obligation linking"
    assert [c["href"] for c in rows[0]["calls"]] == [f"/runs/{D466_RUN}/calls/3"]


def test_the_used_by_links_are_served_by_the_viewer(repo, screens):
    server = make_server(port=0, repo=repo)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        host, port = server.server_address[:2]
        conn = http.client.HTTPConnection(host, port)
        for case in CASES:
            for row in screens[case]["screen"]["usedBy"]["rows"]:
                for link in row["calls"]:
                    conn.request("GET", "/api" + link["href"])
                    response = conn.getresponse()
                    response.read()
                    assert response.status == 200, link["href"]
        conn.request("GET", f"/runs/{D466_RUN}/calls/2")
        page = conn.getresponse()
        assert page.status == 200
        assert b'id="screen"' in page.read()
    finally:
        server.shutdown()
        server.server_close()


# --- read layer, CLI and routing ---------------------------------------------------


def test_the_json_is_exactly_the_read_layer_structure(repo, details):
    runs = Runs(root=repo / ".acceptance" / "runs")
    for (run_id, n), detail in details.items():
        assert detail == runs.call(run_id, n).model_dump(mode="json")


def test_a_call_is_found_by_its_key_as_well_as_its_number(details, repo):
    runs = Runs(root=repo / ".acceptance" / "runs")
    key = details[SYNTHESIS]["call"]["key"]
    assert runs.call(D466_RUN, key).model_dump(mode="json") == details[SYNTHESIS]


@pytest.mark.parametrize(("run_id", "n"), CASES)
def test_every_field_the_screen_reads_is_in_the_json(screens, details, run_id, n):
    def present(obj, parts):
        for part in parts:
            if isinstance(obj, list):
                obj = obj[int(part)]
            elif isinstance(obj, dict) and part in obj:
                obj = obj[part]
            else:
                return False
        return True

    # Saved records, recordings and answers are walked by their own keys, which
    # may hold a dot, so those paths are checked only as far as their parent.
    missing = [
        path
        for path in screens[(run_id, n)]["accessed"]
        if not present(details[(run_id, n)], path.split("."))
    ]
    assert all(present(details[(run_id, n)], p.split(".")[:-1]) for p in missing), missing


def test_every_call_label_has_a_question():
    labels = {label for stage in STAGES for label in stage.calls}
    assert labels == set(QUESTIONS)


def test_the_question_names_the_calls_subject(screens):
    assert screens[SYNTHESIS]["screen"]["header"]["question"] == (
        "Which obligations do the mandate's 9 claims support?"
    )
    assert screens[ENUMERATION]["screen"]["header"]["question"] == (
        "Which defects could break obligation `usage-table-same-format-as-check`?"
    )


def test_the_cli_text_is_not_json_and_shows_the_question(repo):
    text = _cli(repo, "run", D466_RUN, "--call", "2")
    assert not text.lstrip().startswith("{")
    assert "Which obligations do the mandate's 9 claims support?" in text


def test_the_app_routes_the_call_url():
    app = (STATIC / "js" / "app.js").read_text()
    assert "route('/runs/:id/calls/:ref', renderCall" in app
