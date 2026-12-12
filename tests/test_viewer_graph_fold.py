"""The Graph tab's Defects column, folded: each obligation's defects start as
one box reading "[n] defects", and clicking the box unfolds them in place.

Covers, one test or more each:

- every defect has exactly one drawn obligation in the read layer, except in
  the fixture run that saved no obligations, whose defects fold under one
  extra box, "[n] defects, obligation not saved";
- everything starts folded, and an obligation with a single defect shows it
  directly;
- the box carries the worst status of its defects, so a surviving defect
  still shows amber;
- the box's lines to tests are its defects' lines, one per test;
- unfolding draws the defects in place, under the box, and moves no other
  column; folding again gives back the folded screen;
- the unfolded obligations are in the URL beside `?open=` and `?pin=`, and a
  reload reads them back;
- pinning a defect or a test whose defects are folded unfolds its obligation;
- the screen wires the click, the URL and the pin to all of the above.
"""

from __future__ import annotations

import copy
import json
import subprocess
import threading
from collections import defaultdict
from pathlib import Path

import pytest

from acceptance.viewer.server import make_server
from tests.test_viewer_graph_tab import (
    CHROME,
    FORMAT_JS,
    GRAPH_JS,
    HARNESS,
    _graph,
    _node,
)
from tests.viewer_runs import (
    CHECK_RUN,
    FIXTURE_CHECK,
    GRAPH_ADDED_RUN,
    GRAPH_NO_DEFECT_RUN,
    GRAPH_NO_PAIRS_RUN,
    GRAPH_ONE_SURVIVOR_RUN,
    GRAPH_RUN,
    OBLIGATION_RUN,
    write_graph_states,
    write_stage_states,
)

RUNS = [
    FIXTURE_CHECK,
    OBLIGATION_RUN,
    GRAPH_RUN,
    GRAPH_NO_DEFECT_RUN,
    GRAPH_NO_PAIRS_RUN,
    GRAPH_ONE_SURVIVOR_RUN,
    GRAPH_ADDED_RUN,
]
OTHER_COLUMNS = {"task_text", "claim", "obligation", "test"}


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    root = tmp_path_factory.mktemp("repo")
    runs = root / ".acceptance" / "runs"
    write_stage_states(runs)
    write_graph_states(runs)
    server = make_server(port=0, repo=root)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address[:2]
    server.shutdown()
    server.server_close()


@pytest.fixture(scope="module")
def graphs(server) -> dict[str, dict]:
    return {run_id: _graph(server, run_id) for run_id in [*RUNS, CHECK_RUN]}


def _draw(graph: dict, *, pin: str | None = None, unfold=(), gaps=()) -> dict:
    """The Graph tab's formatting for `graph`, run under Node."""
    result = subprocess.run(
        [_node(), str(HARNESS), str(FORMAT_JS)],
        input=json.dumps(
            {
                "graph": graph,
                "pin": pin,
                "open": list(gaps),
                "unfold": unfold if isinstance(unfold, str) else list(unfold),
            }
        ),
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout)


def _owners(graph: dict) -> dict[str, list[str]]:
    """Each defect's drawn obligations, read off the graph's lines."""
    kinds = {n["id"]: n["kind"] for n in graph["nodes"]}
    owners: dict[str, list[str]] = {n["id"]: [] for n in graph["nodes"] if n["kind"] == "defect"}
    for e in graph["edges"]:
        if kinds.get(e["source"]) == "obligation" and kinds.get(e["target"]) == "defect":
            owners[e["target"]].append(e["source"])
    return owners


def _groups(graph: dict) -> dict[str, list[dict]]:
    """Each obligation's defect nodes, keyed by obligation ref."""
    by_id = {n["id"]: n for n in graph["nodes"]}
    groups: dict[str, list[dict]] = defaultdict(list)
    for defect, owners in _owners(graph).items():
        key = by_id[owners[0]]["ref"] if owners else "~unsaved"
        groups[key].append(by_id[defect])
    return groups


def _ids(screen: dict, kind: str | None = None) -> set[str]:
    return {n["id"] for n in screen["nodes"] if kind is None or n["kind"] == kind}


# --- the read layer: one obligation per defect ------------------------------------------


