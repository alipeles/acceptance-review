"""The Run screen (#458): one run's steps as a timeline, with their figures.

Covers the Acceptance items that can be checked without a person:

- every step in the run record appears, in order, including steps that made
  no model call and steps that did nothing;
- the header totals and each row's figures equal `acceptance run <id> --json`,
  and every field the screen reads is in it;
- bars are placed from each step's recorded start and end, and the four kinds
  of work differ by pattern, not only colour;
- wall time and summed call time are separate figures wherever they differ,
  and the page says what each means;
- a failed run shows the step it stopped in and the error, and no step after;
- a run recorded before steps were timed shows its usage table and says why;
- at phone width the table scrolls inside its frame and the header stacks.

The formatting is the browser's own module, `run-format.js`, run under Node by
`tests/viewer_run_format_harness.mjs`, as `test_viewer_runs_screen.py` does
for the Runs screen. "The owner signs off the screen against the mockup" is a
person's judgement and is not tested here.
"""

from __future__ import annotations

import http.client
import json
import math
import os
import re
import shutil
import subprocess
import sys
import threading
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pytest

from acceptance import cli
from acceptance.runs import Runs
from acceptance.stages import PHASES, STAGES
from acceptance.viewer.server import make_server
from tests.viewer_runs import FIXTURE_RUNS, write_screen_states

REPO = Path(__file__).resolve().parents[1]
STATIC = REPO / "src" / "acceptance" / "viewer" / "static"
FORMAT_JS = STATIC / "js" / "screens" / "run-format.js"
HARNESS = Path(__file__).resolve().parent / "viewer_run_format_harness.mjs"

CHECK = "a41c09e77d2b5f10"  # a completed check at the mockup's scale
FIXTURE_CHECK = "20261209-fixture-check"  # a completed check from a real run
DECOMPOSE = "71b7cce4f5e19e64"
FAILED = "0d5e81c3a7f92b46"
REPLAYED = "6e234f89dd0be6a8"
UNTIMED = "20261101-older-layout"  # calls but no stages.jsonl
TIMED = (CHECK, FIXTURE_CHECK, DECOMPOSE, FAILED, REPLAYED)
ALL = (*TIMED, UNTIMED)


@pytest.fixture(scope="module")
def repo(tmp_path_factory):
    root = tmp_path_factory.mktemp("repo")
    write_screen_states(root / ".acceptance" / "runs")
    return root


