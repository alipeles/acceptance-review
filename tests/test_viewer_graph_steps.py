"""The Graph tab's hidden steps (#488): a button in each gap between two
columns unhides the steps that turned one column into the next.

Covers the Acceptance items of #488 that can be checked without a person:

- with every gap closed, the screen is the one #487 delivered;
- opening the claims-to-obligations gap on a run where linking merged two
  drafts shows both drafts, a line from each to the merged obligation, and the
  merge mark;
- opening and closing a gap does not move the columns to its left;
- each step column's nodes come from that step's saved output, through
  `GET /api/runs/<id>/graph`;
- a gap's open or closed state is in the URL, and a reload of it draws the
  same view;
- a `decompose` run offers the first two gaps only.

And the two decisions the issue left open, as decided in `graph-format.js`:
open-question judgment gets no column, and an obligation it added is marked
in the final column; between defects and tests only the pair judgement is
drawn, one node per pair judged to catch.

"The owner signs off against the mockup" is a person's judgement and is not
tested.
"""

from __future__ import annotations

import json
import subprocess
import threading
from pathlib import Path
from urllib.parse import quote

import pytest

from acceptance.viewer.server import make_server
from tests.test_viewer_graph_tab import (
    CHROME,
    FORMAT_JS,
    GRAPH_JS,
    HARNESS,
    _get,
    _graph,
    _node,
)
from tests.viewer_runs import (
    ABSORBED,
    ADDED,
    D466_RUN,
    FIXTURE_CHECK,
    GRAPH_ADDED_RUN,
    GRAPH_NO_DEFECT_RUN,
    GRAPH_NO_PAIRS_RUN,
    GRAPH_ONE_SURVIVOR_RUN,
    GRAPH_RUN,
    OBLIGATION_RUN,
    SURVIVOR,
    write_graph_states,
    write_stage_states,
)

CHECKS = [
    FIXTURE_CHECK,
    OBLIGATION_RUN,
    GRAPH_RUN,
    GRAPH_NO_DEFECT_RUN,
    GRAPH_NO_PAIRS_RUN,
    GRAPH_ONE_SURVIVOR_RUN,
    GRAPH_ADDED_RUN,
]
RUNS = [*CHECKS, D466_RUN]
GAPS = ["text-claims", "claims-obligations", "obligations-defects", "defects-tests"]
TOGGLED = ["text-claims", "claims-obligations", "defects-tests"]
BASE = ["task_text", "claim", "obligation", "defect", "test"]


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


@pytest.fixture(scope="module")
def graphs(server) -> dict[str, dict]:
    return {run_id: _graph(server, run_id) for run_id in RUNS}


@pytest.fixture(scope="module")
def closed(graphs) -> dict[str, dict]:
    return {run_id: _open(graph) for run_id, graph in graphs.items()}


@pytest.fixture(scope="module")
def opened(graphs) -> dict[str, dict]:
    """Every run with every gap it can open opened."""
    return {run_id: _open(graph, *TOGGLED) for run_id, graph in graphs.items()}


def _open(graph: dict, *gaps: str, pin: str | None = None, unfold: list[str] | str = "all") -> dict:
    """The Graph tab's formatting for `graph` with `gaps` open, run under Node.
    Every obligation's defects are unfolded unless `unfold` says otherwise."""
    result = subprocess.run(
        [_node(), str(HARNESS), str(FORMAT_JS)],
        input=json.dumps({"graph": graph, "pin": pin, "open": list(gaps), "unfold": unfold}),
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout)


def _positions(screen: dict, columns: set[str] | None = None) -> dict[str, tuple[int, int]]:
    return {
        n["id"]: (n["x"], n["y"])
        for n in screen["nodes"]
        if columns is None or n["column"] in columns
    }


# --- with every gap closed -----------------------------------------------------------


