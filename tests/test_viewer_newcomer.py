"""The viewer for someone who has never seen it (#465).

Every screen is drawn whole, by the browser's own modules, under Node
(`tests/viewer_dom_harness.mjs`), reading a real viewer over run records built
by `tests/viewer_runs.py`. Over the drawn screens this checks:

- with no runs, the Runs screen is the first-run page: three lines on how to
  make a run, and no table;
- every term #465 lists (live, replayed, spent, evidence cost, wall time, each
  evidence tier, each rating, each verdict) is marked wherever it appears, and
  explained under the screen in the words of the one shared table, `terms.js`;
- every table row, tab and link can be reached with the keyboard;
- no state is carried by colour alone.

The contrast check is `tests/test_viewer_contrast.py`.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, get_args
from urllib.parse import parse_qs, unquote, urlsplit

import pytest

from acceptance.evidence_tier import EvidenceTier
from acceptance.review_state import CompletionVerdict, EvidenceClassification
from acceptance.runs import Runs, tier_name
from acceptance.viewer.api import ApiContext, NotFound, Unreadable, dispatch
from tests.viewer_runs import (
    CHECK_RUN,
    COMPARE_RUN,
    FINAL,
    GRAPH_RUN,
    OBLIGATION_RUN,
    POSITIVE_RUN,
    REPORT_RUN,
    write_call_states,
    write_compare_states,
    write_graph_states,
    write_report_states,
)

REPO = Path(__file__).resolve().parents[1]
JS = REPO / "src" / "acceptance" / "viewer" / "static" / "js"
HARNESS = Path(__file__).resolve().parent / "viewer_dom_harness.mjs"
TERMS_HARNESS = Path(__file__).resolve().parent / "viewer_terms_harness.mjs"

FIXTURE_CHECK = "20261209-fixture-check"

SCREENS = {
    "runs": "/runs",
    "runs filtered": "/runs?filter=check",
    "pipeline": f"/runs/{FIXTURE_CHECK}/pipeline",
    "pipeline at scale": f"/runs/{CHECK_RUN}/pipeline",
    "report": f"/runs/{REPORT_RUN}/report",
    "report, positive": f"/runs/{POSITIVE_RUN}/report",
    "graph": f"/runs/{GRAPH_RUN}/graph",
    "stage": f"/runs/{FIXTURE_CHECK}/stages/defect%20enumeration",
    "call": f"/runs/{FIXTURE_CHECK}/calls/1",
    "obligations": f"/runs/{OBLIGATION_RUN}/obligations",
    "obligation": f"/runs/{OBLIGATION_RUN}/obligations/{FINAL}",
    "compare choices": f"/runs/{COMPARE_RUN}/compare",
    "compare": f"/runs/{COMPARE_RUN}/compare/{FIXTURE_CHECK}",
    "terms": "/terms",
}


def _node() -> str:
    node = shutil.which("node")
    if node is None:
        if os.environ.get("CI"):
            pytest.fail("CI must run the viewer tests; no `node` on PATH")
        pytest.skip("no `node` on PATH")
    return node


def _answer(path: str, context: ApiContext) -> dict[str, Any]:
    """What the viewer's server would answer for `path`, as status and body."""
    parts = urlsplit(path)
    query = {name: values[-1] for name, values in parse_qs(parts.query).items()}
    try:
        return {"status": 200, "body": dispatch(unquote(parts.path), context, query)}
    except NotFound as exc:
        return {"status": 404, "body": {"error": "not found", "detail": str(exc)}}
    except Unreadable as exc:
        return {"status": 422, "body": {"error": "unreadable run", "detail": str(exc)}}