def _cli_json(repo: Path, run_id: str) -> dict:
    """`acceptance run <id> --json`, run as the CLI in the repository."""
    entry = "import sys; from acceptance.cli import main; sys.exit(main())"
    out = subprocess.run(
        [sys.executable, "-c", entry, "run", run_id, "--json"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(out.stdout)


@pytest.fixture(scope="module")
def views(repo) -> dict[str, dict]:
    return {run_id: _cli_json(repo, run_id) for run_id in ALL}


def _node() -> str:
    node = shutil.which("node")
    if node is None:
        if os.environ.get("CI"):
            pytest.fail("CI must run the Run-screen formatting tests; no `node` on PATH")
        pytest.skip("no `node` on PATH")
    return node


def _run_harness(payload: dict) -> dict:
    out = subprocess.run(
        [_node(), str(HARNESS), str(FORMAT_JS)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "TZ": "UTC"},
    )
    return json.loads(out.stdout)


@pytest.fixture(scope="module")
def screens(views) -> dict[str, dict]:
    return {run_id: _run_harness({"view": view}) for run_id, view in views.items()}


def _rows(screens, run_id: str) -> list[dict]:
    return screens[run_id]["screen"]["timeline"]["rows"]


def _row(screens, run_id: str, name: str) -> dict:
    return next(r for r in _rows(screens, run_id) if r["name"] == name)


def _stage_names_on_disk(repo: Path, run_id: str) -> list[str]:
    """The step names in `stages.jsonl`, read here independently of the read layer."""
    path = repo / ".acceptance" / "runs" / run_id / "stages.jsonl"
    return [json.loads(line)["name"] for line in path.read_text().splitlines() if line]


# Python spellings of the screen's formats, so each figure is checked against
# the JSON by a second implementation rather than by the module under test.


def _fixed(value: float, places: int) -> str:
    """JavaScript's `toFixed`: the float's exact decimal value, rounded half up.
    Python's own `f"{x:.1f}"` rounds 25.25 to 25.2 where the browser shows 25.3."""
    exact = Decimal(value).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    return f"{exact:.{places}f}"


def _money(value: float) -> str:
    return f"${_fixed(value, 4)}"


def _duration(value: float | None) -> str:
    if value is None:
        return "—"
    if 0 < value < 0.05:
        return "<0.1s"
    if value < 60:
        return f"{_fixed(value, 1)}s"
    whole = math.floor(value + 0.5)  # JavaScript's Math.round, not banker's rounding
    hours, minutes, seconds = whole // 3600, (whole % 3600) // 60, whole % 60
    return f"{hours}h {minutes:02d}m" if hours else f"{minutes}m {seconds:02d}s"


def _calls(usage: dict) -> str:
    parts = []
    if usage["provider_calls"]:
        parts.append(f"{usage['provider_calls']:,} live")
    if usage["replayed_calls"]:
        parts.append(f"{usage['replayed_calls']:,} replayed")
    return " · ".join(parts)


def _instant(iso: str) -> float:
    return datetime.fromisoformat(iso).timestamp()


# --- the API and the CLI agree ---------------------------------------------------


def test_the_run_route_equals_acceptance_run_json_for_every_state(repo, views):
    server = make_server(port=0, repo=repo)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address[:2]
        for run_id in ALL:
            conn = http.client.HTTPConnection(host, port, timeout=5)
            conn.request("GET", f"/api/runs/{run_id}")
            response = conn.getresponse()
            assert response.status == 200, run_id
            assert json.loads(response.read()) == views[run_id], run_id
            conn.close()
    finally:
        server.shutdown()
        server.server_close()


def _present(doc, path: str) -> bool:
    node = doc
    for part in path.split("."):
        if isinstance(node, list) and part.isdigit() and int(part) < len(node):
            node = node[int(part)]
        elif isinstance(node, dict) and part in node:
            node = node[part]
        else:
            return False
    return True


def test_every_field_the_run_screen_reads_is_in_acceptance_run_json(views, screens):
    # A path counts when some run's JSON holds it: `outcome` is free-form, so a
    # decompose run's has no `verdict` key, which the screen asks for and skips.
    for run_id in ALL:
        accessed = screens[run_id]["accessed"]
        missing = [p for p in accessed if not any(_present(v, p) for v in views.values())]
        assert missing == [], run_id
    # Sanity: the recording saw the figures, not just the top level.
    check = screens[CHECK]["accessed"]
    assert "summary.totals.run_spend_usd" in check
    assert "stages.11.usage.prompt_tokens" in check
    assert "stages.11.line.started_at" in check
    assert "summary.by_label.0.prompt_tokens" in screens[UNTIMED]["accessed"]


# --- every step, in order ----------------------------------------------------------


def test_every_step_in_the_record_appears_in_order(repo, screens):
    for run_id in TIMED:
        assert [r["name"] for r in _rows(screens, run_id)] == _stage_names_on_disk(repo, run_id)
        assert [r["n"] for r in _rows(screens, run_id)] == list(
            range(1, len(_rows(screens, run_id)) + 1)
        )


def test_steps_with_no_model_call_and_steps_that_did_nothing_are_listed(views, screens):
    rows = {r["name"]: r for r in _rows(screens, CHECK)}
    # A local step with no call.
    assert rows["test discovery"]["calls"] == ""
    assert rows["test discovery"]["work"] == "local"
    # A step that did nothing shows its stored reason, exactly.
    assert rows["open-question judgment"]["skipped"] is True
    assert rows["open-question judgment"]["io"] == "no open questions were raised"
    assert rows["disposition judgment"]["io"] == "no unrequested changes to judge"
    assert rows["declaration comparison"]["io"] == "no builder declaration was supplied"
    assert rows["declaration comparison"]["kind"] == "model · no call made"


def test_rows_are_grouped_under_the_pipeline_phases_in_order(screens):
    grouped = screens[CHECK]["grouped"]
    headings = [item["group"] for item in grouped if "group" in item]
    assert headings == list(PHASES)


def test_every_step_names_a_phase_and_each_phase_is_contiguous():
    phases = [stage.phase for stage in STAGES]
    assert all(phase in PHASES for phase in phases)
    runs_of = [p for i, p in enumerate(phases) if i == 0 or phases[i - 1] != p]
    assert runs_of == list(PHASES)


def test_the_read_layer_gives_each_step_its_phase(views):
    by_name = {stage.name: stage.phase for stage in STAGES}
    for stage in views[CHECK]["stages"]:
        assert stage["phase"] == by_name[stage["line"]["name"]]


# --- the figures equal the JSON -------------------------------------------------------


def test_the_header_totals_equal_the_json(views, screens):
    for run_id in ALL:
        summary = views[run_id]["summary"]
        t = summary["totals"]
        totals = {x["key"]: x for x in screens[run_id]["screen"]["header"]["totals"]}
        assert totals["wall"]["value"] == _duration(summary["wall_seconds"]), run_id
        assert totals["spent"]["value"] == _money(t["run_spend_usd"])
        assert totals["spent"]["sub"] == (
            f"Anthropic {_money(t['anthropic_run_spend_usd'])} · "
            f"other {_money(t['other_run_spend_usd'])}"
        )
        assert totals["evidence"]["value"] == _money(t["evidence_cost_usd"])
        assert totals["calls"]["value"] == f"{t['calls']:,}"
        assert totals["calls"]["sub"] == (
            f"{t['provider_calls']:,} live · {t['replayed_calls']:,} replayed"
        )


def test_the_header_at_the_mockups_scale(screens):
    header = screens[CHECK]["screen"]["header"]
    totals = {x["key"]: (x["value"], x["sub"]) for x in header["totals"]}
    assert totals == {
        "wall": ("7m 38s", "20m 19s inside model calls, run side by side"),
        "spent": ("$1.8038", "Anthropic $1.5171 · other $0.2867"),
        "evidence": ("$1.8619", "includes $0.0581 recorded earlier"),
        "calls": ("1,727", "1,724 live · 3 replayed"),
        "tokens": ("7.37M in", "92.2k out"),
    }
    assert header["crumb"] == "check a41c09e7"
    assert header["title"] == "current-task.md"
    assert [m["text"] for m in header["meta"]] == [
        "check",
        "9527671 → 48220c4",
        "run a41c09e77d2b5f10",
        "Wed 9 Dec 2026, 14:02:11",
        "continues ",
        "mode record",
    ]
    assert header["meta"][4]["link"] == {"text": "27526bbc", "href": "/runs/27526bbc2830607e"}


def test_the_header_names_what_the_run_is_about_with_the_task_file_beside_it(views, screens):
    # A run written before #492 has no stored label: the header shows the first
    # sentence of its saved Task section, and the file name in smaller type.
    header = screens[FIXTURE_CHECK]["screen"]["header"]
    assert header["title"] == "The schedule pays the loan off in equal monthly payments."
    assert header["taskFile"] == "task.md"
    # A stored label wins over the fallback.
    view = json.loads(json.dumps(views[FIXTURE_CHECK]))
    view["summary"]["label"] = {
        "text": "Equal loan payments",
        "source": "model",
        "task_file": "task.md",
    }
    header = _run_harness({"view": view})["screen"]["header"]
    assert (header["title"], header["taskFile"]) == ("Equal loan payments", "task.md")
    # A run with nothing but its file name shows that once.
    assert screens[CHECK]["screen"]["header"]["taskFile"] is None


def test_the_result_and_its_reason_are_shown_exactly_as_stored(views, screens):
    for run_id in ALL:
        result = screens[run_id]["screen"]["header"]["result"]
        summary = views[run_id]["summary"]
        assert result["text"] == summary["result"]
        assert result["rationale"] == (summary["rationale"] or "")
    assert screens[REPLAYED]["screen"]["header"]["result"]["detail"] == (
        "at the achievable evidence tier"
    )
    assert screens[FIXTURE_CHECK]["screen"]["header"]["result"]["rationale"] == (
        "2 obligation(s) with non-discriminating test evidence (equal-payments, one-per-month)."
    )


def test_the_read_layer_reads_the_verdicts_reason_and_none_for_a_decompose(views):
    assert views[FIXTURE_CHECK]["summary"]["rationale"].startswith("2 obligation(s)")
    assert views[DECOMPOSE]["summary"]["rationale"] is None


def test_each_rows_figures_equal_the_json(views, screens):
    for run_id in TIMED:
        for stage, row in zip(views[run_id]["stages"], _rows(screens, run_id), strict=True):
            line, usage = stage["line"], stage["usage"]
            assert row["wall"] == _duration(line["seconds"]), (run_id, row["name"])
            assert row["calls"] == _calls(usage)
            if usage["provider_calls"] or usage["replayed_calls"]:
                assert row["tokens"] == (
                    f"{usage['prompt_tokens']:,} / {usage['completion_tokens']:,}"
                )
                assert row["spent"] == _money(usage["run_spend_usd"])
            else:
                assert (row["tokens"], row["spent"]) == ("", "")
            if not line["skipped_because"] and line["status"] != "failed":
                given, produced = line["given"], line["produced"]
                if given and produced:
                    assert row["io"] == (
                        f"{given['count']:,} {given['noun']} → "
                        f"{produced['count']:,} {produced['noun']}"
                    )


def test_a_live_step_at_the_mockups_scale(screens):
    row = _row(screens, CHECK, "defect enumeration")
    assert (row["kind"], row["work"]) == ("model · live", "live")
    assert row["io"] == "9 obligations → 41 defects"
    assert (row["wall"], row["wallSub"]) == ("1m 01s", "3m 38s in calls")
    assert (row["calls"], row["tokens"]) == ("8 live", "64,159 / 14,446")
    assert (row["spent"], row["spentSub"]) == ("$0.2850", "")
    assert row["href"] == "/runs/a41c09e77d2b5f10/stages/defect%20enumeration"


def test_a_replayed_step_shows_its_recorded_time_and_what_it_cost_to_record(screens):
    row = _row(screens, CHECK, "unit classification")
    assert (row["kind"], row["work"]) == ("model · replayed", "replayed")
    assert row["wallSub"] == "12.4s recorded"
    assert (row["spent"], row["spentSub"]) == ("$0.0000", "$0.0151 recorded")
    assert row["calls"] == "1 replayed"


def test_a_fully_replayed_run(screens):
    header = screens[REPLAYED]["screen"]["header"]
    totals = {x["key"]: (x["value"], x["sub"]) for x in header["totals"]}
    assert totals["spent"][0] == "$0.0000"
    assert totals["evidence"] == ("$0.3918", "includes $0.3918 recorded earlier")
    assert totals["wall"] == ("2.1s", "no live model call in this run")
    works = {r["work"] for r in _rows(screens, REPLAYED)}
    assert "live" not in works
    assert all(r["spent"] in ("", "$0.0000") for r in _rows(screens, REPLAYED))


def test_a_completed_decompose(screens):
    rows = _rows(screens, DECOMPOSE)
    assert [r["name"] for r in rows] == [
        "input reading",
        "prior run lookup",
        "task file parsing",
        "unit classification",
        "synthesis",
        "obligation linking",
        "result storage",
    ]
    header = screens[DECOMPOSE]["screen"]["header"]
    assert header["result"]["text"] == "18 obligations"
    assert header["meta"][1]["text"] == "no revisions"
    assert _row(screens, DECOMPOSE, "synthesis")["io"] == "18 claims → 18 obligations"


# --- the timeline ---------------------------------------------------------------------


def test_bars_are_placed_from_each_steps_recorded_start_and_end(views, screens):
    for run_id in TIMED:
        run = views[run_id]["summary"]["run"]
        start = _instant(run["started_at"])
        ends = [_instant(s["line"]["ended_at"]) for s in views[run_id]["stages"]]
        span = max([_instant(run["ended_at"]), *ends]) - start
        for stage, row in zip(views[run_id]["stages"], _rows(screens, run_id), strict=True):
            begin = _instant(stage["line"]["started_at"]) - start
            end = _instant(stage["line"]["ended_at"]) - start
            assert row["bar"]["left"] == pytest.approx(100 * begin / span, abs=1e-4)
            assert row["bar"]["width"] == pytest.approx(100 * (end - begin) / span, abs=1e-4)
    # And at scale, the bars do sit where the steps ran.
    pair = _row(screens, CHECK, "defect-to-test pair mapping")
    assert pair["bar"]["left"] == pytest.approx(100 * 233 / 458)
    assert pair["bar"]["width"] == pytest.approx(100 * 167 / 458)


def test_the_time_axis_is_shared_and_labelled(screens):
    axis = screens[CHECK]["screen"]["timeline"]["axis"]
    assert [t["label"] for t in axis["ticks"]] == ["0:00", "2:00", "4:00"]
    assert axis["end"] == "7:38"
    small = _run_harness({"axis": 2.1})["axis"]
    assert ([t["label"] for t in small["ticks"]], small["end"]) == (["0s", "1s"], "2.1s")
    tiny = _run_harness({"axis": 0.4})["axis"]
    assert ([t["label"] for t in tiny["ticks"]], tiny["end"]) == (["0.0s", "0.1s", "0.2s"], "0.40s")


def test_each_bar_is_drawn_as_one_of_the_four_kinds_with_a_text_label(screens):
    works = {r["work"] for r in _rows(screens, CHECK)}
    assert works == {"live", "replayed", "sandboxed", "local"}
    execution = _row(screens, CHECK, "execution tier")
    assert (execution["work"], execution["kind"]) == ("sandboxed", "sandboxed tests")
    run_js = (STATIC / "js" / "screens" / "run.js").read_text()
    # The bar's class is its kind, and it carries the kind's label in words.
    assert "class: `run-bar kind-${row.work}`" in run_js
    assert "kind(row.work).label" in run_js
    assert "legend(['live', 'replayed', 'sandboxed', 'local'])" in run_js


def test_the_four_kinds_differ_by_pattern_not_only_colour():
    css = (STATIC / "app.css").read_text()
    values = {
        k: re.search(rf"--kind-{k}:\s*([^;]+);", css).group(1).strip()
        for k in ("live", "replayed", "sandboxed", "local")
    }

    def pattern(value: str) -> str:
        """The value with its colours removed: what is left in greyscale."""
        return re.sub(r"#[0-9A-Fa-f]{3,8}", "C", value)

    shapes = {k: pattern(v) for k, v in values.items()}
    assert len(set(shapes.values())) == 4, shapes
    # At most one kind is a flat fill; the other three carry a pattern.
    assert sum(1 for s in shapes.values() if "gradient" not in s) <= 1


# --- wall time and call time -------------------------------------------------------


def test_wall_time_and_call_time_are_separate_wherever_they_differ(views, screens):
    for run_id in TIMED:
        for stage, row in zip(views[run_id]["stages"], _rows(screens, run_id), strict=True):
            line = stage["line"]
            if line["call_seconds"] is None:
                continue
            differ = _duration(line["call_seconds"]) != _duration(line["seconds"])
            assert (row["wallSub"] != "") == differ, (run_id, row["name"])
            if differ:
                assert row["wallSub"] == f"{_duration(line['call_seconds'])} in calls"
    # One live call whose time equals the step's: one figure.
    assert _row(screens, CHECK, "coverage classification")["wallSub"] == ""


def test_the_page_says_what_each_time_means(screens):
    explain = screens[CHECK]["explain"]
    assert explain.startswith("Wall time is how long a step took on the clock.")
    assert "how long its model calls took added together" in explain
    run_js = (STATIC / "js" / "screens" / "run.js").read_text()
    assert "h('p', { class: 'run-explain' }, EXPLAIN)" in run_js


# --- a failed run ------------------------------------------------------------------


def test_a_failed_run_shows_where_it_stopped_and_no_step_after(repo, views, screens):
    header = screens[FAILED]["screen"]["header"]
    assert header["error"] == {
        "stage": "defect enumeration",
        "where": "Stopped in defect enumeration",
        "error": "LLMError: rate limit",
    }
    assert header["result"]["text"] == "failed"
    rows = _rows(screens, FAILED)
    assert rows[-1]["name"] == views[FAILED]["summary"]["run"]["error"]["stage"]
    assert rows[-1]["failed"] is True
    assert rows[-1]["io"] == "9 obligations → stopped here"
    assert [r["failed"] for r in rows[:-1]] == [False] * (len(rows) - 1)
    assert [r["name"] for r in rows] == _stage_names_on_disk(repo, FAILED)


# --- a run recorded before steps were timed -------------------------------------------


def test_a_run_without_stages_shows_its_usage_table_and_says_why(views, screens):
    assert views[UNTIMED]["stages"] is None
    timeline = screens[UNTIMED]["screen"]["timeline"]
    assert timeline["timed"] is False
    assert timeline["why"] == screens[UNTIMED]["untimed_why"]
    assert "before each step’s start and end were saved" in timeline["why"]
    assert [r["name"] for r in timeline["rows"]] == [
        u["stage"] for u in views[UNTIMED]["summary"]["by_label"]
    ]
    synthesis = timeline["rows"][1]
    assert (synthesis["calls"], synthesis["spent"], synthesis["spentSub"]) == (
        "1 replayed",
        "$0.0000",
        "$0.0010 recorded",
    )
    header = screens[UNTIMED]["screen"]["header"]
    assert header["error"]["where"] == "Stopped outside every step"


# --- the screen is wired and fits a phone -------------------------------------------


def test_the_run_screen_is_routed_and_reads_the_run_route():
    app_js = (STATIC / "js" / "app.js").read_text()
    # `/runs/<id>` opens on the tab chosen for it (#462); Pipeline is this screen.
    assert "route('/runs/:id', renderRunHome" in app_js
    assert "route('/runs/:id/pipeline', renderRun," in app_js
    run_js = (STATIC / "js" / "screens" / "run.js").read_text()
    assert "getJSON(`/api/runs/${encodeURIComponent(params.id)}`)" in run_js


def test_at_phone_width_the_table_scrolls_in_its_frame_and_the_header_stacks():
    css = (STATIC / "app.css").read_text()
    assert re.search(r"\.table-frame\s*\{[^}]*overflow-x:\s*auto", css)
    # Without this a flex child is as wide as its table and the page scrolls.
    assert re.search(r"\.screen, \.table-frame \{ min-width: 0; \}", css)
    phone = css[css.index("@media (max-width: 640px)") :]
    assert re.search(r"\.run-head-top \{ flex-direction: column;", phone)
    assert "minmax(min(200px, 100%), 1fr)" in css  # the totals fall into one column


def test_the_committed_fixture_check_is_unchanged_by_the_screen_writer():
    """The screen states add runs; they never rewrite the committed fixtures."""
    assert (FIXTURE_RUNS / FIXTURE_CHECK / "stages.jsonl").is_file()
    assert not (FIXTURE_RUNS / UNTIMED / "stages.jsonl").exists()


def test_the_cli_and_the_read_layer_agree_on_the_view(repo, views):
    """The CLI's `--json` is `Runs.run` dumped: one read layer behind both."""
    runs = Runs(root=repo / ".acceptance" / "runs")
    for run_id in ALL:
        assert runs.run(run_id).model_dump(mode="json") == views[run_id]
    assert cli.build_parser().parse_args(["run", CHECK, "--json"]).json is True
