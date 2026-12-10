"""The Stage screen (#459): what a step was given, what it produced, and its calls.

Covers the Acceptance items that can be checked without a person:

- "Given" lists every input the step's record names, each linked to the step
  that produced it;
- a step with no tailored view renders through the generic viewer, including
  a made-up step added to a fixture run;
- the step's figures equal `acceptance run <id> --stage <name> --json`;
- the calls table stays usable at 1,637 calls: rows are paged, sortable and
  filterable, and no recording is fetched until a call is opened;
- a step that did nothing shows its reason and no empty tables.

Also: the tailored views (unit classification, synthesis, defect enumeration,
pair mapping) and the CLI's text form, which must show everything the screen
shows. The formatting is the browser's own module, `stage-format.js`, run under
Node by `tests/viewer_stage_format_harness.mjs`. "The owner signs off the
screen against the mockup" is a person's judgement and is not tested here.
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
from pathlib import Path

import pytest

from acceptance import stage_text
from acceptance.review_state import DefectSet, Obligation, ObligationType, PairVerdict
from acceptance.runs import CallRecord, Runs, _max_concurrent, _reused
from acceptance.stage_outputs import DefectEnumerationOutput, SynthesisOutput
from acceptance.stages import PURPOSES, STAGES
from acceptance.viewer.server import make_server
from tests.viewer_runs import (
    MADE_UP_RUN,
    MADE_UP_STAGE,
    _made_up_output,
    claim_set_466,
    synthesis_466,
    write_stage_states,
)

REPO = Path(__file__).resolve().parents[1]
STATIC = REPO / "src" / "acceptance" / "viewer" / "static"
FORMAT_JS = STATIC / "js" / "screens" / "stage-format.js"
SCREEN_JS = STATIC / "js" / "screens" / "stage.js"
HARNESS = Path(__file__).resolve().parent / "viewer_stage_format_harness.mjs"

CHECK = "a41c09e77d2b5f10"  # a completed check at the mockup's scale, 1,637 Jev calls
FIXTURE_CHECK = "20261209-fixture-check"  # a completed check from a real run
D466 = "24b336104d36c466"  # a decompose shaped on the owner's run over #466
OLDER = "20261101-older-layout"  # calls but no stages.jsonl
FAILED = "0d5e81c3a7f92b46"
REPLAYED = "6e234f89dd0be6a8"

CASES = [
    (D466, "unit classification"),
    (D466, "synthesis"),
    (D466, "obligation linking"),
    (D466, "prior run lookup"),
    (D466, "task file parsing"),
    (CHECK, "defect enumeration"),
    (CHECK, "defect-to-test pair mapping"),
    (CHECK, "open-question judgment"),
    (CHECK, "prior run lookup"),
    (FIXTURE_CHECK, "synthesis"),
    (FIXTURE_CHECK, "unit classification"),
    (FIXTURE_CHECK, "defect enumeration"),
    (FIXTURE_CHECK, "defect-to-test pair mapping"),
    (FIXTURE_CHECK, "execution tier"),
    (FIXTURE_CHECK, "verdict"),
    (FAILED, "defect enumeration"),
    (REPLAYED, "synthesis"),
    (OLDER, "synthesis"),
    (MADE_UP_RUN, MADE_UP_STAGE),
]


@pytest.fixture(scope="module")
def repo(tmp_path_factory):
    root = tmp_path_factory.mktemp("repo")
    write_stage_states(root / ".acceptance" / "runs")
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
    """`acceptance run <id> --stage <name> --json`, for every case, as the CLI prints it."""
    return {
        (run_id, name): json.loads(_cli(repo, "run", run_id, "--stage", name, "--json"))
        for run_id, name in CASES
    }


def _node() -> str:
    node = shutil.which("node")
    if node is None:
        if os.environ.get("CI"):
            pytest.fail("CI must run the Stage-screen formatting tests; no `node` on PATH")
        pytest.skip("no `node` on PATH")
    return node


def _harness(detail: dict, states: list[dict] | None = None) -> dict:
    out = subprocess.run(
        [_node(), str(HARNESS), str(FORMAT_JS)],
        input=json.dumps({"detail": detail, "states": states or []}),
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "TZ": "UTC"},
    )
    return json.loads(out.stdout)


@pytest.fixture(scope="module")
def screens(details) -> dict[tuple[str, str], dict]:
    return {case: _harness(detail) for case, detail in details.items()}


def _reads_on_disk(repo: Path, run_id: str, name: str) -> list[str]:
    """The step's `reads`, read here from `stages.jsonl` independently of the read layer."""
    path = repo / ".acceptance" / "runs" / run_id / "stages.jsonl"
    if not path.is_file():
        return []
    for line in path.read_text().splitlines():
        record = json.loads(line)
        if record["name"] == name:
            return record["reads"]
    return []


