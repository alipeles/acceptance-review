"""The Obligation screen (#461): one obligation, from the task text to its rating
and what is still needed, in six steps.

Covers the Acceptance items that can be checked without a person:

- every step is drawn from saved stage outputs, and every "open the call" link
  resolves to a call of the step that produced it, about this obligation, its
  claims or defects, or a whole input;
- the stored tier is shown, a static judgement is never drawn as
  defect-killed, and an unconfirmed recommendation says so;
- indeterminate, an unjudged pair and an open question each have their own
  state, never pass or fail;
- a scope exclusion owed no test shows steps 1, 2 and 5 and says why 3, 4 and 6
  do not apply; a decompose run shows steps 1 and 2 and says why the rest do not;
- for the fixture check, the partially supported obligation names its surviving
  defect and what was tried against it;
- the figures on screen equal `acceptance run <id> --obligation <id> --json`.

"The owner signs off against the mockup" is a person's judgement and is not
tested here. The formatting is the browser's own module, `obligation-format.js`,
run under Node by `tests/viewer_call_format_harness.mjs`. The runs are written
into a temporary store by `tests/viewer_runs.py`; none is committed beyond the
existing fixture check.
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
from urllib.parse import quote

import pytest

from acceptance.defects.support import _class_for
from acceptance.runs import SUPPORT_RULES, Runs
from acceptance.stages import stage_for_call
from acceptance.viewer.server import make_server
from tests.viewer_runs import (
    D466_RUN,
    EXCLUSION,
    FINAL,
    FIXTURE_CHECK,
    OBLIGATION_RUN,
    write_call_states,
    write_obligation_states,
)

REPO = Path(__file__).resolve().parents[1]
STATIC = REPO / "src" / "acceptance" / "viewer" / "static"
FORMAT_JS = STATIC / "js" / "screens" / "obligation-format.js"
HARNESS = Path(__file__).resolve().parent / "viewer_call_format_harness.mjs"

PARTIAL = (FIXTURE_CHECK, "equal-payments")  # 1 of 2 killed; wrong-amount survives
STRONG = (OBLIGATION_RUN, "one-per-month")  # 2 of 2 killed; was partially supported
INDETERMINATE = (OBLIGATION_RUN, FINAL)  # 0 of 2 killed, 1 unknown; an open question
SCOPE = (OBLIGATION_RUN, EXCLUSION)  # a scope exclusion owed no test
DECOMPOSE = (D466_RUN, "continue-help-text")  # a decompose run
CASES = [PARTIAL, STRONG, INDETERMINATE, SCOPE, DECOMPOSE, (OBLIGATION_RUN, "equal-payments")]
LISTS = [FIXTURE_CHECK, OBLIGATION_RUN, D466_RUN]


@pytest.fixture(scope="module")
def repo(tmp_path_factory):
    root = tmp_path_factory.mktemp("repo")
    runs = root / ".acceptance" / "runs"
    write_call_states(runs, tmp_path_factory.mktemp("transcripts"))
    write_obligation_states(runs)
    return root


def _runs_dir(repo: Path) -> Path:
    return repo / ".acceptance" / "runs"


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
    return {
        case: json.loads(_cli(repo, "run", case[0], "--obligation", case[1], "--json"))
        for case in CASES
    }


@pytest.fixture(scope="module")
def listings(repo) -> dict[str, dict]:
    return {
        run_id: json.loads(_cli(repo, "run", run_id, "--obligation", "--json")) for run_id in LISTS
    }


def _node() -> str:
    node = shutil.which("node")
    if node is None:
        if os.environ.get("CI"):
            pytest.fail("CI must run the Obligation-screen formatting tests; no `node` on PATH")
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


@pytest.fixture(scope="module")
def screens(details) -> dict[tuple[str, str], dict]:
    return {case: _harness(detail) for case, detail in details.items()}


@pytest.fixture(scope="module")
def lists(listings) -> dict[str, dict]:
    return {run_id: _harness(listing, "list") for run_id, listing in listings.items()}


def _steps(screen: dict) -> dict[int, dict]:
    return {s["n"]: s for s in screen["screen"]["steps"]}


def _calls(repo: Path, run_id: str) -> list[dict]:
    path = _runs_dir(repo) / run_id / "calls.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()]


# --- every step is drawn from saved outputs and links to its calls ----------------


@pytest.mark.parametrize("case", CASES)
def test_every_open_the_call_link_is_a_call_of_the_step_about_this_obligation(
    repo, details, screens, case
):
    """Each call a step links to is, in calls.jsonl, a call of that step's stage,
    and names this obligation, one of its claims or defects, or a whole input."""
    run_id, ob = case
    records = _calls(repo, run_id)
    detail = details[case]
    own = {ob} | {c["id"] for c in detail["claims"]} | {d["defect_id"] for d in detail["defects"]}
    for step in detail["steps"]:
        for link in step["calls"]:
            record = records[link["number"] - 1]
            assert record["key"] == link["key"]
            assert stage_for_call(record["stage"]).name == step["stage"], (step["n"], link)
            subjects = record.get("subjects") or {}
            named = {item["id"] for item in subjects.get("items") or []}
            assert subjects.get("whole") or own & named, (step["n"], link)
    for step in screens[case]["screen"]["steps"]:
        for link in step["source"]["calls"]:
            assert link["href"] == f"/runs/{run_id}/calls/{link['number']}"


def test_a_defects_calls_name_that_defect(repo, details):
    run_id, _ = INDETERMINATE
    records = _calls(repo, run_id)
    for defect in details[INDETERMINATE]["defects"]:
        assert defect["calls"], defect["defect_id"]
        for group in defect["calls"]:
            for link in group["calls"]:
                record = records[link["number"] - 1]
                named = {item["id"] for item in (record.get("subjects") or {}).get("items") or []}
                assert defect["defect_id"] in named or FINAL in named, link


def test_the_steps_quote_the_saved_records(repo, details):
    """Step 1 quotes the claims word for word from the saved unit classification,
    and step 3's defects are the saved defect set."""
    run_id, ob = INDETERMINATE
    outputs = _runs_dir(repo) / run_id / "outputs"
    saved = json.loads((outputs / "unit-classification.json").read_text())
    claims = {c["id"]: c for c in saved["output"]["claims"]}
    for claim in details[INDETERMINATE]["claims"]:
        assert claim["span"] == claims[claim["id"]]["span"]
    assert [d["defect_id"] for d in details[INDETERMINATE]["defects"]] == [
        f"{ob}/rounding-left",
        f"{ob}/last-skipped",
    ]


