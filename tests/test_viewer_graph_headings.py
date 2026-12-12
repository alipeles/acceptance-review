"""The Graph tab's task text boxes say their heading and unit classification's
decision, and mark what came from Context (#511).

Covers the Acceptance items of #511:

- each box in the Task text column shows its heading and the decision;
- a box for a sentence under Context is visibly marked;
- a claim built from a Context sentence carries the same mark;
- background sentences can be hidden or shown.

The formatting is the browser's own module, `graph-format.js`, run under Node by
`tests/viewer_graph_format_harness.mjs`. Most tests draw a small graph built
here, because no fixture run has a Context heading; the last ones draw #466's
fixture run through `GET /api/runs/<id>/graph`, which has background pieces.
"""

from __future__ import annotations

import json
import subprocess
import threading
from pathlib import Path

import pytest

from acceptance.runs_graph import (
    GraphEdge,
    GraphNode,
    GraphNodeKind,
    GraphSteps,
    RunGraph,
    UnitDecisionView,
)
from acceptance.viewer.server import make_server
from tests.test_viewer_graph_tab import FORMAT_JS, GRAPH_CSS, GRAPH_JS, HARNESS, _graph, _node
from tests.viewer_runs import D466_RUN, write_graph_states, write_stage_states

UNIT = "unit classification"
RUN_ID = "511-headings"

# (unit id, heading, line, decision, decided, the claim built from it or None)
UNITS = [
    ("unit-01", "Task", 3, "feeds", True, "claim-01"),
    ("unit-02", "Task", 4, "unsure", True, "claim-02"),
    ("unit-03", "Context", 7, "feeds", True, "claim-03"),
    ("unit-04", "Context", 8, "background", True, None),
    ("unit-05", "Scope exclusions", 11, "feeds", False, "claim-04"),
]
# Obligation each claim is cited by.
CITES = {"claim-01": "ob-a", "claim-02": "ob-b", "claim-03": "ob-a", "claim-04": "ob-b"}


def _headings_graph() -> dict:
    nodes: list[GraphNode] = []
    edges: list[GraphEdge] = []
    for unit, heading, line, _, _, claim in UNITS:
        text = f"Sentence on line {line}."
        nodes.append(
            GraphNode(
                id=f"task_text:{unit}",
                kind=GraphNodeKind.TASK_TEXT,
                ref=unit,
                label=text,
                text=text,
                stage=UNIT,
                line=line,
                heading=heading,
            )
        )
        if claim:
            nodes.append(
                GraphNode(
                    id=f"claim:{claim}",
                    kind=GraphNodeKind.CLAIM,
                    ref=claim,
                    label=text,
                    text=text,
                    stage=UNIT,
                    line=line,
                )
            )
            edges.append(
                GraphEdge(
                    source=f"task_text:{unit}",
                    target=f"claim:{claim}",
                    field="Claim.unit_id",
                    stage=UNIT,
                )
            )
    for ob in sorted(set(CITES.values())):
        nodes.append(
            GraphNode(
                id=f"obligation:{ob}",
                kind=GraphNodeKind.OBLIGATION,
                ref=ob,
                label=ob,
                text=f"Obligation {ob}.",
                stage="obligation linking",
            )
        )
    for claim, ob in CITES.items():
        edges.append(
            GraphEdge(
                source=f"claim:{claim}",
                target=f"obligation:{ob}",
                field="Obligation.claims",
                stage="synthesis",
            )
        )
    steps = GraphSteps(
        task_text_to_claims=[
            UnitDecisionView(
                unit_id=unit,
                node_id=f"task_text:{unit}",
                decision=decision,
                reason=f"Reason for {unit}.",
                decided=decided,
                heading=heading,
                line=line,
            )
            for unit, heading, line, decision, decided, _ in UNITS
        ]
    )
    graph = RunGraph(
        run_id=RUN_ID,
        command="decompose",
        status="completed",
        nodes=nodes,
        edges=edges,
        steps=steps,
    )
    return graph.model_dump(mode="json")