def _flat(text: str) -> str:
    return " ".join(text.split())


# --- Given --------------------------------------------------------------------


@pytest.mark.parametrize(("run_id", "name"), CASES)
def test_given_lists_every_input_the_record_names_each_linked(repo, screens, run_id, name):
    reads = _reads_on_disk(repo, run_id, name)
    inputs = screens[(run_id, name)]["screen"]["given"]["inputs"]
    assert [i["stage"] for i in inputs] == reads
    for item in inputs:
        assert item["href"] == f"/runs/{run_id}/stages/{item['stage'].replace(' ', '%20')}"


def test_the_inputs_name_the_step_number_and_what_it_produced(screens):
    (synthesis,) = screens[(D466, "synthesis")]["screen"]["given"]["inputs"]
    assert synthesis["from"] == "from 4 unit classification"
    assert synthesis["what"] == f"{len(claim_set_466().claims)} claims"
    linking = screens[(D466, "obligation linking")]["screen"]["given"]["inputs"]
    assert [i["what"] for i in linking] == [
        "6 obligations",
        "did nothing: no continued run was found",
    ]


def test_items_held_back_are_listed_with_their_reason(screens):
    given = screens[(CHECK, "defect enumeration")]["screen"]["given"]
    assert given["heldBack"] == [
        {"id": "no-change-to-check-or-decompose-output", "reason": "requires no test evidence"}
    ]


def test_a_step_that_reads_the_prior_run_says_what_it_reused(screens):
    reused = screens[(CHECK, "defect enumeration")]["screen"]["given"]["reused"]
    assert reused["items"] == []
    assert reused["text"].startswith("None reused from an earlier review")
    assert screens[(D466, "synthesis")]["screen"]["given"]["reused"] is None


def test_the_read_layer_finds_items_reused_from_an_earlier_review():
    def defect_set(oid: str, carried: str | None) -> DefectSet:
        return DefectSet(obligation_id=oid, carried_from=carried)

    enumeration = DefectEnumerationOutput(
        defect_sets=[defect_set("a", "9527671"), defect_set("b", None)]
    )
    assert [(r.kind, r.id, r.carried_from) for r in _reused(enumeration)] == [
        ("defect set", "a", "9527671")
    ]
    verdict = PairVerdict(defect_id="a/d1", test_id="t", kills=True, carried_from="9527671")
    from acceptance.defects.pair_mapping import PairMappingResult

    assert [r.id for r in _reused(PairMappingResult(verdicts=[verdict]))] == ["a/d1 / t"]
    obligation = Obligation(
        id="o",
        description="d",
        type=ObligationType.CONSTRAINT,
        importance="normal",
        explicit=True,
        observable_behavior="b",
        carried_forward_from="9527671",
    )
    assert [r.kind for r in _reused(SynthesisOutput(obligations=[obligation]))] == ["obligation"]


# --- the generic viewer ---------------------------------------------------------