def test_the_links_are_served_by_the_viewer(repo, screens, lists):
    server = make_server(port=0, repo=repo)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        host, port = server.server_address[:2]
        conn = http.client.HTTPConnection(host, port)
        hrefs = set()
        for screen in screens.values():
            for step in screen["screen"]["steps"]:
                hrefs |= {c["href"] for c in step["source"]["calls"]}
        for screen in lists.values():
            hrefs |= {row["href"] for row in screen["screen"]["rows"]}
        assert hrefs
        for href in sorted(hrefs):
            conn.request("GET", "/api" + href)
            response = conn.getresponse()
            response.read()
            assert response.status == 200, href
        for path in (
            f"/runs/{OBLIGATION_RUN}/obligations",
            f"/runs/{OBLIGATION_RUN}/obligations/{FINAL}",
        ):
            conn.request("GET", path)
            page = conn.getresponse()
            assert page.status == 200
            assert b'id="screen"' in page.read()
    finally:
        server.shutdown()
        server.server_close()


# --- tiers and confirmation --------------------------------------------------------


@pytest.mark.parametrize("case", [PARTIAL, STRONG, INDETERMINATE])
def test_the_stored_tier_is_shown_and_static_is_never_drawn_as_defect_killed(
    details, screens, case
):
    names = {2: "static", 4: "defect-killed"}
    traces = {t["defect"]["id"]: t for t in details[case]["trace"]["defects"]}
    rows = _steps(screens[case])[3]["body"]["rows"]
    for row in rows:
        verdicts = traces[row["id"]]["verdicts"]
        stored = [names[v["tier"]] for v in verdicts]
        shown = [c["tier"] for c in row["checks"] if c["kind"] == "verdict"]
        assert shown == stored
        if all(v["tier"] == 2 for v in verdicts):
            assert row["tier"] != "defect-killed"
        assert row["tier"] == (details[case]["defects"][rows.index(row)]["tier"])
    assert "defect-killed" not in json.dumps(_steps(screens[case])[3]["body"]) or any(
        v["tier"] == 4 for t in traces.values() for v in t["verdicts"]
    )


def test_an_unconfirmed_recommendation_says_so(details, screens):
    for case in (PARTIAL, INDETERMINATE):
        assert all(r["confirmed"] is False for r in details[case]["recommendations"])
        items = _steps(screens[case])[6]["body"]["items"]
        assert items
        for item in items:
            assert item["isConfirmed"] is False
            assert item["confirmed"].startswith("Not confirmed.")


# --- states of their own -----------------------------------------------------------