def _draw(
    graph: dict,
    *gaps: str,
    pin: str | None = None,
    hidden: bool = False,
) -> dict:
    result = subprocess.run(
        [_node(), str(HARNESS), str(FORMAT_JS)],
        input=json.dumps(
            {"graph": graph, "pin": pin, "open": list(gaps), "unfold": [], "hidden": hidden}
        ),
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout)


def _nodes(out: dict, kind: str | None = None) -> dict[str, dict]:
    return {n["id"]: n for n in out["screen"]["nodes"] if kind is None or n["kind"] == kind}


def _head(out: dict, key: str) -> dict:
    return next(c for c in out["screen"]["columns"] if c["key"] == key)


@pytest.fixture(scope="module")
def graph() -> dict:
    return _headings_graph()


# --- the heading and the decision on each box ----------------------------------------


def test_each_task_text_box_says_its_decision_and_its_heading(graph):
    boxes = _nodes(_draw(graph), "task_text")
    assert {i: n["sub"] for i, n in boxes.items()} == {
        "task_text:unit-01": "feeds a claim · Task · line 3",
        "task_text:unit-02": "unsure · Task · line 4",
        "task_text:unit-03": "feeds a claim · Context · line 7",
        "task_text:unit-04": "background · Context · line 8",
        "task_text:unit-05": "feeds, by default · Scope exclusions · line 11",
    }
    # A screen reader hears the same words.
    for n in boxes.values():
        assert n["sub"] in n["aria"]


# --- the Context mark ----------------------------------------------------------------


def test_a_box_under_context_is_marked_and_no_other_is(graph):
    boxes = _nodes(_draw(graph), "task_text")
    marked = {i for i, n in boxes.items() if n.get("context")}
    assert marked == {"task_text:unit-03", "task_text:unit-04"}


def test_a_claim_built_from_a_context_sentence_carries_the_same_mark(graph):
    out = _draw(graph)
    claims = _nodes(out, "claim")
    assert {i for i, n in claims.items() if n.get("context")} == {"claim:claim-03"}
    assert claims["claim:claim-03"]["sub"] == "from Context · claim-03 · line 7"
    assert claims["claim:claim-01"]["sub"] == "claim-01 · line 3"
    assert "from Context" in claims["claim:claim-03"]["aria"]
    # The mark stops at the claim: an obligation is not marked.
    assert not any(n.get("context") for n in _nodes(out, "obligation").values())
    # The legend explains the mark only when something carries it.
    assert out["screen"]["context"] is True
    plain = {**graph, "nodes": [n for n in graph["nodes"] if n.get("heading") != "Context"]}
    assert _draw(plain)["screen"]["context"] is False


def test_the_claim_panel_says_which_heading_it_was_built_under(graph):
    details = _draw(graph)["details"]
    meta = {m["k"]: m["v"] for m in details["claim:claim-03"]["meta"]}
    assert meta["Under"] == "“Context”: built from a sentence in the task’s Context section"
    meta = {m["k"]: m["v"] for m in details["claim:claim-01"]["meta"]}
    assert meta["Under"] == "“Task”"


def test_with_the_unit_step_open_its_context_decisions_carry_the_mark(graph):
    steps = _nodes(_draw(graph, "text-claims"), "step")
    assert steps["step:unit:unit-03"].get("context") is True
    assert steps["step:unit:unit-03"]["sub"].startswith("Context · ")
    assert not steps["step:unit:unit-01"].get("context")


def test_a_sub_heading_inside_context_is_not_marked(graph):
    # The saved heading is the nearest one, with no level, so `### Measured`
    # under `## Context` cannot be told from a top-level section. Not marked.
    renamed = json.loads(json.dumps(graph).replace('"Context"', '"Measured"'))
    assert not any(n.get("context") for n in _draw(renamed)["screen"]["nodes"])


# --- hiding and showing the background -----------------------------------------------


def test_background_is_shown_by_default_and_the_heading_offers_to_hide_it(graph):
    out = _draw(graph)
    assert "task_text:unit-04" in _nodes(out)
    toggle = _head(out, "task_text")["background"]
    assert toggle == {
        "hidden": False,
        "label": "hide 1 background piece",
        "aria": (
            "Hide the 1 background piece unit classification read as background; "
            "no claim was taken from them"
        ),
    }
    assert out["screen"]["hidden"] is False
    assert "background=" not in out["url"]