def test_a_made_up_step_renders_through_the_generic_viewer(screens, details):
    detail = details[(MADE_UP_RUN, MADE_UP_STAGE)]
    assert detail["purpose"] is None
    assert detail["output"]["output"] == _made_up_output()
    assert [c["stage"] for c in detail["calls"]] == [MADE_UP_STAGE, MADE_UP_STAGE]
    screen = screens[(MADE_UP_RUN, MADE_UP_STAGE)]["screen"]
    assert screen["header"]["title"] == MADE_UP_STAGE
    assert screen["header"]["crumb"]["position"] == "step 3 of 3"
    produced = screen["produced"]
    assert produced["view"] == "generic"
    assert produced["title"] == "Produced: 1 frobnications"
    tree = produced["tree"]
    labels = [f["label"] for f in tree["fields"]]
    assert labels == ["summary", "threshold", "strict", "note", "tags", "widgets", "empty list"]
    by_label = {f["label"]: f["value"] for f in tree["fields"]}
    assert by_label["strict"] == {"kind": "text", "text": "yes"}
    assert by_label["note"] == {"kind": "empty", "text": "none"}
    assert by_label["tags"]["text"] == "alpha, beta"
    assert by_label["summary"]["long"] is True
    widgets = by_label["widgets"]["items"]
    assert [w["title"] for w in widgets] == ["widget-1", "widget-2"]
    # The field used as an item's title is not repeated among its fields.
    assert [f["key"] for f in widgets[1]["value"]["fields"]] == ["state", "reason"]


def test_every_step_without_a_tailored_view_uses_the_generic_viewer(screens):
    tailored = {
        "unit classification": "units",
        "synthesis": "obligations",
        "defect enumeration": "defects",
        "defect-to-test pair mapping": "pairs",
    }
    for (_, name), screen in screens.items():
        view = screen["screen"]["produced"]["view"]
        if view != "none":
            assert view == tailored.get(name, "generic"), name


def test_the_made_up_step_is_served_by_the_viewer(repo, details):
    server = make_server(port=0, repo=repo)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        host, port = server.server_address[:2]
        conn = http.client.HTTPConnection(host, port)
        conn.request("GET", f"/api/runs/{MADE_UP_RUN}/stages/{MADE_UP_STAGE}")
        response = conn.getresponse()
        assert response.status == 200
        assert json.loads(response.read()) == details[(MADE_UP_RUN, MADE_UP_STAGE)]
        conn.request("GET", f"/runs/{MADE_UP_RUN}/stages/{MADE_UP_STAGE}")
        page = conn.getresponse()
        assert page.status == 200
        assert b'id="screen"' in page.read()
    finally:
        server.shutdown()
        server.server_close()


def test_the_app_routes_the_stage_url_and_the_run_screen_links_to_it():
    app = (STATIC / "js" / "app.js").read_text()
    assert "route('/runs/:id/stages/:name', renderStage" in app
    run_format = (STATIC / "js" / "screens" / "run-format.js").read_text()
    assert "/stages/${encodeURIComponent(line.name)}" in run_format


# --- figures --------------------------------------------------------------------


@pytest.mark.parametrize(("run_id", "name"), CASES)
def test_the_figures_equal_the_json(screens, details, run_id, name):
    """Each figure the header shows, checked against `--json` by the CLI's own
    formatter, a second implementation of the same rules."""
    shown = [
        (f["label"], f["value"]) for f in screens[(run_id, name)]["screen"]["header"]["figures"]
    ]
    assert shown == stage_text.figures(details[(run_id, name)])


def test_the_figures_at_the_mockups_scale(screens):
    figures = {
        f["key"]: f["value"]
        for f in screens[(CHECK, "defect enumeration")]["screen"]["header"]["figures"]
    }
    assert figures == {
        "wall": "1m 01s",
        "calls-time": "3m 38s, 8 at once",
        "tokens": "64,159 in · 14,446 out",
        "spent": "$0.2850",
        "model": "anthropic/claude-sonnet-5-5",
        "controls": "temperature 0",
    }