def test_indeterminate_an_unjudged_pair_and_an_open_question_each_have_their_own_state(
    details, screens
):
    screen = screens[INDETERMINATE]["screen"]
    assert screen["header"]["verdict"]["state"] == "indeterminate"
    assert screen["header"]["verdict"]["label"] == "indeterminate"
    rows = {r["short"]: r for r in _steps(screens[INDETERMINATE])[3]["body"]["rows"]}
    unknown = rows["rounding-left"]
    assert unknown["state"] == "unknown"
    assert unknown["stateLabel"] == "unknown"
    [check] = unknown["checks"]
    assert check["kind"] == "unjudged"
    assert check["result"] == "not judged: unanswered"
    assert "kills" not in check
    assert unknown["tier"] is None
    questions = _steps(screens[INDETERMINATE])[2]["body"]["questions"]
    assert [(q["id"], q["state"], q["label"]) for q in questions] == [
        ("oq-final-rounding", "open", "open question, not resolved")
    ]
    # None of the three is drawn as a pass or a fail.
    states = {screen["header"]["verdict"]["state"], unknown["state"], questions[0]["state"]}
    assert not states & {"killed", "survived", "pass", "fail", "strongly-supported", "unsupported"}


def test_the_css_gives_each_state_a_pattern_or_label_not_only_a_colour():
    css = (STATIC / "app.css").read_text()
    for selector, pattern in [
        (".rating-indeterminate", "dotted"),
        (".chain-defect.state-unknown", "repeating-linear-gradient"),
        (".defect-state-unknown::before", "'? '"),
        (".defect-state-survived::before", "'! '"),
        (".open-question .question-label", "wavy"),
        (".step.state-not-applicable .card", "dashed"),
        (".step.state-not-in-record .card", "dotted"),
        (".confirmed.is-unconfirmed", "dashed"),
    ]:
        rule = re.search(re.escape(selector) + r"[^{]*\{([^}]*)\}", css)
        assert rule and pattern in rule.group(1), selector


# --- steps that do not apply -------------------------------------------------------


def test_a_scope_exclusion_shows_steps_1_2_and_5_and_says_why_not_3_4_and_6(screens):
    steps = _steps(screens[SCOPE])
    assert [n for n, s in steps.items() if s["state"] == "shown"] == [1, 2, 5]
    for n in (3, 4, 6):
        assert steps[n]["state"] == "not-applicable"
        assert steps[n]["stateLabel"] == "Does not apply"
        assert "No test is owed" in steps[n]["note"]
    assert steps[5]["body"]["rows"][0] == ["status", "addressed", True]
    assert screens[SCOPE]["screen"]["header"]["verdict"]["label"] == "owed no test"


def test_a_decompose_run_shows_steps_1_and_2_and_says_why_not_the_rest(screens):
    steps = _steps(screens[DECOMPOSE])
    assert [n for n, s in steps.items() if s["state"] == "shown"] == [1, 2]
    for n in (3, 4, 5, 6):
        assert steps[n]["state"] == "not-applicable"
        assert "decompose run" in steps[n]["note"]
    assert screens[DECOMPOSE]["screen"]["header"]["verdict"]["label"] == "not rated"


def test_a_step_the_run_never_reached_has_no_stage_link(repo, screens):
    """A step with no line in the run's step record is named but not linked: its
    Stage page would hold nothing. A step that ran but does not apply to this
    obligation (a scope exclusion's steps 3, 4 and 6) keeps its link."""
    ran = {
        json.loads(line)["name"]
        for line in (_runs_dir(repo) / D466_RUN / "stages.jsonl").read_text().splitlines()
    }
    for n, step in _steps(screens[DECOMPOSE]).items():
        source = step["source"]
        if n <= 2:
            assert (
                source["stageHref"]
                == f"/runs/{D466_RUN}/stages/{quote(source['stage'].split(' ', 1)[1])}"
            )
        else:
            assert source["stageHref"] is None
            assert source["stage"] not in ran
    for n in (3, 4, 6):
        assert _steps(screens[SCOPE])[n]["source"]["stageHref"]


# --- why partially supported rather than strongly ----------------------------------


def test_partially_supported_names_the_surviving_defect_and_what_was_tried(screens):
    screen = screens[PARTIAL]["screen"]
    assert screen["header"]["verdict"]["label"] == "partially_supported"
    assert "1 survives" in screen["header"]["verdict"]["text"]
    rows = {r["id"]: r for r in _steps(screens[PARTIAL])[3]["body"]["rows"]}
    survived = rows["equal-payments/wrong-amount"]
    assert survived["state"] == "survived"
    hows = [(c["kind"], c["result"]) for c in survived["checks"]]
    assert hows == [("edit", "survived"), ("verdict", "passes with it")]
    edit, read = survived["checks"]
    assert "not verified" in edit["text"]
    assert read["test"] == "test_loan.py::test_returns_a_payment_for_each_month"
    assert read["tier"] == "static"
    rating = _steps(screens[PARTIAL])[4]["body"]
    assert rating["gap"] == (
        "strongly_supported needs every listed defect killed. Not killed: wrong-amount (survived)."
    )
    assert [r["applies"] for r in rating["rules"]] == [False, True, False, False]