def test_hiding_background_removes_its_boxes_and_keeps_the_rest(graph):
    shown = _draw(graph)
    out = _draw(graph, hidden=True)
    boxes = _nodes(out, "task_text")
    assert set(boxes) == {
        "task_text:unit-01",
        "task_text:unit-02",
        "task_text:unit-03",
        "task_text:unit-05",
    }
    # Everything else is still drawn, with the same lines.
    others = {i for i in _nodes(shown) if not i.startswith("task_text:")}
    assert others <= set(_nodes(out))
    assert {e["id"] for e in out["screen"]["edges"]} == {e["id"] for e in shown["screen"]["edges"]}
    # The heading still counts every piece, and offers to show them again.
    head = _head(out, "task_text")
    assert head["sub"] == _head(shown, "task_text")["sub"] == "5 pieces, 4 feed claims"
    assert head["background"]["label"] == "show 1 background piece"
    assert head["background"]["hidden"] is True


def test_hidden_background_is_in_the_url_and_a_reload_reads_it_back(graph):
    out = _draw(graph, hidden=True)
    assert out["url"] == f"/runs/{RUN_ID}/graph?background=hidden"
    assert out["reloaded"]["hidden"] is True
    again = _draw(graph, hidden=out["reloaded"]["hidden"])
    assert again["screen"]["nodes"] == out["screen"]["nodes"]


def test_hiding_background_lets_go_of_a_pin_on_it_and_drops_its_step_node(graph):
    out = _draw(graph, pin="task_text:unit-04", hidden=True)
    assert out["screen"]["pin"] is None
    opened = _nodes(_draw(graph, "text-claims", hidden=True), "step")
    assert "step:unit:background" not in opened
    assert "step:unit:background" in _nodes(_draw(graph, "text-claims"), "step")


def test_a_run_with_no_background_offers_no_toggle(graph):
    units = graph["steps"]["task_text_to_claims"]
    feeds = [{**u, "decision": "feeds"} for u in units]
    out = _draw({**graph, "steps": {**graph["steps"], "task_text_to_claims": feeds}})
    assert _head(out, "task_text")["background"] is None


# --- a real run through the API ------------------------------------------------------


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    root: Path = tmp_path_factory.mktemp("repo")
    runs = root / ".acceptance" / "runs"
    write_stage_states(runs)
    write_graph_states(runs)
    server = make_server(port=0, repo=root)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address[:2]
    server.shutdown()
    server.server_close()


def test_a_saved_run_says_each_decision_on_its_boxes_and_can_hide_its_background(server):
    graph = _graph(server, D466_RUN)
    decisions = {u["node_id"]: u for u in graph["steps"]["task_text_to_claims"]}
    background = {i for i, u in decisions.items() if u["decision"] == "background"}
    assert background
    out = _draw(graph)
    for i, n in _nodes(out, "task_text").items():
        assert decisions[i]["heading"] in n["sub"]
    for i in background:
        assert _nodes(out)[i]["sub"].startswith("background · ")
    # Every field the formatting read exists in the API's graph.
    assert "steps.task_text_to_claims" in out["accessed"]
    hidden = _draw(graph, hidden=True)
    assert not background & set(_nodes(hidden))
    assert len(_nodes(hidden, "task_text")) == len(_nodes(out, "task_text")) - len(background)


# --- the screen's wiring -------------------------------------------------------------


def test_the_screen_draws_the_mark_and_the_toggle_and_keeps_it_in_the_url():
    source = GRAPH_JS.read_text()
    assert "${n.context ? ' is-context' : ''}" in source
    assert "backgroundHidden(query.get('background'))" in source
    assert "history.replaceState(null, '', graphPath(graph.run_id, pin, open, unfold, hidden))" in (
        source
    )
    assert "heads(view, onGap, onBackground)" in source
    assert "'data-background'" in source
    assert "legend(view.kind === 'check', open.length > 0, view.context)" in source
    css = GRAPH_CSS.read_text()
    assert ".graph-node.is-context" in css
    assert ".graph-swatch.is-context" in css