@pytest.mark.parametrize("case", [(D466, "synthesis"), (CHECK, "defect enumeration")])
def test_the_controls_are_labelled_as_applied(screens, details, repo, case):
    """The run record holds the controls as the provider applied them, so the
    figure says so; a bare "seed none · temperature none" beside the model read
    as if the run asked for nothing."""
    figures = screens[case]["screen"]["header"]["figures"]
    (control,) = [f for f in figures if f["key"] == "controls"]
    assert control["label"] == "controls applied"
    assert all("temperature" not in f["value"] for f in figures if f["key"] == "model")
    text = _flat(_cli(repo, "run", case[0], "--stage", case[1]))
    assert f"controls applied {control['value']}" in text


@pytest.mark.parametrize(("run_id", "name"), CASES)
def test_every_field_the_screen_reads_is_in_the_json(screens, details, run_id, name):
    def present(obj, parts):
        for part in parts:
            if isinstance(obj, list):
                obj = obj[int(part)]
            elif isinstance(obj, dict) and part in obj:
                obj = obj[part]
            else:
                return False
        return True

    # The saved output is walked by its own keys (the generic viewer and the
    # tailored views probe an item's title fields), and a key there may hold a
    # dot (`loan.py#0`), so those paths are checked as far as the output itself.
    missing = [
        path
        for path in screens[(run_id, name)]["accessed"]
        if not path.startswith("output.output.")
        and not present(details[(run_id, name)], path.split("."))
    ]
    # A read of an absent optional key (`reasoning_tokens` on an old call, say)
    # is allowed only where the JSON holds its parent.
    assert all(present(details[(run_id, name)], p.split(".")[:-1]) for p in missing), missing


def test_the_most_calls_at_once_is_read_from_their_times():
    def call(i: int, start: str, end: str) -> CallRecord:
        return CallRecord(
            index=i, stage="s", key=str(i), served_from="provider", started_at=start, ended_at=end
        )

    t = "2026-12-10T10:00:0{}+00:00"
    assert (
        _max_concurrent([call(0, t.format(0), t.format(2)), call(1, t.format(1), t.format(3))]) == 2
    )
    # Touching is not overlapping.
    assert (
        _max_concurrent([call(0, t.format(0), t.format(1)), call(1, t.format(1), t.format(2))]) == 1
    )
    assert (
        _max_concurrent([CallRecord(index=0, stage="s", key="k", served_from="recording")]) is None
    )


def test_every_step_has_a_sentence_saying_what_it_does():
    assert set(PURPOSES) == {stage.name for stage in STAGES}
    assert all(sentence.endswith(".") for sentence in PURPOSES.values())


# --- calls ----------------------------------------------------------------------


def test_the_calls_table_is_paged_at_1637_calls(details):
    detail = details[(CHECK, "defect-to-test pair mapping")]
    jev = [c for c in detail["calls"] if c["stage"] == "defect-to-test pair judgement (Jev)"]
    assert len(jev) == 1637
    base = {"answered": "all", "subject": "", "sort": "order", "descending": False}
    out = _harness(detail, [{**base, "page": 0}, {**base, "page": 33}, {**base, "page": 999}])
    first, last, beyond = out["pages"]
    total = len(detail["calls"])
    assert first["total"] == total and first["pages"] == math.ceil(total / 50)
    assert len(first["rows"]) == 50
    assert first["range"] == f"1–50 of {total:,}"
    assert [r["n"] for r in first["rows"]] == [c["index"] + 1 for c in detail["calls"][:50]]
    assert len(last["rows"]) == total - 33 * 50
    assert beyond["page"] == last["page"]