@pytest.mark.parametrize("run_id", RUNS)
def test_every_defect_has_exactly_one_drawn_obligation(graphs, run_id):
    for defect, owners in _owners(graphs[run_id]).items():
        assert len(owners) == 1, (defect, owners)


def test_the_run_that_saved_no_obligations_folds_its_defects_under_one_extra_box(graphs):
    # Only this fixture run hits the case; it saved defect enumeration and no
    # obligations, so no defect has a drawn obligation.
    graph = graphs[CHECK_RUN]
    owners = _owners(graph)
    assert owners and all(not o for o in owners.values())
    screen = _draw(graph)["screen"]
    assert _ids(screen, "defect") == set()
    (box,) = [n for n in screen["nodes"] if n["kind"] == "fold"]
    assert box["id"] == "fold:~unsaved"
    assert box["label"] == f"{len(owners)} defects, obligation not saved"
    unfolded = _draw(graph, unfold=["~unsaved"])["screen"]
    assert _ids(unfolded, "defect") == set(owners)


# --- folded by default ----------------------------------------------------------------


@pytest.mark.parametrize("run_id", RUNS)
def test_everything_starts_folded_into_one_box_per_obligation(graphs, run_id):
    graph = graphs[run_id]
    screen = _draw(graph)["screen"]
    groups = _groups(graph)
    boxes = {n["id"]: n for n in screen["nodes"] if n["kind"] == "fold"}
    assert set(boxes) == {f"fold:{key}" for key, ds in groups.items() if len(ds) > 1}
    for key, defects in groups.items():
        if len(defects) > 1:
            assert boxes[f"fold:{key}"]["label"] == f"{len(defects)} defects"
            assert not {d["id"] for d in defects} & _ids(screen)
            assert f"obligation:{key}>fold:{key}" in {e["id"] for e in screen["edges"]}
    assert screen["unfold"] == []


def test_an_obligation_with_a_single_defect_shows_it_directly(graphs):
    graph = copy.deepcopy(graphs[FIXTURE_CHECK])
    dropped = "defect:equal-payments/wrong-count"
    graph["nodes"] = [n for n in graph["nodes"] if n["id"] != dropped]
    graph["edges"] = [e for e in graph["edges"] if dropped not in (e["source"], e["target"])]
    screen = _draw(graph)["screen"]
    assert "defect:equal-payments/wrong-amount" in _ids(screen, "defect")
    assert "fold:equal-payments" not in _ids(screen)
    assert "fold:one-per-month" in _ids(screen)


# --- the box's status and lines ---------------------------------------------------------------


@pytest.mark.parametrize("run_id", RUNS)
def test_a_box_carries_the_worst_status_of_its_defects(graphs, run_id):
    graph = graphs[run_id]
    tone_of = {"survives": "weak", "not_judged": "undecided", "caught": "plain"}
    rank = ["caught", "not_judged", "survives"]
    screen = _draw(graph)["screen"]
    boxes = {n["id"]: n for n in screen["nodes"] if n["kind"] == "fold"}
    for key, defects in _groups(graph).items():
        if len(defects) > 1:
            worst = max((d["status"] for d in defects), key=rank.index)
            assert boxes[f"fold:{key}"]["tone"] == tone_of[worst], key


def test_a_box_with_a_surviving_defect_shows_amber_and_its_line_in_is_amber(graphs):
    screen = _draw(graphs[GRAPH_ONE_SURVIVOR_RUN])["screen"]
    box = next(n for n in screen["nodes"] if n["id"] == "fold:equal-payments")
    assert box["tone"] == "weak"
    tones = {e["id"]: e["tone"] for e in screen["edges"]}
    assert tones["obligation:equal-payments>fold:equal-payments"] == "weak"
    assert next(n for n in screen["nodes"] if n["id"] == "fold:one-per-month")["tone"] == "plain"


def test_a_box_of_unjudged_and_caught_defects_is_dashed(graphs):
    graph = copy.deepcopy(graphs[FIXTURE_CHECK])
    for n in graph["nodes"]:
        if n["id"] == "defect:equal-payments/wrong-amount":
            n["status"] = "not_judged"
    screen = _draw(graph)["screen"]
    assert (
        next(n for n in screen["nodes"] if n["id"] == "fold:equal-payments")["tone"] == "undecided"
    )