def test_a_continued_run_says_whether_the_rating_changed(screens):
    strong = _steps(screens[STRONG])[4]["body"]
    assert strong["priorState"] == "changed"
    assert FIXTURE_CHECK in strong["prior"] and "partially_supported" in strong["prior"]
    same = _steps(screens[(OBLIGATION_RUN, "equal-payments")])[4]["body"]
    assert same["priorState"] == "same"


def test_the_rules_shown_are_the_rules_support_derivation_applies():
    examples = [(2, 2, 0), (1, 2, 0), (0, 2, 1), (0, 2, 0)]
    assert [_class_for(*e) for e in examples] == [gives for _, gives in SUPPORT_RULES]


# --- figures equal the JSON --------------------------------------------------------


@pytest.mark.parametrize("case", CASES)
def test_the_json_is_exactly_the_read_layer_structure(repo, details, case):
    runs = Runs(root=_runs_dir(repo))
    assert details[case] == runs.obligation(*case).model_dump(mode="json")


@pytest.mark.parametrize("run_id", LISTS)
def test_the_list_json_is_exactly_the_read_layer_structure(repo, listings, run_id):
    runs = Runs(root=_runs_dir(repo))
    assert listings[run_id] == runs.obligations(run_id).model_dump(mode="json")


@pytest.mark.parametrize("case", [PARTIAL, STRONG, INDETERMINATE])
def test_the_figures_equal_the_json(details, screens, case):
    detail = details[case]
    rating = detail["rating"]
    body = _steps(screens[case])[4]["body"]
    assert body["rating"] == rating["evidence_class"]
    assert body["counts"].startswith(
        f"{rating['covered_defects']} of {rating['enumerated_defects']} killed"
    )
    assert body["tier"] == rating["achieved_evidence_tier"]
    rows = _steps(screens[case])[3]["body"]["rows"]
    assert [(r["id"], r["state"], r["tier"]) for r in rows] == [
        (d["defect_id"], d["state"], d["tier"]) for d in detail["defects"]
    ]


@pytest.mark.parametrize("run_id", LISTS)
def test_the_list_figures_equal_the_json(listings, lists, run_id):
    for line, row in zip(
        listings[run_id]["obligations"], lists[run_id]["screen"]["rows"], strict=True
    ):
        assert row["id"] == line["id"]
        assert row["coverage"] == (line["coverage_status"] or "—")
        if line["enumerated_defects"]:
            assert row["killed"].startswith(
                f"{line['covered_defects']} of {line['enumerated_defects']}"
            )
        if (
            listings[run_id]["command"] == "check"
            and line["evidence_class"]
            and line["required_evidence"] == "code_and_tests"
        ):
            assert row["rating"]["label"] == line["evidence_class"]


@pytest.mark.parametrize("case", CASES)
def test_every_field_the_screen_reads_is_in_the_json(screens, details, case):
    def present(obj, parts):
        for part in parts:
            if isinstance(obj, list):
                obj = obj[int(part)]
            elif isinstance(obj, dict) and part in obj:
                obj = obj[part]
            else:
                return False
        return True

    missing = [p for p in screens[case]["accessed"] if not present(details[case], p.split("."))]
    assert not missing


# --- CLI text and routing ---------------------------------------------------------


def test_the_cli_text_shows_the_screens_words(repo, screens):
    text = " ".join(_cli(repo, "run", INDETERMINATE[0], "--obligation", INDETERMINATE[1]).split())
    assert not text.startswith("{")
    verdict = screens[INDETERMINATE]["screen"]["header"]["verdict"]
    assert f"{verdict['label'].upper()}: {verdict['text']}" in text
    for step in screens[INDETERMINATE]["screen"]["steps"]:
        assert f"{step['n']}. {step['title']}" in text
    assert "not judged: unanswered" in text
    assert "[open question, not resolved] oq-final-rounding" in text
    assert "Not confirmed. Nothing in this run has run the recommended test" in text
    scope = " ".join(_cli(repo, "run", SCOPE[0], "--obligation", SCOPE[1]).split())
    assert scope.count("Does not apply. No test is owed") == 3


def test_the_cli_lists_the_obligations(repo):
    text = _cli(repo, "run", OBLIGATION_RUN, "--obligation")
    assert text.startswith(f"run {OBLIGATION_RUN} (check): 4 obligations")
    assert "killed of listed: 0 of 2 · 1 unknown" in text


def test_the_app_routes_the_obligation_urls():
    app = (STATIC / "js" / "app.js").read_text()
    assert "route('/runs/:id/obligations', renderObligations" in app
    assert "route('/runs/:id/obligations/:oid', renderObligation" in app