@pytest.mark.parametrize("run_id", RUNS)
def test_with_every_gap_closed_the_step_outputs_change_nothing_on_the_screen(
    graphs, closed, run_id
):
    # The closed screen drawn from the graph as returned, and from the same
    # graph with every step's output removed, are the same picture. Unit
    # classification's decisions stay: since #511 each task text box says its
    # decision whether or not the gap is open.
    steps = graphs[run_id]["steps"]
    bare = {
        **graphs[run_id],
        "steps": {k: (v if k == "task_text_to_claims" else None) for k, v in steps.items()},
    }
    without = _open(bare)["screen"]
    screen = closed[run_id]["screen"]
    for key in ("width", "height", "nodes", "edges"):
        assert screen[key] == without[key], key
    assert [(c["key"], c["x"], c["sub"]) for c in screen["columns"]] == [
        (c["key"], c["x"], c["sub"]) for c in without["columns"]
    ]
    assert [c["key"] for c in screen["columns"]] == BASE
    assert not any(n["kind"] == "step" for n in screen["nodes"])
    assert screen["open"] == []


@pytest.mark.parametrize("run_id", RUNS)
def test_a_gap_that_cannot_open_on_a_run_draws_the_closed_screen(graphs, closed, run_id):
    screen = _open(graphs[run_id], "nonsense", "obligations-defects")["screen"]
    assert _positions(screen) == _positions(closed[run_id]["screen"])
    assert screen["open"] == []


# --- the claims-to-obligations gap on a merge -----------------------------------------


def test_opening_claims_to_obligations_shows_both_drafts_their_lines_and_the_merge(graphs):
    screen = _open(graphs[GRAPH_RUN], "claims-obligations")["screen"]
    nodes = {n["id"]: n for n in screen["nodes"]}
    edges = {e["id"] for e in screen["edges"]}
    survivor, absorbed = "step:draft:equal-payments", f"step:draft:{ABSORBED}"
    merged = "step:linked:equal-payments"
    assert survivor in nodes and absorbed in nodes
    assert f"{survivor}>{merged}" in edges and f"{absorbed}>{merged}" in edges
    assert f"{merged}>obligation:equal-payments" in edges
    # The merge mark: its own look, and words on the node.
    assert nodes[merged]["tone"] == "merge"
    assert nodes[merged]["sub"] == "merged from 2 drafts"
    assert all(
        n["tone"] == "step" for i, n in nodes.items() if i.startswith("step:") and i != merged
    )
    # Each draft is joined to the claims it cites, and no claim skips past it.
    assert "claim:claim-01>" + absorbed in edges and "claim:claim-02>" + survivor in edges
    assert not any(e.startswith("claim:") and ">obligation:equal-payments" in e for e in edges)
    assert [c["key"] for c in screen["columns"]] == [
        "task_text",
        "claim",
        "step:draft",
        "step:linked",
        "obligation",
        "defect",
        "test",
    ]


# --- opening a gap moves nothing to its left ------------------------------------------


@pytest.mark.parametrize("run_id", RUNS)
@pytest.mark.parametrize("gap", TOGGLED)
def test_opening_and_closing_a_gap_does_not_move_the_columns_to_its_left(
    graphs, closed, run_id, gap
):
    before = closed[run_id]["screen"]
    after = _open(graphs[run_id], gap)["screen"]
    left = set(BASE[: GAPS.index(gap) + 1])
    assert _positions(after, left) == _positions(before, left)
    # The five columns never move up or down, whatever is open.
    ys = {i: y for i, (_x, y) in _positions(before).items()}
    assert {i: y for i, (_x, y) in _positions(after, set(BASE)).items()} == ys
    # Closing it again is the closed screen.
    again = _open(graphs[run_id])["screen"]
    assert _positions(again) == _positions(before)


def test_a_gap_already_open_does_not_move_when_a_gap_to_its_right_opens(graphs):
    first = _open(graphs[GRAPH_RUN], "text-claims")["screen"]
    both = _open(graphs[GRAPH_RUN], "text-claims", "claims-obligations")["screen"]
    left = {"task_text", "step:unit", "claim"}
    assert _positions(both, left) == _positions(first, left)