@pytest.mark.parametrize("run_id", RUNS)
def test_a_boxs_lines_to_tests_are_its_defects_lines_one_per_test(graphs, run_id):
    graph = graphs[run_id]
    screen = _draw(graph)["screen"]
    edges = [e["id"] for e in screen["edges"]]
    assert len(edges) == len(set(edges))
    for key, defects in _groups(graph).items():
        if len(defects) < 2:
            continue
        ids = {d["id"] for d in defects}
        tests = {
            e["target"]
            for e in graph["edges"]
            if e["source"] in ids and e["target"].startswith("test:")
        }
        drawn = {e["target"] for e in screen["edges"] if e["source"] == f"fold:{key}"}
        assert drawn - {f"fold:{key}"} == tests | set(), key
        assert not any(e["source"] in ids or e["target"] in ids for e in screen["edges"])


@pytest.mark.parametrize("run_id", RUNS)
def test_every_line_on_the_folded_screen_joins_two_drawn_nodes(graphs, run_id):
    for gaps in ((), ("defects-tests",), ("text-claims", "claims-obligations", "defects-tests")):
        screen = _draw(graphs[run_id], gaps=gaps)["screen"]
        ids = _ids(screen)
        for e in screen["edges"]:
            assert e["source"] in ids and e["target"] in ids, (gaps, e["id"])


def test_with_the_pair_step_open_a_box_leads_to_its_defects_catches(graphs):
    screen = _draw(graphs[FIXTURE_CHECK], gaps=["defects-tests"])["screen"]
    catches = [e for e in screen["edges"] if e["target"].startswith("step:catch:")]
    assert catches and all(e["source"].startswith("fold:") for e in catches)


# --- unfolding in place -------------------------------------------------------------------


@pytest.mark.parametrize("run_id", RUNS)
def test_unfolding_draws_the_defects_under_their_box_and_moves_no_other_column(graphs, run_id):
    graph = graphs[run_id]
    folded = _draw(graph)["screen"]
    for key, defects in _groups(graph).items():
        if len(defects) < 2:
            continue
        out = _draw(graph, unfold=[key])
        screen = out["screen"]
        assert screen["unfold"] == [key]
        box = next(n for n in screen["nodes"] if n["id"] == f"fold:{key}")
        assert box["open"] is True and box["aria"].startswith("defects, unfolded: ")
        drawn = [n for n in screen["nodes"] if n["id"] in {d["id"] for d in defects}]
        assert len(drawn) == len(defects)
        # In place: the defects sit just under their box, one after another.
        assert all(n["x"] == box["x"] for n in drawn)
        assert min(n["y"] for n in drawn) > box["y"]
        column = sorted(
            (n for n in screen["nodes"] if n["column"] == "defect"), key=lambda n: n["y"]
        )
        at = [n["id"] for n in column].index(box["id"])
        assert {n["id"] for n in column[at + 1 : at + 1 + len(defects)]} == {
            d["id"] for d in defects
        }
        # No other column moves.
        before = {
            n["id"]: (n["x"], n["y"]) for n in folded["nodes"] if n["column"] in OTHER_COLUMNS
        }
        after = {n["id"]: (n["x"], n["y"]) for n in screen["nodes"] if n["column"] in OTHER_COLUMNS}
        assert after == before
        # The unfolded defects keep their own lines; the box keeps none.
        assert not any(
            e["source"] == box["id"] or e["target"] == box["id"] for e in screen["edges"]
        )
        # Folding again gives back the folded screen.
        assert _draw(graph, unfold=[])["screen"]["nodes"] == folded["nodes"]


def test_a_box_names_its_defects_in_the_panel_and_links_to_its_obligation(graphs):
    out = _draw(graphs[FIXTURE_CHECK])
    d = out["details"]["fold:equal-payments"]
    assert d["title"] == "2 defects"
    assert {t["id"] for t in d["tests"]} == {
        "equal-payments/wrong-amount",
        "equal-payments/wrong-count",
    }
    assert d["link"]["href"] == f"/runs/{FIXTURE_CHECK}/obligations/equal-payments"
    assert "Click the box to show them here." in d["body"]


# --- the URL --------------------------------------------------------------------------------


