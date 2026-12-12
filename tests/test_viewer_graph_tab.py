"""The Graph tab (#487): one run drawn from task text to tests, with shortfalls
coloured against supported obligations.

Covers the Acceptance items of #487, and of the comment that added the three
grouped test nodes, that can be checked without a person:

- every node and line comes from `GET /api/runs/<id>/graph`, and the screen
  computes positions and nothing else;
- loading the same run twice gives the same positions;
- the four obligation statuses can be told apart with colour removed;
- for a run with one obligation that has a surviving defect, the amber path
  from that defect to the task text is unbroken and no other line is amber;
- the detail panel is fixed to the bottom of the window;
- every node can be reached and read with the keyboard;
- each click-through link opens the screen it names, for its node;
- the Tests heading counts the tests found and those catching a defect, and
  the groups and the joined tests add up to the number found;
- a set-aside test's name and reason can be read from the panel;
- a decompose run draws three columns and says the other two do not apply.

"The owner signs off against the mockup" is a person's judgement and is not
tested. The formatting is the browser's own module, `graph-format.js`, run
under Node by `tests/viewer_graph_format_harness.mjs`. Where Chrome is
installed, the screen is also drawn in headless Chrome and must draw every node
with no page error. The runs are written into a temporary store by
`tests/viewer_runs.py`.
"""

from __future__ import annotations

import http.client
import json
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path
from urllib.parse import quote, unquote

import pytest

from acceptance.call_subjects import SubjectKind, subjects_of
from acceptance.defects.pair_mapping import JEV_STAGE
from acceptance.runs import read_calls
from acceptance.runs_graph import (
    LABEL_LENGTH,
    GraphEdge,
    GraphNode,
    GraphNodeKind,
    GraphSteps,
    GraphTests,
    ObligationStatus,
    RunGraph,
    UnitDecisionView,
    short_label,
)
from acceptance.viewer.server import make_server
from tests.viewer_runs import (
    ASIDE_REASON,
    ASIDE_TEST,
    D466_RUN,
    FIXTURE_CHECK,
    GRAPH_NO_DEFECT_RUN,
    GRAPH_NO_PAIRS_RUN,
    GRAPH_ONE_SURVIVOR_RUN,
    GRAPH_RUN,
    OBLIGATION_RUN,
    SURVIVOR,
    write_graph_states,
    write_stage_states,
)

REPO = Path(__file__).resolve().parents[1]
STATIC = REPO / "src" / "acceptance" / "viewer" / "static"
FORMAT_JS = STATIC / "js" / "screens" / "graph-format.js"
GRAPH_JS = STATIC / "js" / "screens" / "graph.js"
GRAPH_CSS = STATIC / "graph.css"
HARNESS = Path(__file__).resolve().parent / "viewer_graph_format_harness.mjs"

CHECKS = [
    FIXTURE_CHECK,
    OBLIGATION_RUN,
    GRAPH_RUN,
    GRAPH_NO_DEFECT_RUN,
    GRAPH_NO_PAIRS_RUN,
    GRAPH_ONE_SURVIVOR_RUN,
]
RUNS = [*CHECKS, D466_RUN]
PAIR_STAGE = "defect-to-test pair mapping"