def _draw(repo: Path, paths: list[str]) -> dict[str, Any]:
    """Each screen at `paths`, drawn by the harness, its reads answered here."""
    context = ApiContext(repo=repo, runs=Runs(root=repo / ".acceptance" / "runs"))
    process = subprocess.Popen(
        [_node(), str(HARNESS), str(JS)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert process.stdin is not None and process.stdout is not None
    try:
        process.stdin.write(json.dumps({"paths": paths}) + "\n")
        process.stdin.flush()
        for line in process.stdout:
            if line.startswith("FETCH "):
                answer = _answer(line[len("FETCH ") :].rstrip("\n"), context)
                process.stdin.write(json.dumps(answer) + "\n")
                process.stdin.flush()
            elif line.startswith("DONE "):
                return json.loads(line[len("DONE ") :])
        raise AssertionError(f"the harness ended without drawing: {process.stderr.read()}")
    finally:
        process.kill()
        process.wait(timeout=10)


@pytest.fixture(scope="module")
def drawn(tmp_path_factory) -> dict[str, Any]:
    repo = tmp_path_factory.mktemp("repo")
    root = repo / ".acceptance" / "runs"
    write_call_states(root, tmp_path_factory.mktemp("transcripts"))
    write_report_states(root)
    write_compare_states(root)
    # The graph runs are written beside their own copy of the obligation runs,
    # then moved in.
    graphs = write_graph_states(tmp_path_factory.mktemp("graph-runs"))
    shutil.copytree(graphs / GRAPH_RUN, root / GRAPH_RUN)
    trees = _draw(repo, list(SCREENS.values()))
    return {name: trees[path] for name, path in SCREENS.items()}


@pytest.fixture(scope="module")
def terms() -> dict[str, dict[str, str]]:
    out = subprocess.run(
        [_node(), str(TERMS_HARNESS), str(JS / "terms.js")],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


# --- walking a drawn tree -----------------------------------------------------


def _walk(node: dict[str, Any], ancestors: tuple[dict[str, Any], ...] = ()):
    yield node, ancestors
    for child in node.get("children", []):
        yield from _walk(child, (*ancestors, node))


def _elements(tree):
    for node, ancestors in _walk(tree):
        if "tag" in node:
            yield node, ancestors


def _classes(node) -> list[str]:
    return node.get("attrs", {}).get("class", "").split()


def _text(node) -> str:
    """Visible text: explanations in hover tips left out."""
    if "text" in node:
        return node["text"]
    if "term-tip" in _classes(node):
        return ""
    return "".join(_text(c) for c in node.get("children", []))


def _in_tip_or_panel(ancestors) -> bool:
    """Inside an explanation itself, or inside a menu option, which can hold
    nothing but text (the Stage screen's filter of live and replayed calls;
    the same words are marked in the table it filters)."""
    return any(
        "term-tip" in _classes(a)
        or "data-terms-here" in a.get("attrs", {})
        or a.get("tag") in ("option", "select")
        for a in ancestors
    )


# --- every screen draws -------------------------------------------------------


def test_every_screen_draws_without_error(drawn):
    failed = {name: tree["error"] for name, tree in drawn.items() if "error" in tree}
    assert failed == {}


# --- the first-run page -------------------------------------------------------


@pytest.fixture(scope="module")
def first_run(tmp_path_factory):
    repo = tmp_path_factory.mktemp("empty-repo")
    return _draw(repo, ["/runs"])["/runs"]


def test_with_no_runs_the_viewer_shows_the_first_run_page_and_no_table(first_run):
    assert "error" not in first_run, first_run.get("error")
    roles = {n["attrs"].get("role") for n, _ in _elements(first_run)}
    classes = {c for n, _ in _elements(first_run) for c in _classes(n)}
    assert "table" not in roles and "row" not in roles
    assert not classes & {"table-frame", "table-row", "filters", "legend", "terms-here"}
    pages = [n for n, _ in _elements(first_run) if "data-first-run" in n["attrs"]]
    assert len(pages) == 1
    lines = [n for n in pages[0]["children"] if n.get("tag") == "p"]
    assert len(lines) == 3
    said = " ".join(_text(line) for line in lines)
    assert "acceptance decompose" in said and "acceptance check" in said


def test_with_runs_the_runs_screen_is_not_the_first_run_page(drawn):
    assert not any("data-first-run" in n["attrs"] for n, _ in _elements(drawn["runs"]))


def test_the_runs_screen_shows_the_space_run_records_take(drawn):
    shown = [n for n, _ in _elements(drawn["runs"]) if "data-disk" in n["attrs"]]
    assert len(shown) == 1
    assert re.search(r"\d+(\.\d)? (B|KB|MB|GB)", _text(shown[0]))
    assert "acceptance runs prune" in _text(shown[0])


# --- terms --------------------------------------------------------------------


def test_the_shared_table_explains_every_tier_rating_and_verdict(terms):
    tiers = {tier_name(t) for t in EvidenceTier}
    verdicts = {v.value for v in CompletionVerdict}
    ratings = set(get_args(EvidenceClassification))
    calls = {"live", "replayed", "spent", "evidence_cost", "wall_time"}
    assert tiers | verdicts | ratings | calls <= set(terms)
    by_group = {}
    for key, entry in terms.items():
        by_group.setdefault(entry["group"], set()).add(key)
    assert by_group["tier"] == tiers
    assert by_group["verdict"] == verdicts
    assert by_group["rating"] == ratings


def test_every_explanation_is_one_sentence(terms):
    for key, entry in terms.items():
        text = entry["text"]
        assert text.endswith("."), key
        # One sentence: no full stop followed by a new sentence inside it.
        assert not re.search(r"[.!?]\s+[A-Z]", text[:-1]), key


def _term_for_text(text: str, terms) -> str | None:
    """The term a piece of visible text is, exactly, or None."""
    words = text.strip().lower()
    for key, entry in terms.items():
        if words == entry["label"].lower():
            return key
    return None


def test_every_term_is_marked_wherever_it_appears(drawn, terms):
    unmarked = []
    for name, tree in drawn.items():
        if name == "terms":
            continue
        for node, ancestors in _walk(tree):
            if "text" not in node or _in_tip_or_panel(ancestors):
                continue
            key = _term_for_text(node["text"], terms)
            if key is None:
                continue
            marks = [a["attrs"].get("data-term") for a in ancestors if "tag" in a]
            if key not in marks:
                unmarked.append((name, node["text"]))
    assert unmarked == []


def test_each_screen_explains_the_terms_it_marks_from_the_shared_table(drawn, terms):
    seen = set()
    for name, tree in drawn.items():
        if name == "terms":
            continue
        marked = []
        for node, ancestors in _elements(tree):
            key = node["attrs"].get("data-term")
            if key and not _in_tip_or_panel(ancestors) and key not in marked:
                marked.append(key)
                tip = [c for c in node["children"] if "term-tip" in _classes(c)]
                assert [_text(c) for t in tip for c in t["children"]] == [terms[key]["text"]], (
                    name,
                    key,
                )
        panels = [n for n, _ in _elements(tree) if "data-terms-here" in n["attrs"]]
        if not marked:
            assert panels == [], name
            continue
        assert len(panels) == 1, name
        explained = {}
        for node, _ in _elements(panels[0]):
            if node["tag"] == "dt":
                current = node["attrs"]["id"]
            if node["tag"] == "dd":
                explained[current] = _text(node)
        assert explained == {f"term-{k.replace('_', '-')}": terms[k]["text"] for k in marked}, name
        seen.update(marked)
    # The screens drawn here show every call term and at least one of each kind.
    assert {"live", "replayed", "spent", "evidence_cost", "wall_time"} <= seen
    groups = {terms[k]["group"] for k in seen}
    assert {"tier", "rating", "verdict"} <= groups


def test_the_terms_screen_lists_every_term(drawn, terms):
    tree = drawn["terms"]
    listed = [
        n["attrs"]["data-term-entry"] for n, _ in _elements(tree) if "data-term-entry" in n["attrs"]
    ]
    assert sorted(listed) == sorted(terms)


# --- keyboard -----------------------------------------------------------------

FOCUSABLE = {"a", "button", "summary", "input", "select", "textarea"}


def _focusable(node) -> bool:
    attrs = node["attrs"]
    if node["tag"] == "a":
        return "href" in attrs
    return node["tag"] in FOCUSABLE or attrs.get("tabindex") == "0"


def test_every_link_has_an_address_so_the_keyboard_reaches_it(drawn, first_run):
    missing = [
        (name, _text(n))
        for name, tree in {**drawn, "first run": first_run}.items()
        for n, _ in _elements(tree)
        if n["tag"] == "a" and "href" not in n["attrs"]
    ]
    assert missing == []


def test_everything_that_answers_a_click_is_reachable_by_keyboard(drawn):
    unreachable = [
        (name, n["tag"], " ".join(_classes(n)))
        for name, tree in drawn.items()
        for n, _ in _elements(tree)
        if "click" in n["listeners"] and not _focusable(n) and not _delegates(n)
    ]
    assert unreachable == []


def _delegates(node) -> bool:
    """A container whose click handler serves the buttons and links inside it."""
    return any(_focusable(n) for n, _ in _elements(node) if n is not node)


def test_every_table_row_and_tab_is_reachable_by_keyboard(drawn):
    unreachable = []
    rows = 0
    for name, tree in drawn.items():
        for node, ancestors in _elements(tree):
            attrs = node["attrs"]
            classes = _classes(node)
            # A heading row (`table-head`, `report-ob-head`) is not a row of data.
            head = any(c == "table-head" or c.endswith("-head") for c in classes)
            is_row = attrs.get("role") == "row" and not head
            is_tab = "run-tab" in classes or attrs.get("role") == "tab"
            if not (is_row or is_tab):
                continue
            rows += is_row
            if not (_focusable(node) or any(_focusable(a) for a in ancestors if "tag" in a)):
                unreachable.append((name, node["tag"], " ".join(classes)))
    assert rows > 0
    assert unreachable == []


# --- colour alone -------------------------------------------------------------

STATE_CLASS = re.compile(
    r"^(tone|rating|rating-box|verdict|tier|kind|state|is)-[\w-]+$|^(verdict-kills|verdict-passes)$"
)


def _says_in_words(node, ancestors) -> bool:
    """Whether the state `node` is drawn in is also said in words."""
    if _text(node).strip() or node["attrs"].get("aria-label"):
        return True
    # Inside a graphic whose accessible label says it (a bar of calls).
    if any(a["attrs"].get("aria-label") for a in ancestors if "tag" in a):
        return True
    # Decoration hidden from assistive technology, beside text, or in a row
    # whose text says it (a swatch beside its label, a bar in a call's row).
    hidden = node["attrs"].get("aria-hidden") == "true" or any(
        a["attrs"].get("aria-hidden") == "true" for a in ancestors if "tag" in a
    )
    if hidden:
        context = [a for a in ancestors if "tag" in a]
        rows = [a for a in context if a["attrs"].get("role") == "row"]
        around = rows[-1] if rows else (context[-1] if context else None)
        return bool(around and _text(around).strip())
    return False


def test_no_state_is_carried_by_colour_alone(drawn):
    """An element styled by its state also says the state in words: its own
    text, an accessible label on it or on the graphic it is part of, or, for
    decoration hidden from assistive technology, the text beside it."""
    silent = [
        (name, node["tag"], " ".join(_classes(node)))
        for name, tree in drawn.items()
        for node, ancestors in _elements(tree)
        if any(STATE_CLASS.match(c) for c in _classes(node)) and not _says_in_words(node, ancestors)
    ]
    assert silent == []