# --- each step column's nodes come from its step's saved output --------------------------


@pytest.mark.parametrize("run_id", RUNS)
def test_each_step_columns_nodes_are_that_steps_output_from_the_api(graphs, opened, run_id):
    graph, screen = graphs[run_id], opened[run_id]["screen"]
    steps = graph["steps"]
    drawn: dict[str, set[str]] = {}
    for n in screen["nodes"]:
        if n["kind"] == "step":
            drawn.setdefault(n["column"], set()).add(n["id"].split(":", 2)[2])
    units = steps["task_text_to_claims"]
    if units is not None:
        expected = {u["unit_id"] for u in units if u["decision"] != "background"}
        if any(u["decision"] == "background" for u in units):
            expected.add("background")
        assert drawn.get("step:unit", set()) == expected
    c2o = steps["claims_to_obligations"]
    if c2o is not None:
        assert drawn.get("step:draft", set()) == {d["id"] for d in c2o["drafts"]}
        assert drawn.get("step:linked", set()) == {o["id"] for o in c2o["linked"]}
    pairs = steps.get("defects_to_tests")
    if pairs is not None:
        expected = {f"{c['defect_id']}|{c['test_id']}" for c in pairs["catches"]}
        assert drawn.get("step:catch", set()) == expected
    else:
        assert "step:catch" not in drawn


@pytest.mark.parametrize("run_id", RUNS)
def test_every_field_the_opened_screen_reads_is_in_the_json(graphs, opened, run_id):
    def has(value, parts: list[str]) -> bool:
        if not parts:
            return True
        if isinstance(value, list):
            return any(has(item, parts) for item in value) or not value
        if isinstance(value, dict):
            return parts[0] in value and has(value[parts[0]], parts[1:])
        return value is None

    for path in opened[run_id]["accessed"]:
        assert has(graphs[run_id], path.split(".")), path


@pytest.mark.parametrize("run_id", RUNS)
def test_every_line_on_the_opened_screen_joins_two_drawn_nodes(opened, run_id):
    screen = opened[run_id]["screen"]
    ids = {n["id"] for n in screen["nodes"]}
    for e in screen["edges"]:
        assert e["source"] in ids and e["target"] in ids, e["id"]


# --- the state is in the URL ----------------------------------------------------------


def test_the_open_gaps_and_the_pin_are_in_the_url_and_a_reload_reads_them_back(graphs):
    pin = "step:linked:equal-payments"
    out = _open(graphs[GRAPH_RUN], "claims-obligations", "text-claims", pin=pin, unfold=[])
    assert out["url"] == (
        f"/runs/{GRAPH_RUN}/graph?open=text-claims,claims-obligations&pin={quote(pin, safe='')}"
    )
    assert out["reloaded"] == {
        "open": ["text-claims", "claims-obligations"],
        "pin": pin,
        "unfold": [],
        "hidden": False,
    }
    reloaded = _open(
        graphs[GRAPH_RUN], *out["reloaded"]["open"], pin=out["reloaded"]["pin"], unfold=[]
    )
    assert reloaded["screen"]["nodes"] == out["screen"]["nodes"]
    closed = _open(graphs[GRAPH_RUN], unfold=[])
    assert closed["url"] == f"/runs/{GRAPH_RUN}/graph"


def test_the_screen_writes_the_open_gaps_to_the_url_and_reads_them_on_load():
    source = GRAPH_JS.read_text()
    assert "openGaps(graph, query.get('open'))" in source
    assert (
        "history.replaceState(null, '', graphPath(graph.run_id, pin, open, unfold, hidden))"
        in source
    )


# --- what each run offers -------------------------------------------------------------


def test_a_decompose_run_offers_the_first_two_gaps_only(closed):
    gaps = closed[D466_RUN]["screen"]["gaps"]
    assert [(g["key"], g["offer"]) for g in gaps] == [
        ("text-claims", "toggle"),
        ("claims-obligations", "toggle"),
        ("obligations-defects", "none"),
        ("defects-tests", "none"),
    ]