@pytest.fixture(scope="module")
def repo(tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("repo")
    runs = root / ".acceptance" / "runs"
    write_stage_states(runs)
    write_graph_states(runs)
    return root


@pytest.fixture(scope="module")
def server(repo):
    server = make_server(port=0, repo=repo)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address[:2]
    server.shutdown()
    server.server_close()


def _get(address, path: str) -> tuple[int, bytes]:
    conn = http.client.HTTPConnection(*address, timeout=10)
    conn.request("GET", path)
    response = conn.getresponse()
    body = response.read()
    conn.close()
    return response.status, body


def _graph(address, run_id: str) -> dict:
    status, body = _get(address, f"/api/runs/{run_id}/graph")
    assert status == 200
    return json.loads(body)


def _node() -> str:
    node = shutil.which("node")
    if node is None:
        if os.environ.get("CI"):
            pytest.fail("CI must run the Graph-tab formatting tests; no `node` on PATH")
        pytest.skip("no `node` on PATH")
    return node


def _harness(graph: dict, pin: str | None = None, unfold: list[str] | str = "all") -> dict:
    """The Graph tab's formatting for `graph`, run under Node. Every obligation's
    defects are unfolded unless `unfold` says otherwise; tests/test_viewer_graph_fold.py
    covers the folded view."""
    out = subprocess.run(
        [_node(), str(HARNESS), str(FORMAT_JS)],
        input=json.dumps({"graph": graph, "pin": pin, "unfold": unfold}),
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(out.stdout)


@pytest.fixture(scope="module")
def graphs(server) -> dict[str, dict]:
    return {run_id: _graph(server, run_id) for run_id in RUNS}


@pytest.fixture(scope="module")
def drawn(graphs) -> dict[str, dict]:
    return {run_id: _harness(graph) for run_id, graph in graphs.items()}


def _edge_id(e: dict) -> str:
    return f"{e['source']}>{e['target']}"


def _groups(graph: dict) -> set[str]:
    tests = graph["tests"]
    return {f"group:{g['kind']}" for g in tests["groups"] if g["tests"]} if tests else set()


# --- everything drawn comes from the API --------------------------------------------


@pytest.mark.parametrize("run_id", RUNS)
def test_every_node_and_line_comes_from_the_graph_the_api_returns(graphs, drawn, run_id):
    graph, screen = graphs[run_id], drawn[run_id]["screen"]
    # Unfolded, each obligation's box of defects stays above them as a heading.
    drawn_ids = {n["id"] for n in screen["nodes"] if n["kind"] != "fold"}
    assert drawn_ids == {n["id"] for n in graph["nodes"]} | _groups(graph)
    assert {e["id"] for e in screen["edges"]} == {_edge_id(e) for e in graph["edges"]}
    for node in screen["nodes"]:
        if node["kind"] not in ("group", "fold"):
            source = next(n for n in graph["nodes"] if n["id"] == node["id"])
            assert node["label"] == source["label"]


@pytest.mark.parametrize("run_id", RUNS)
def test_every_field_the_screen_reads_is_in_the_json(graphs, drawn, run_id):
    def has(value, parts: list[str]) -> bool:
        if not parts:
            return True
        if isinstance(value, list):
            return any(has(item, parts) for item in value) or not value
        if isinstance(value, dict):
            return parts[0] in value and has(value[parts[0]], parts[1:])
        return value is None

    graph = graphs[run_id]
    for path in drawn[run_id]["accessed"]:
        assert has(graph, path.split(".")), path


def test_the_screen_computes_positions_and_decides_no_status():
    source = FORMAT_JS.read_text()
    # It reads the stored statuses and never the fields they were read from.
    for stored in ("coverage_status", "evidence_class", "required_evidence", "kills"):
        assert f".{stored}" not in source
    for dom in ("document", "window", "fetch("):
        assert dom not in source.replace("no DOM", "")


@pytest.mark.parametrize("run_id", [GRAPH_RUN, D466_RUN])
def test_loading_the_same_run_twice_gives_the_same_positions(server, run_id):
    first, second = (_harness(_graph(server, run_id))["screen"] for _ in range(2))
    assert [(n["id"], n["x"], n["y"]) for n in first["nodes"]] == [
        (n["id"], n["x"], n["y"]) for n in second["nodes"]
    ]
    assert [(e["id"], e["d"]) for e in first["edges"]] == [
        (e["id"], e["d"]) for e in second["edges"]
    ]


def test_columns_are_fixed_and_no_two_nodes_overlap(drawn):
    screen = drawn[GRAPH_RUN]["screen"]
    assert [c["key"] for c in screen["columns"]] == [
        "task_text",
        "claim",
        "obligation",
        "defect",
        "test",
    ]
    xs = {c["key"]: c["x"] for c in screen["columns"]}
    seen = set()
    for node in screen["nodes"]:
        assert node["x"] == xs[node["column"]]
        assert (node["x"], node["y"]) not in seen
        seen.add((node["x"], node["y"]))
    # Room for #488's button between each two columns.
    assert len(screen["gaps"]) == 4
    assert all(g["width"] >= 64 for g in screen["gaps"])


# --- statuses, and the colour back to the task text -------------------------------


def _rule(css: str, selector: str) -> str:
    match = re.search(re.escape(selector) + r"[^{]*\{([^}]*)\}", css)
    assert match, selector
    return match.group(1)


def test_each_obligation_status_can_be_told_apart_with_colour_removed(drawn):
    css = GRAPH_CSS.read_text()
    cues = {}
    for tone in ("plain", "weak", "missing", "undecided"):
        rule = _rule(css, f".graph-node.tone-{tone}")
        border = re.search(r"border:\s*(\d+)px\s+(solid|dashed|dotted)", rule)
        assert border, tone
        cues[tone] = (border.group(1), border.group(2), "gradient" in rule)
    assert len(set(cues.values())) == 4, cues
    # The undecided look is never amber or red.
    undecided = _rule(css, ".graph-node.tone-undecided")
    assert "#B7791F" not in undecided and "#C0392B" not in undecided
    # And each status is also said in words on the node.
    words = {}
    for node in drawn[GRAPH_RUN]["screen"]["nodes"]:
        if node["kind"] == "obligation":
            words.setdefault(node["tone"], set()).add(node["sub"])
    assert words == {
        "weak": {"weak evidence"},
        "undecided": {"needs a person or undecided"},
        "plain": {"supported"},
    }


def test_a_not_addressed_obligation_is_red_and_says_so():
    # A run with three shortfalls citing one claim, built from the read
    # layer's own model so its shape is the API's.
    def node(kind: GraphNodeKind, ref: str, status=None) -> GraphNode:
        return GraphNode(
            id=f"{kind.value}:{ref}",
            kind=kind,
            ref=ref,
            label=ref,
            text=ref,
            stage="s",
            line=1,
            status=status,
        )

    def edge(source: str, target: str) -> GraphEdge:
        return GraphEdge(source=source, target=target, field="f", stage="s")

    graph = RunGraph(
        run_id="r",
        command="check",
        status="completed",
        nodes=[
            node(GraphNodeKind.TASK_TEXT, "u"),
            node(GraphNodeKind.CLAIM, "c"),
            node(GraphNodeKind.OBLIGATION, "a", ObligationStatus.NOT_ADDRESSED),
            node(GraphNodeKind.OBLIGATION, "b", ObligationStatus.WEAK_EVIDENCE),
            node(GraphNodeKind.OBLIGATION, "q", ObligationStatus.NEEDS_PERSON),
        ],
        edges=[
            edge("task_text:u", "claim:c"),
            edge("claim:c", "obligation:a"),
            edge("claim:c", "obligation:b"),
            edge("claim:c", "obligation:q"),
        ],
        tests=GraphTests(),
    ).model_dump(mode="json")
    screen = _harness(graph)["screen"]
    tones = {e["id"]: e["tone"] for e in screen["edges"]}
    # Where two colours meet on one line, red wins over amber and amber over dashed.
    assert tones["task_text:u>claim:c"] == "missing"
    assert tones["claim:c>obligation:a"] == "missing"
    assert tones["claim:c>obligation:b"] == "weak"
    assert tones["claim:c>obligation:q"] == "undecided"
    a = next(n for n in screen["nodes"] if n["id"] == "obligation:a")
    assert (a["tone"], a["sub"]) == ("missing", "not addressed")


def _panel_strings(d: dict) -> list[str]:
    """Every piece of text the bottom panel shows for one detail."""
    out = [d["title"], d["body"] or ""]
    out += [str(m["v"]) for m in d.get("meta", [])]
    out += [s for t in d["tests"] for s in (t["name"], t.get("reason") or "")]
    return out


def test_the_bottom_panel_shows_each_long_text_whole_and_never_a_shortened_label():
    # #513: a task sentence, a claim, two defects and a unit-classification
    # reason, each longer than a box's label, built from the read layer's own
    # model so the boxes' labels are cut exactly as the API cuts them.
    sentence = (
        "The invoice total must equal the sum of its line items after every discount and tax."
    )
    claim = "The total shown on an invoice equals the sum of its line items, discounts and taxes."
    defects = {
        "total/drops-discount": "The total ignores a line item's discount, so it comes out too high.",
        "total/double-tax": "The total adds tax to each line item and again to the whole invoice.",
    }
    reason = "This sentence states a requirement on the invoice total, so a claim is taken from it."
    for text in [sentence, claim, *defects.values(), reason]:
        assert len(text) > LABEL_LENGTH and short_label(text).endswith("…")

    def node(kind: GraphNodeKind, ref: str, text: str) -> GraphNode:
        return GraphNode(
            id=f"{kind.value}:{ref}",
            kind=kind,
            ref=ref,
            label=short_label(text),
            text=text,
            stage="s",
            line=1,
        )

    def edge(source: str, target: str, field: str = "f") -> GraphEdge:
        return GraphEdge(source=source, target=target, field=field, stage="s")

    graph = RunGraph(
        run_id="r",
        command="check",
        status="completed",
        nodes=[
            node(GraphNodeKind.TASK_TEXT, "unit-01", sentence),
            node(GraphNodeKind.CLAIM, "claim-01", claim),
            GraphNode(
                id="obligation:total",
                kind=GraphNodeKind.OBLIGATION,
                ref="total",
                label="total",
                text="The invoice total is right.",
                stage="s",
            ),
            *(node(GraphNodeKind.DEFECT, ref, text) for ref, text in defects.items()),
        ],
        edges=[
            edge("task_text:unit-01", "claim:claim-01", "Claim.unit_id"),
            edge("claim:claim-01", "obligation:total"),
            *(edge("obligation:total", f"defect:{ref}") for ref in defects),
        ],
        steps=GraphSteps(
            task_text_to_claims=[
                UnitDecisionView(
                    unit_id="unit-01",
                    node_id="task_text:unit-01",
                    decision="requirement",
                    reason=reason,
                    decided=True,
                    line=1,
                )
            ]
        ),
        tests=GraphTests(),
    ).model_dump(mode="json")

    def details(unfold) -> dict[str, dict]:
        out = subprocess.run(
            [_node(), str(HARNESS), str(FORMAT_JS)],
            input=json.dumps(
                {"graph": graph, "pin": None, "open": ["text-claims"], "unfold": unfold}
            ),
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(out.stdout)["details"]

    folded, unfolded = details([]), details("all")
    for d in [*folded.values(), *unfolded.values()]:
        for s in _panel_strings(d):
            assert "…" not in s, (d["id"], s)

    def shown(d: dict) -> str:
        return "\n".join(_panel_strings(d))

    assert sentence in shown(unfolded["task_text:unit-01"])
    assert claim in shown(unfolded["claim:claim-01"])
    assert reason in shown(unfolded["step:unit:unit-01"])
    for ref, text in defects.items():
        assert text in shown(unfolded[f"defect:{ref}"])
        # Folded, the obligation's box lists each defect with its whole text.
        assert text in shown(folded["fold:total"])


def test_one_surviving_defect_has_an_unbroken_amber_path_and_no_other_line_is_amber(graphs, drawn):
    graph, screen = graphs[GRAPH_ONE_SURVIVOR_RUN], drawn[GRAPH_ONE_SURVIVOR_RUN]["screen"]
    survivors = [n for n in graph["nodes"] if n["kind"] == "defect" and n["status"] == "survives"]
    assert [n["ref"] for n in survivors] == [SURVIVOR]
    # Walk from the defect back to the task text along the API's edges.
    path, at = set(), {f"defect:{SURVIVOR}"}
    while at:
        into = [e for e in graph["edges"] if e["target"] in at]
        path |= {_edge_id(e) for e in into}
        at = {e["source"] for e in into}
    reached = {e.split(">")[0] for e in path}
    assert any(n.startswith("task_text:") for n in reached)
    amber = {e["id"] for e in screen["edges"] if e["tone"] == "weak"}
    assert amber == path
    assert {e["tone"] for e in screen["edges"]} == {"weak", "plain"}
    survivor = next(n for n in screen["nodes"] if n["id"] == f"defect:{SURVIVOR}")
    assert (survivor["tone"], survivor["sub"]) == ("weak", "survives, no test catches it")


# --- pinning, the panel, the keyboard ---------------------------------------------


def test_pinning_a_node_dims_everything_not_upstream_or_downstream(graphs):
    pinned = _harness(graphs[GRAPH_ONE_SURVIVOR_RUN], "obligation:equal-payments")["screen"]
    lit = {n["id"] for n in pinned["nodes"] if not n["dim"]}
    assert lit == {
        "task_text:unit-02",
        "claim:claim-02",
        "obligation:equal-payments",
        "defect:equal-payments/wrong-amount",
        "defect:equal-payments/wrong-count",
        "test:test_loan.py::test_returns_a_payment_for_each_month",
    }
    assert pinned["pin"] == "obligation:equal-payments"
    assert pinned["detail"]["title"] == "equal-payments"
    dim = {e["id"] for e in pinned["edges"] if e["dim"]}
    assert (
        "defect:one-per-month/wrong-count>test:test_loan.py::test_returns_a_payment_for_each_month"
        in dim
    )
    # A pin on an id that is not drawn is no pin.
    assert _harness(graphs[GRAPH_RUN], "obligation:nothing")["screen"]["pin"] is None


def test_the_detail_panel_is_fixed_to_the_bottom_of_the_window():
    css = GRAPH_CSS.read_text()
    panel = _rule(css, ".graph-panel ")
    assert "position: fixed" in panel and "bottom: 0" in panel
    height = int(re.search(r"height:\s*(\d+)px", panel).group(1))
    room = int(re.search(r"padding-bottom:\s*(\d+)px", _rule(css, ".graph-screen ")).group(1))
    assert room > height
    assert "'aria-live': 'polite'" in GRAPH_JS.read_text()


@pytest.mark.parametrize("run_id", RUNS)
def test_every_node_can_be_reached_and_read_with_the_keyboard(drawn, run_id):
    source = GRAPH_JS.read_text()
    # Each node is a button: Tab reaches it, focus shows it in the panel, and
    # Enter or Space pins it.
    assert "h('button', {" in source and "type: 'button'" in source
    assert "onfocus: () => { hover = n.id; showPanel(); }" in source
    assert "'aria-label': n.aria" in source
    for node in drawn[run_id]["screen"]["nodes"]:
        assert node["aria"].startswith(
            (
                "task text: ",
                "claim: ",
                "obligation: ",
                "defect: ",
                "defects, folded: ",
                "defects, unfolded: ",
                "test: ",
                "tests, grouped: ",
            )
        )
        d = drawn[run_id]["details"][node["id"]]
        assert d and d["title"] and d["link"]


# --- click-through ---------------------------------------------------------------


def _judging(repo: Path, run_id: str, number: int) -> dict:
    call = read_calls(repo / ".acceptance" / "runs" / run_id)[number - 1]
    assert call["stage"] == JEV_STAGE or (call["stage"] == PAIR_STAGE and "controls" in call)
    return call


@pytest.mark.parametrize("run_id", RUNS)
def test_each_click_through_link_opens_the_screen_it_names_for_its_node(
    repo, server, graphs, drawn, run_id
):
    graph = graphs[run_id]
    byid = {n["id"]: n for n in graph["nodes"]}
    for node_id, d in drawn[run_id]["details"].items():
        href = d["link"]["href"]
        assert href.startswith(f"/runs/{run_id}/")
        status, _ = _get(server, "/api" + href)
        assert status == 200, href
        status, page = _get(server, href)
        assert status == 200 and b'id="screen"' in page
        rest = href[len(f"/runs/{run_id}/") :]
        node = byid.get(node_id)
        if node_id.startswith("group:"):
            group = next(g for g in graph["tests"]["groups"] if f"group:{g['kind']}" == node_id)
            assert rest == f"stages/{quote(group['stage'])}"
        elif node_id.startswith("fold:"):
            # A box of defects links to their obligation, or, with none saved,
            # to the step that listed them.
            key = node_id[len("fold:") :]
            expected = (
                f"stages/{quote('defect enumeration')}"
                if key == "~unsaved"
                else (f"obligations/{quote(key, safe='')}")
            )
            assert rest == expected
        elif node_id.startswith("gap:"):
            # The gap with nothing to unhide (#488) links to its one step.
            assert rest == f"stages/{quote('defect enumeration')}"
        elif node["kind"] == "obligation":
            assert rest == f"obligations/{quote(node['ref'], safe='')}"
        elif node["kind"] in ("task_text", "claim"):
            assert rest == f"stages/{quote(node['stage'])}"
        elif rest.startswith("calls/"):
            call = _judging(repo, run_id, int(rest.split("/")[1]))
            subjects = subjects_of(call)
            assert node["ref"] in subjects.ids(
                SubjectKind.DEFECT if node["kind"] == "defect" else SubjectKind.TEST
            )
        else:
            # No model call names the pair: the step that judged it instead.
            assert not node["calls"]
            assert unquote(rest).startswith("stages/")


def test_defects_and_tests_link_to_the_call_that_judged_their_pair(drawn):
    details = drawn[FIXTURE_CHECK]["details"]
    test = details["test:test_loan.py::test_returns_a_payment_for_each_month"]
    assert test["link"]["href"].startswith(f"/runs/{FIXTURE_CHECK}/calls/")
    assert "judged this pair" in test["link"]["text"]
    caught = details["defect:equal-payments/wrong-count"]
    assert caught["link"]["href"].startswith(f"/runs/{FIXTURE_CHECK}/calls/")


# --- tests that catch no defect ----------------------------------------------------


@pytest.mark.parametrize("run_id", CHECKS)
def test_the_tests_heading_counts_found_and_catching_and_the_groups_add_up(graphs, drawn, run_id):
    tests = graphs[run_id]["tests"]
    head = next(c for c in drawn[run_id]["screen"]["columns"] if c["key"] == "test")
    assert head["sub"] == f"{tests['found']} found, {tests['joined']} catch a defect"
    assert tests["joined"] + sum(len(g["tests"]) for g in tests["groups"]) == tests["found"]
    groups = [n for n in drawn[run_id]["screen"]["nodes"] if n["kind"] == "group"]
    assert {n["id"] for n in groups} == _groups(graphs[run_id])
    for n in groups:
        assert not any(
            n["id"] in (e["source"], e["target"]) for e in drawn[run_id]["screen"]["edges"]
        )
        count = int(n["label"].split()[0])
        group = next(g for g in tests["groups"] if f"group:{g['kind']}" == n["id"])
        assert count == len(group["tests"])
        assert n["tone"] == ("plain" if group["kind"] == "judged_catches_none" else "undecided")


def test_a_set_aside_tests_name_and_reason_can_be_read_from_the_panel(drawn):
    d = drawn[GRAPH_RUN]["details"]["group:set_aside"]
    names = {t["name"]: t["reason"] for t in d["tests"]}
    name = ASIDE_TEST.split("::")[1]
    assert name in names and ASIDE_REASON in names[name]


def test_a_test_never_paired_says_its_cause_is_the_whole_runs(drawn):
    d = drawn[GRAPH_NO_DEFECT_RUN]["details"]["group:never_judged"]
    assert d["tests"]
    assert all("(true of the whole run)" in t["reason"] for t in d["tests"])


# --- a decompose run ----------------------------------------------------------------


def test_a_decompose_run_draws_three_columns_and_says_the_other_two_do_not_apply(drawn):
    screen = drawn[D466_RUN]["screen"]
    assert screen["kind"] == "decompose"
    applies = {c["key"]: c["applies"] for c in screen["columns"]}
    assert applies == {
        "task_text": True,
        "claim": True,
        "obligation": True,
        "defect": False,
        "test": False,
    }
    for c in screen["columns"]:
        if not c["applies"]:
            assert c["note"].startswith("Does not apply: a decompose run")
    assert {n["column"] for n in screen["nodes"]} == {"task_text", "claim", "obligation"}
    assert {e["tone"] for e in screen["edges"]} == {"plain"}


# --- routing ------------------------------------------------------------------------


def test_the_graph_tab_has_its_own_url_beside_the_timeline():
    app = (STATIC / "js" / "app.js").read_text()
    assert "route('/runs/:id/graph', renderGraph," in app
    tabs = (STATIC / "js" / "tabs.js").read_text()
    assert "tab('pipeline', 'Pipeline'), tab('graph', 'Graph'), tab('report', 'Report')" in tabs
    assert "graph.css" in (STATIC / "index.html").read_text()


# --- the screen drawn in a browser ----------------------------------------------------

CHROME = (
    shutil.which("google-chrome")
    or shutil.which("chromium")
    or next(
        (
            p
            for p in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",)
            if Path(p).exists()
        ),
        None,
    )
)


@pytest.mark.parametrize("run_id", [GRAPH_RUN, D466_RUN])
def test_the_screen_draws_every_node_in_a_browser_with_no_page_error(
    server, graphs, drawn, tmp_path, run_id
):
    """Load the page in headless Chrome and read the DOM it drew.

    The suite otherwise tests only the formatting functions, which is how the
    Run screen once shipped unable to draw (docs/DEFERRED.md). Chrome is not on
    CI, so this runs where it is installed and is skipped elsewhere.
    """
    if CHROME is None:
        pytest.skip("no Chrome installed")
    host, port = server
    out = subprocess.run(
        [
            CHROME,
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            f"--user-data-dir={tmp_path / 'profile'}",
            "--virtual-time-budget=5000",
            "--enable-logging=stderr",
            "--v=0",
            "--dump-dom",
            f"http://{host}:{port}/runs/{run_id}/graph",
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if "<html" not in out.stdout:
        pytest.skip(f"Chrome could not start here: {out.stderr[-300:]}")
    dom = out.stdout
    assert "could not be drawn" not in dom
    assert "Uncaught" not in out.stderr
    # The bare URL draws every obligation folded.
    folded = _harness(graphs[run_id], unfold=[])["screen"]
    assert dom.count("data-node=") == len(folded["nodes"])
    assert 'data-panel=""' in dom