def test_the_calls_sort_by_time_tokens_and_spend(details):
    detail = details[(CHECK, "defect-to-test pair mapping")]
    base = {"answered": "all", "subject": "", "descending": True, "page": 0}
    out = _harness(detail, [{**base, "sort": s} for s in ("time", "in", "out", "spend")])
    calls = detail["calls"]
    by = {
        "time": max(c["seconds"] for c in calls),
        "in": max(c["usage"]["prompt_tokens"] for c in calls),
        "out": max(c["usage"]["completion_tokens"] for c in calls),
        "spend": max(c["usage"]["cost_usd"] for c in calls),
    }
    time, tokens_in, tokens_out, spend = (page["rows"][0] for page in out["pages"])
    assert time["time"] == by["time"]
    assert tokens_in["tokensIn"] == by["in"]
    assert tokens_out["tokensOut"] == by["out"]
    assert spend["spend"] == by["spend"]


def test_the_calls_filter_by_live_or_replayed_and_by_subject(details):
    detail = details[(CHECK, "defect-to-test pair mapping")]
    base = {"sort": "order", "descending": False, "page": 0}
    subject = "defect:usage-table-covers-every-measurement-call/d1"
    out = _harness(
        detail,
        [
            {**base, "answered": "replayed", "subject": ""},
            {**base, "answered": "live", "subject": ""},
            {**base, "answered": "all", "subject": subject},
        ],
    )
    replayed, live, about = out["pages"]
    assert replayed["total"] == 0 and replayed["range"] == "none"
    assert live["total"] == len(detail["calls"])
    expected = [
        c
        for c in detail["calls"]
        if any(f"{i['kind']}:{i['id']}" == subject for i in c["subjects"]["items"])
    ]
    assert about["total"] == len(expected) > 0
    screen = _harness(detail)["screen"]
    choices = {s["id"]: s["calls"] for s in screen["calls"]["subjects"]}
    assert choices[subject] == len(expected)


def test_no_recording_is_fetched_until_a_call_is_opened(details):
    """The screen asks the API for the step alone; each call row is a link to
    the call's own screen, which is where its recording is read."""
    source = SCREEN_JS.read_text()
    fetches = re.findall(r"getJSON\(\s*`([^`]*)`", source)
    assert fetches == [
        "/api/runs/${encodeURIComponent(params.id)}/stages/${encodeURIComponent(params.name)}"
    ]
    detail = details[(CHECK, "defect-to-test pair mapping")]
    assert all("recording" not in call for call in detail["calls"])
    page = _harness(detail, [{"answered": "all", "subject": "", "sort": "order", "page": 0}])
    row = page["pages"][0]["rows"][0]
    assert row["href"] == f"/runs/{CHECK}/calls/{row['key']}"


# --- a step that did nothing --------------------------------------------------


def test_a_step_that_did_nothing_shows_its_reason_and_no_empty_tables(screens, repo):
    screen = screens[(CHECK, "open-question judgment")]["screen"]
    assert screen["skipped"] == "no open questions were raised"
    assert screen["calls"] is None
    assert screen["given"]["inputs"] == [] and screen["given"]["heldBack"] == []
    text = _cli(repo, "run", CHECK, "--stage", "open-question judgment")
    assert "This step did nothing: no open questions were raised" in text
    assert "Model calls" not in text and "Produced" not in text and "Given" not in text
    # stage.js draws a panel for a skipped step only when it has something in it.
    source = SCREEN_JS.read_text()
    assert "const hasProduced = !view.skipped || (detail.output && !view.produced.empty);" in source


def test_a_step_that_did_nothing_but_saved_an_empty_output_shows_no_output_panel(screens):
    produced = screens[(D466, "prior run lookup")]["screen"]["produced"]
    assert produced["empty"] is True


# --- the tailored views --------------------------------------------------------


def test_unit_classification_groups_claims_unsure_and_background(screens):
    units = screens[(D466, "unit classification")]["screen"]["produced"]["units"]
    claim_set = claim_set_466()
    groups = {g["key"]: g for g in units["groups"]}
    assert set(groups) == {"feeds", "unsure", "background"}
    for key, group in groups.items():
        expected = [u for u in claim_set.units if u.decision.value == key]
        assert [i["id"] for i in group["items"]] == [u.id for u in expected]
        assert [i["reason"] for i in group["items"]] == [u.reason for u in expected]
    assert units["summary"] == "13 units: 8 claims · 1 unsure · 4 set aside as background"
    assert units["undecided"].startswith("1 unit(s) were not decided")
    unsure = groups["unsure"]["items"][0]
    assert unsure["claim"] == "claim-07"  # an unsure unit still feeds a claim