def test_a_check_run_offers_every_gap_and_each_button_counts_its_columns(closed):
    gaps = closed[GRAPH_RUN]["screen"]["gaps"]
    assert [(g["key"], g["offer"], g["label"]) for g in gaps] == [
        ("text-claims", "toggle", "+ 1 step"),
        ("claims-obligations", "toggle", "+ 2 steps"),
        ("obligations-defects", "about", "1 step"),
        ("defects-tests", "toggle", "+ 1 step"),
    ]
    assert all(g["width"] >= 68 for g in gaps)


def test_a_run_that_saved_no_pair_output_says_so_on_the_button(closed):
    gap = closed[GRAPH_NO_PAIRS_RUN]["screen"]["gaps"][3]
    assert (gap["offer"], gap["label"]) == ("missing", "not saved")


def test_the_gap_with_nothing_to_unhide_says_so_in_the_panel_and_dims_nothing(graphs):
    out = _open(graphs[GRAPH_RUN], pin="gap:obligations-defects")
    screen = out["screen"]
    assert screen["pin"] == "gap:obligations-defects"
    assert "nothing to unhide" in screen["detail"]["body"]
    assert screen["detail"]["link"]["href"].endswith("/stages/defect%20enumeration")
    assert not any(n["dim"] for n in screen["nodes"])
    assert not any(n["kind"] == "step" for n in screen["nodes"])


# --- hover, pin and the coloured path carry through -------------------------------------


def test_the_amber_path_runs_unbroken_through_every_opened_step(opened):
    screen = opened[GRAPH_ONE_SURVIVOR_RUN]["screen"]
    assert any(n["kind"] == "step" for n in screen["nodes"])
    edges = screen["edges"]
    path, at = set(), {f"defect:{SURVIVOR}"}
    while at:
        into = [e for e in edges if e["target"] in at]
        path |= {e["id"] for e in into}
        at = {e["source"] for e in into}
    reached = {e.split(">")[0] for e in path}
    assert any(n.startswith("task_text:") for n in reached)
    assert any(n.startswith("step:unit:") for n in reached)
    assert any(n.startswith("step:draft:") for n in reached)
    assert any(n.startswith("step:linked:") for n in reached)
    assert {e["id"] for e in edges if e["tone"] == "weak"} == path


def test_pinning_through_opened_steps_lights_the_whole_line(graphs):
    screen = _open(graphs[GRAPH_RUN], *TOGGLED, pin="obligation:equal-payments")["screen"]
    lit = {n["id"] for n in screen["nodes"] if not n["dim"]}
    for node in (
        "step:linked:equal-payments",
        "step:draft:equal-payments",
        f"step:draft:{ABSORBED}",
        "claim:claim-01",
        "claim:claim-02",
    ):
        assert node in lit
    assert any(n.startswith("step:unit:") for n in lit)
    assert any(n.startswith("task_text:") for n in lit)
    assert any(n.startswith("step:catch:equal-payments/") for n in lit)


# --- decision 1: open-question judgment ---------------------------------------------------


def test_an_obligation_open_question_judgment_added_is_marked_while_its_gap_is_open(graphs, closed):
    obligation = f"obligation:{ADDED}"
    out = _open(graphs[GRAPH_ADDED_RUN], "claims-obligations")
    node = next(n for n in out["screen"]["nodes"] if n["id"] == obligation)
    assert node["added"] is True
    assert node["sub"].startswith("added by open questions · ")
    # No draft stands behind it, so its claim joins it directly.
    edges = {e["id"] for e in out["screen"]["edges"]}
    assert f"claim:claim-03>{obligation}" in edges
    assert not any(e.endswith(f">{obligation}") and e.startswith("step:") for e in edges)
    meta = {m["k"]: m["v"] for m in out["details"][obligation]["meta"]}
    assert meta["Added by"].startswith("open-question judgment")
    # Closed, nothing marks it.
    shut = next(n for n in closed[GRAPH_ADDED_RUN]["screen"]["nodes"] if n["id"] == obligation)
    assert "added" not in shut
    assert "Added by" not in {
        m["k"] for m in closed[GRAPH_ADDED_RUN]["details"][obligation]["meta"]
    }