def test_the_unfolded_obligations_are_in_the_url_and_a_reload_reads_them_back(graphs):
    graph = graphs[FIXTURE_CHECK]
    out = _draw(
        graph,
        unfold=["one-per-month", "equal-payments", "no-such-obligation"],
        gaps=["defects-tests"],
    )
    # In the graph's order, and only obligations the run has.
    assert (
        out["url"]
        == f"/runs/{FIXTURE_CHECK}/graph?open=defects-tests&unfold=equal-payments,one-per-month"
    )
    assert out["reloaded"] == {
        "open": ["defects-tests"],
        "pin": None,
        "unfold": ["equal-payments", "one-per-month"],
        "hidden": False,
    }
    again = _draw(graph, unfold=out["reloaded"]["unfold"], gaps=out["reloaded"]["open"])
    assert again["screen"]["nodes"] == out["screen"]["nodes"]
    assert _draw(graph)["url"] == f"/runs/{FIXTURE_CHECK}/graph"


# --- pinning unfolds --------------------------------------------------------------------------


def test_pinning_a_folded_defect_unfolds_its_obligation(graphs):
    pin = "defect:equal-payments/wrong-count"
    out = _draw(graphs[FIXTURE_CHECK], pin=pin)
    screen = out["screen"]
    assert screen["pin"] == pin
    assert screen["unfold"] == ["equal-payments"]
    assert pin in _ids(screen)
    assert "defect:one-per-month/wrong-count" not in _ids(screen)
    assert out["url"].endswith(
        f"unfold=equal-payments&pin={pin.replace(':', '%3A').replace('/', '%2F')}"
    )


def test_pinning_a_test_unfolds_the_obligations_of_the_defects_it_catches(graphs):
    graph = graphs[FIXTURE_CHECK]
    test = next(n["id"] for n in graph["nodes"] if n["kind"] == "test")
    caught = {
        e["source"]
        for e in graph["edges"]
        if e["target"] == test and e["source"].startswith("defect:")
    }
    assert caught
    screen = _draw(graph, pin=test)["screen"]
    assert caught <= _ids(screen)
    lit = {n["id"] for n in screen["nodes"] if not n["dim"]}
    assert caught <= lit


# --- the screen's wiring ------------------------------------------------------------------


def test_the_screen_toggles_a_box_on_click_and_keeps_the_unfolded_set_in_the_url():
    source = GRAPH_JS.read_text()
    assert "unfoldKeys(graph, query.get('unfold'))" in source
    assert (
        "onclick: () => (n.kind === 'fold' ? toggleFold(n) : setPin(pin === n.id ? null : n.id))"
        in source
    )
    assert "graphPath(graph.run_id, pin, open, unfold, hidden)" in source
    # Every drawing of the screen carries the unfolded set.
    assert "format(graph, pin, open)" not in source
    # A pin that unfolds an obligation draws the graph afresh.
    assert "const wanted = format(graph, pin, open, unfold, hidden).unfold;" in source
    assert "'aria-expanded': String(n.open)" in source


def test_the_unsaved_box_says_which_run_hits_it():
    source = FORMAT_JS.read_text()
    assert "Only the fixture run a41c09e77d2b5f10" in source
    assert "no real run does" in source


# --- in a browser ------------------------------------------------------------------------------


def _chrome(server, tmp_path: Path, url: str) -> str:
    if CHROME is None:
        pytest.skip("no Chrome installed")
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
            f"http://{host}:{port}{url}",
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if "<html" not in page.stdout:
        pytest.skip(f"Chrome could not start here: {page.stderr[-300:]}")
    assert "Uncaught" not in page.stderr
    return page.stdout


def test_a_folded_view_and_a_pinned_defect_load_in_a_browser(server, graphs, tmp_path):
    folded = _draw(graphs[FIXTURE_CHECK])
    dom = _chrome(server, tmp_path, folded["url"])
    assert dom.count("data-node=") == len(folded["screen"]["nodes"])
    assert dom.count('data-fold="') == 2 and 'aria-expanded="true"' not in dom

    pin = "defect:equal-payments/wrong-count"
    pinned = _draw(graphs[FIXTURE_CHECK], pin=pin)
    dom = _chrome(server, tmp_path, f"/runs/{FIXTURE_CHECK}/graph?pin={pin}")
    assert dom.count("data-node=") == len(pinned["screen"]["nodes"])
    assert f'data-node="{pin}"' in dom
    assert dom.count('aria-expanded="true"') == 1