def test_synthesis_shows_each_obligation_with_the_claims_it_cites(screens):
    view = screens[(D466, "synthesis")]["screen"]["produced"]["obligations"]
    claims = {c.id: c for c in claim_set_466().claims}
    expected = synthesis_466().obligations
    assert [o["id"] for o in view["items"]] == [o.id for o in expected]
    for shown, obligation in zip(view["items"], expected, strict=True):
        assert shown["description"] == obligation.description
        assert shown["lookFor"] == obligation.observable_behavior
        assert shown["tags"][0] == "requested_behavior"
        assert [(c["id"], c["line"]) for c in shown["claims"]] == [
            (r.id, claims[r.id].line) for r in obligation.claims
        ]
        assert all(c["text"] for c in shown["claims"])
    assert view["silent"] == [] and view["declined"] == []


def test_synthesis_shows_claims_no_obligation_cites_with_their_reason(screens):
    view = screens[(FIXTURE_CHECK, "synthesis")]["screen"]["produced"]["obligations"]
    assert view["declined"] == [
        {
            "id": "claim-01",
            "line": 2,
            "text": "The schedule pays the loan off in equal monthly payments.",
            "reason": "test double: supports no obligation",
        }
    ]


def test_defect_enumeration_shows_defects_by_obligation_and_what_became_of_each(screens):
    view = screens[(CHECK, "defect enumeration")]["screen"]["produced"]["defects"]
    assert view["total"] == 41
    first = view["rows"][0]
    assert first["obligation"] == "usage-table-covers-every-measurement-call"
    assert (first["defects"], first["killed"], first["survived"], first["notJudged"]) == (
        6,
        4,
        2,
        0,
    )
    assert first["open"] is True and not any(r["open"] for r in view["rows"][1:])
    assert first["items"][0]["short"] == "d1"
    assert first["items"][4]["outcome"] == "survived"
    last = view["rows"][-1]
    assert last["notJudged"] == 5


def test_defect_enumeration_uses_the_execution_tiers_outcome_as_stored(screens):
    rows = screens[(FIXTURE_CHECK, "defect enumeration")]["screen"]["produced"]["defects"]["rows"]
    assert {i["id"]: i["mutation"] for r in rows for i in r["items"]} == {
        "equal-payments/wrong-amount": ["survived"],
        "equal-payments/wrong-count": ["survived"],
        "one-per-month/wrong-amount": ["survived"],
        "one-per-month/wrong-count": ["survived"],
    }


def test_pair_mapping_shows_verdicts_by_defect_and_test(screens, details):
    view = screens[(CHECK, "defect-to-test pair mapping")]["screen"]["produced"]["pairs"]
    output = details[(CHECK, "defect-to-test pair mapping")]["output"]["output"]
    kills = sum(v["kills"] for v in output["verdicts"])
    assert view["summary"] == (
        f"{len(output['verdicts'])} pair verdicts: {kills} fail on their defect, "
        f"{len(output['verdicts']) - kills} pass · {len(output['unjudged'])} pairs not judged"
    )
    assert len(view["groups"]) == 8
    shown = sum(
        len(d["verdicts"]) + len(d["unjudged"]) for g in view["groups"] for d in g["defects"]
    )
    assert shown == len(output["verdicts"]) + len(output["unjudged"])
    defect = view["groups"][0]["defects"][0]
    assert defect["description"].startswith("The table is built from the last repeat only")


# --- the CLI ----------------------------------------------------------------------