# --- decision 2: defects to tests ---------------------------------------------------------


def test_defects_to_tests_draws_one_column_with_a_node_per_pair_judged_to_catch(graphs):
    graph = graphs[FIXTURE_CHECK]
    screen = _open(graph, "defects-tests")["screen"]
    assert [c["key"] for c in screen["columns"]] == [*BASE[:4], "step:catch", "test"]
    catches = graph["steps"]["defects_to_tests"]["catches"]
    assert catches
    edges = {e["id"] for e in screen["edges"]}
    for c in catches:
        node = f"step:catch:{c['defect_id']}|{c['test_id']}"
        assert f"defect:{c['defect_id']}>{node}" in edges
        assert f"{node}>test:{c['test_id']}" in edges
    # No defect is joined straight to a test while the step is shown.
    assert not any(e.startswith("defect:") and ">test:" in e for e in edges)
    head = next(c for c in screen["columns"] if c["key"] == "step:catch")
    pairs = graph["steps"]["defects_to_tests"]
    assert head["sub"] == f"{pairs['judged']} pairs judged, {pairs['catching']} catch"
    assert "Test discovery and the sandboxed test runs are not drawn" in head["note"]


# --- headings and click-through -----------------------------------------------------------


@pytest.mark.parametrize("run_id", RUNS)
def test_each_step_heading_and_step_node_link_opens_a_screen(server, opened, run_id):
    screen = opened[run_id]["screen"]
    for col in screen["columns"]:
        if not col.get("step"):
            continue
        assert col["link"] == f"/runs/{run_id}/stages/{quote(col['stage'])}"
        status, _ = _get(server, "/api" + col["link"])
        assert status == 200, col["link"]
    for node_id, d in opened[run_id]["details"].items():
        assert d and d["title"] and d["link"], node_id
        href = d["link"]["href"]
        assert href.startswith(f"/runs/{run_id}/")
        status, _ = _get(server, "/api" + href)
        assert status == 200, href


@pytest.mark.parametrize("run_id", RUNS)
def test_every_step_node_can_be_read_with_the_keyboard(opened, run_id):
    for node in opened[run_id]["screen"]["nodes"]:
        if node["kind"] == "step":
            assert node["aria"].startswith("step output, ")


def test_the_edge_ids_on_the_opened_screen_are_unique(opened):
    for run_id, out in opened.items():
        ids = [e["id"] for e in out["screen"]["edges"]]
        assert len(ids) == len(set(ids)), run_id


# --- the screen drawn in a browser ------------------------------------------------------------


@pytest.mark.parametrize(
    ("run_id", "gaps"),
    [(GRAPH_RUN, ["claims-obligations"]), (GRAPH_RUN, TOGGLED), (D466_RUN, ["text-claims"])],
)
def test_an_opened_view_reloads_from_its_url_in_a_browser(server, graphs, tmp_path, run_id, gaps):
    """Load the opened view's URL in headless Chrome and count what it drew."""
    if CHROME is None:
        pytest.skip("no Chrome installed")
    out = _open(graphs[run_id], *gaps)
    host, port = server
    page = subprocess.run(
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
            f"http://{host}:{port}{out['url']}",
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if "<html" not in page.stdout:
        pytest.skip(f"Chrome could not start here: {page.stderr[-300:]}")
    dom = page.stdout
    assert "Uncaught" not in page.stderr
    assert dom.count("data-node=") == len(out["screen"]["nodes"])
    # Open gaps and unfolded boxes of defects are both disclosures.
    assert dom.count('aria-expanded="true"') == len(out["screen"]["open"]) + len(
        out["screen"]["unfold"]
    )
    assert dom.count("data-step-link=") == sum(1 for c in out["screen"]["columns"] if c.get("step"))