def _screen_texts(screen: dict) -> list[str]:
    """Every stored text and figure the screen shows, for comparing with the CLI."""
    texts = [screen["header"]["title"], screen["header"]["purpose"], screen["skipped"]]
    texts += [f"{f['label']} {f['value']}" for f in screen["header"]["figures"]]
    given = screen["given"]
    texts += [i["from"] for i in given["inputs"]] + [i["what"] for i in given["inputs"]]
    texts += [h["reason"] for h in given["heldBack"]] + [h["id"] for h in given["heldBack"]]
    produced = screen["produced"]
    if screen["skipped"] and produced.get("empty"):
        return [t for t in texts if t]  # the screen draws no Produced panel then
    if produced.get("units"):
        for group in produced["units"]["groups"]:
            texts += [i["text"] for i in group["items"]] + [i["reason"] for i in group["items"]]
    if produced.get("obligations"):
        for o in produced["obligations"]["items"]:
            texts += [o["id"], o["description"], o["lookFor"]] + [c["text"] for c in o["claims"]]
    if produced.get("defects"):
        for row in produced["defects"]["rows"]:
            texts.append(row["obligation"])
            texts += [i["description"] for i in row["items"]]
    if produced.get("pairs"):
        for g in produced["pairs"]["groups"]:
            texts += [d["description"] for d in g["defects"]]
            texts += [v["test"] for d in g["defects"] for v in d["verdicts"]]
    if produced.get("tree"):
        texts += [f["label"] for f in produced["tree"]["fields"]]
    return [t for t in texts if t]


@pytest.mark.parametrize(("run_id", "name"), CASES)
def test_the_cli_text_shows_everything_the_screen_shows(repo, screens, run_id, name):
    text = _flat(_cli(repo, "run", run_id, "--stage", name))
    missing = [t for t in _screen_texts(screens[(run_id, name)]["screen"]) if _flat(t) not in text]
    assert missing == []


def test_the_cli_text_is_not_json(repo):
    text = _cli(repo, "run", D466, "--stage", "synthesis")
    assert not text.lstrip().startswith("{")
    assert "Look for: " in text and "< claim-05 · line 12:" in text


def test_the_json_is_exactly_the_read_layer_structure(repo, details):
    runs = Runs(root=repo / ".acceptance" / "runs")
    for (run_id, name), detail in details.items():
        assert detail == runs.stage(run_id, name).model_dump(mode="json")


# --- found at review: code marks and the given count ---------------------------


def test_code_spans_are_drawn_without_their_backticks(details):
    """Stored text holds each code span once, marked with single backticks.
    The screen sets it in the code face and drops the marks."""
    obligation = details[(D466, "synthesis")]["output"]["output"]["obligations"][1]
    text = obligation["description"]
    assert text.startswith("`--continue` ")
    script = (
        "const m = await import(process.argv[1]);"
        "process.stdout.write(JSON.stringify(m.spans(process.argv[2])));"
    )
    out = subprocess.run(
        [_node(), "--input-type=module", "-e", script, FORMAT_JS.as_uri(), text],
        capture_output=True,
        text=True,
        check=True,
    )
    parts = json.loads(out.stdout)
    assert parts[0] == {"code": True, "text": "--continue"}
    assert all("`" not in p["text"] for p in parts)
    assert "".join(p["text"] for p in parts) == text.replace("`", "")
    # The screen draws code runs from that text, not from the marked original.
    source = SCREEN_JS.read_text()
    assert "s.code ? h('code', { class: 'inline-code' }, s.text)" in source


def test_the_given_count_titles_the_panel_and_is_not_a_second_row(repo, screens):
    given = screens[(D466, "synthesis")]["screen"]["given"]
    assert given["title"] == "Given: 9 claims"
    assert [(i["what"], i["from"]) for i in given["inputs"]] == [
        ("9 claims", "from 4 unit classification")
    ]
    assert "headline" not in given
    text = _cli(repo, "run", D466, "--stage", "synthesis")
    section = text.split("Given: 9 claims\n", 1)[1].split("\n\n", 1)[0]
    assert section.strip().splitlines() == ["9 claims  from 4 unit classification"]
