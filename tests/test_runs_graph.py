"""The read layer's graph of one run (#486): task text, claims, obligations,
defects and tests, the links between them, each step's own output, and every
test discovery found.

Covers each Acceptance item of #486:

- every edge traces to a stored field, and no stored link is missing;
- a merge shows both drafts, the obligation they became, and an edge from each;
- indeterminate, required evidence `neither` and an open question each get a
  status that is neither supported nor a shortfall;
- every discovered test appears exactly once, joined or in one group, and a
  set-aside test is in the set-aside group with its stored reason;
- a decompose run returns the first three kinds of node and does not raise;
- the API route returns exactly what the CLI prints;
- nothing is written.

The runs are written into a temporary store by `tests/viewer_runs.py`; none is
committed beyond the existing fixture check.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from acceptance.call_subjects import SubjectKind, subjects_of
from acceptance.defects.pair_mapping import JEV_STAGE
from acceptance.report import render_report
from acceptance.runs import Runs, read_calls, read_review, read_stage_output
from acceptance.runs_graph import (
    DefectStatus,
    GraphNodeKind,
    ObligationStatus,
    TestGroupKind,
    short_label,
)
from acceptance.viewer.api import ApiContext, dispatch
from acceptance.viewer.server import make_server
from tests.viewer_runs import (
    ABSORBED,
    ADDED,
    ASIDE_CATCHING_TEST,
    ASIDE_REASON,
    ASIDE_TEST,
    D466_RUN,
    EXCLUSION,
    FINAL,
    FIXTURE_CHECK,
    GRAPH_ADDED_RUN,
    GRAPH_NO_DEFECT_RUN,
    GRAPH_NO_PAIRS_RUN,
    GRAPH_ONE_SURVIVOR_RUN,
    GRAPH_RUN,
    JUDGED_TEST,
    NEITHER,
    OBLIGATION_RUN,
    PREFILTERED_TEST,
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
]
DECOMPOSES = [D466_RUN]


@pytest.fixture(scope="module")
def repo(tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("repo")
    runs = root / ".acceptance" / "runs"
    write_stage_states(runs)
    write_graph_states(runs)
    return root


def _root(repo: Path) -> Path:
    return repo / ".acceptance" / "runs"


@pytest.fixture(scope="module")
def runs(repo) -> Runs:
    return Runs(root=_root(repo))


def _cli(repo: Path, *argv: str) -> str:
    entry = "import sys; from acceptance.cli import main; sys.exit(main())"
    out = subprocess.run(
        [sys.executable, "-c", entry, *argv], cwd=repo, capture_output=True, text=True, check=True
    )
    return out.stdout


def _saved(repo: Path, run_id: str, stage: str) -> dict | None:
    path = _root(repo) / run_id / "outputs" / f"{stage.replace(' ', '-')}.json"
    return json.loads(path.read_text())["output"] if path.is_file() else None


def _nodes(graph, kind: GraphNodeKind) -> dict:
    return {n.ref: n for n in graph.nodes if n.kind is kind}


# --- every edge traces to a stored field, and none is missing ------------------------


def _stored_edges(repo: Path, run_id: str) -> set[tuple[str, str, str]]:
    """Every link the run stored, read from the raw saved files, independently
    of the read layer."""
    edges = set()
    units = _saved(repo, run_id, "unit classification")
    for claim in units["claims"]:
        edges.add((f"task_text:{claim['unit_id']}", f"claim:{claim['id']}", "Claim.unit_id"))
    review = json.loads((_root(repo) / run_id / "review.json").read_text())
    for obligation in review["obligation_map"]:
        for ref in obligation["claims"]:
            edges.add((f"claim:{ref['id']}", f"obligation:{obligation['id']}", "Obligation.claims"))
    for defect_set in _saved(repo, run_id, "defect enumeration")["defect_sets"]:
        for defect in defect_set["defects"]:
            edges.add(
                (
                    f"obligation:{defect['obligation_id']}",
                    f"defect:{defect['id']}",
                    "Defect.obligation_id",
                )
            )
    verdicts = list((_saved(repo, run_id, "execution tier") or {}).get("verdicts", []))
    verdicts += (_saved(repo, run_id, "defect-to-test pair mapping") or {}).get("verdicts", [])
    for verdict in verdicts:
        if verdict["kills"]:
            edges.add(
                (
                    f"defect:{verdict['defect_id']}",
                    f"test:{verdict['test_id']}",
                    "PairVerdict.kills",
                )
            )
    return edges


@pytest.mark.parametrize("run_id", [FIXTURE_CHECK, GRAPH_RUN])
def test_every_edge_traces_to_a_stored_field_and_none_is_missing(repo, runs, run_id):
    graph = runs.graph(run_id)
    got = {(e.source, e.target, e.field) for e in graph.edges}
    assert got == _stored_edges(repo, run_id)
    ids = {n.id for n in graph.nodes}
    assert all(e.source in ids and e.target in ids for e in graph.edges)
    assert len(ids) == len(graph.nodes)


def test_the_fixture_check_has_every_kind_of_edge(runs):
    fields = {e.field for e in runs.graph(FIXTURE_CHECK).edges}
    assert fields == {
        "Claim.unit_id",
        "Obligation.claims",
        "Defect.obligation_id",
        "PairVerdict.kills",
    }


# --- a merge ---------------------------------------------------------------------------


def test_a_merge_shows_both_drafts_the_obligation_they_became_and_an_edge_from_each(runs):
    graph = runs.graph(GRAPH_RUN)
    step = graph.steps.claims_to_obligations
    drafts = {d.id: d for d in step.drafts}
    assert drafts["equal-payments"].became == "equal-payments"
    assert not drafts["equal-payments"].absorbed
    assert drafts[ABSORBED].became == "equal-payments" and drafts[ABSORBED].absorbed
    [merged] = [o for o in step.linked if o.merged]
    assert merged.id == "equal-payments"
    assert merged.from_drafts == ["equal-payments", ABSORBED]
    assert [{m.left, m.right} for m in step.merge_decisions if m.same_requirement] == [
        {"equal-payments", ABSORBED}
    ]
    # Each draft's claim reaches the merged obligation in the graph itself.
    into = {e.source for e in graph.edges if e.target == "obligation:equal-payments"}
    assert {f"claim:{c}" for c in drafts["equal-payments"].claims + drafts[ABSORBED].claims} <= into
    # Nothing in the run is merged otherwise.
    assert all(not o.merged for o in step.linked if o.id != "equal-payments")


def test_no_draft_is_merged_when_linking_merged_none(runs):
    step = runs.graph(FIXTURE_CHECK).steps.claims_to_obligations
    assert [d.became for d in step.drafts] == [d.id for d in step.drafts]
    assert step.merge_decisions and not any(m.same_requirement for m in step.merge_decisions)
    assert all(m.left and m.right for m in step.merge_decisions)


# --- statuses --------------------------------------------------------------------------


def test_indeterminate_neither_and_an_open_question_are_neither_supported_nor_a_shortfall(runs):
    obligations = _nodes(runs.graph(GRAPH_RUN), GraphNodeKind.OBLIGATION)
    indeterminate = obligations[FINAL]
    neither = obligations[NEITHER]
    question = obligations["one-per-month"]
    assert indeterminate.status_from["evidence_class"] == "indeterminate"
    assert not indeterminate.open_questions
    assert neither.status_from["required_evidence"] == "neither"
    assert question.open_questions == ["oq-month-boundaries"]
    assert question.status_from["evidence_class"] == "strongly_supported"
    for node in (indeterminate, neither, question):
        assert node.status is ObligationStatus.NEEDS_PERSON


def test_statuses_are_read_from_what_the_run_stored(runs):
    graph = runs.graph(GRAPH_RUN)
    obligations = _nodes(graph, GraphNodeKind.OBLIGATION)
    # partially supported, as stored
    assert obligations["equal-payments"].status is ObligationStatus.WEAK_EVIDENCE
    # a scope exclusion owed no test, addressed: supported, not dashed
    assert obligations[EXCLUSION].status is ObligationStatus.SUPPORTED
    defects = _nodes(graph, GraphNodeKind.DEFECT)
    assert defects["equal-payments/wrong-count"].status is DefectStatus.CAUGHT
    assert defects["equal-payments/wrong-amount"].status is DefectStatus.SURVIVES
    assert defects[f"{FINAL}/rounding-left"].status is DefectStatus.NOT_JUDGED


def test_labels_are_content_based_and_the_full_text_travels_with_the_node(runs):
    graph = runs.graph(GRAPH_RUN)
    for node in graph.nodes:
        if node.kind is GraphNodeKind.OBLIGATION:
            assert node.label == node.ref
        elif node.kind is GraphNodeKind.TEST:
            assert node.label == node.ref.split("::", 1)[1]
        else:
            assert node.label == short_label(node.text)
    assert short_label("word " * 40).endswith("…")


# --- every discovered test appears exactly once ----------------------------------------


@pytest.mark.parametrize("run_id", CHECKS)
def test_every_discovered_test_appears_exactly_once(repo, runs, run_id):
    graph = runs.graph(run_id)
    found = [t["test_id"] for t in _saved(repo, run_id, "test discovery")["tests"]]
    joined = {n.ref for n in graph.nodes if n.kind is GraphNodeKind.TEST}
    placed = [t.test_id for g in graph.tests.groups for t in g.tests]
    appearances = [t for t in found if t in joined] + placed
    assert sorted(appearances) == sorted(found)
    assert graph.tests.found == len(found)
    assert graph.tests.joined + len(placed) == graph.tests.found
    assert [g.kind for g in graph.tests.groups] == list(TestGroupKind)


def _group(graph, kind: TestGroupKind) -> dict:
    [group] = [g for g in graph.tests.groups if g.kind is kind]
    return {t.test_id: t for t in group.tests}


def test_a_set_aside_test_is_in_the_set_aside_group_with_its_stored_reason(runs):
    graph = runs.graph(GRAPH_RUN)
    aside = _group(graph, TestGroupKind.SET_ASIDE)
    assert list(aside) == [ASIDE_TEST]
    assert aside[ASIDE_TEST].reason == ASIDE_REASON
    assert aside[ASIDE_TEST].kind == "network_blocked"
    assert aside[ASIDE_TEST].defects_judged == 1


def test_a_set_aside_test_that_catches_a_defect_is_joined_and_keeps_its_reason(runs):
    graph = runs.graph(GRAPH_RUN)
    test = _nodes(graph, GraphNodeKind.TEST)[ASIDE_CATCHING_TEST]
    assert test.set_aside_reason == ASIDE_REASON
    assert all(ASIDE_CATCHING_TEST not in _group(graph, kind) for kind in TestGroupKind)


@pytest.mark.parametrize("run_id", [FIXTURE_CHECK, GRAPH_RUN])
def test_defects_and_tests_carry_the_calls_that_judged_their_pairs(repo, runs, run_id):
    """`GraphNode.calls` (#487, for the Graph tab's click-through): each number
    is a pair-judging call naming the node and the other side of a pair it is
    in; the pair-ranking embedding, which names everything, is never one."""
    calls = read_calls(_root(repo) / run_id)
    graph = runs.graph(run_id)
    nodes = {n.id: n for n in graph.nodes}
    catches: dict[str, set[str]] = {}
    for e in graph.edges:
        if e.field == "PairVerdict.kills":
            catches.setdefault(e.target, set()).add(nodes[e.source].ref)
            catches.setdefault(e.source, set()).add(nodes[e.target].ref)
    found = 0
    for node in graph.nodes:
        if node.kind not in (GraphNodeKind.DEFECT, GraphNodeKind.TEST):
            assert node.calls == []
            continue
        mine, other = (
            (SubjectKind.DEFECT, SubjectKind.TEST)
            if node.kind is GraphNodeKind.DEFECT
            else (SubjectKind.TEST, SubjectKind.DEFECT)
        )
        for number in node.calls:
            call = calls[number - 1]
            assert call["stage"] == JEV_STAGE or (
                call["stage"] == "defect-to-test pair mapping" and "controls" in call
            )
            subjects = subjects_of(call)
            assert node.ref in subjects.ids(mine)
            if node.id in catches:
                assert catches[node.id] & set(subjects.ids(other))
            found += 1
    assert found
    test = _nodes(runs.graph(FIXTURE_CHECK), GraphNodeKind.TEST)
    assert test["test_loan.py::test_returns_a_payment_for_each_month"].calls


def test_the_other_two_groups_hold_judged_and_never_judged_tests(runs):
    graph = runs.graph(GRAPH_RUN)
    assert list(_group(graph, TestGroupKind.JUDGED_CATCHES_NONE)) == [JUDGED_TEST]
    never = _group(graph, TestGroupKind.NEVER_JUDGED)[PREFILTERED_TEST]
    assert never.cause_scope == "test"
    assert never.causes == {"prefiltered": 1}
    assert never.reasons == ["no path from the test to the changed region"]


@pytest.mark.parametrize(
    "run_id, cause",
    [
        (GRAPH_NO_DEFECT_RUN, "no_defect_enumerated"),
        (GRAPH_NO_PAIRS_RUN, "pair_judgement_not_saved"),
    ],
)
def test_a_test_never_paired_has_a_run_level_cause(runs, run_id, cause):
    graph = runs.graph(run_id)
    never = list(_group(graph, TestGroupKind.NEVER_JUDGED).values())
    assert never and graph.tests.joined == 0
    for test in never:
        assert test.cause_scope == "run"
        assert test.run_cause == cause
        assert not test.causes
        assert test.reasons


# --- a decompose run -------------------------------------------------------------------


@pytest.mark.parametrize("run_id", DECOMPOSES)
def test_a_decompose_run_returns_task_text_claims_and_obligations_only(runs, run_id):
    graph = runs.graph(run_id)
    kinds = {n.kind for n in graph.nodes}
    assert kinds == {GraphNodeKind.TASK_TEXT, GraphNodeKind.CLAIM, GraphNodeKind.OBLIGATION}
    assert graph.tests is None
    assert all(n.status is None for n in graph.nodes)
    assert graph.steps.task_text_to_claims and graph.steps.claims_to_obligations


# --- the API is the CLI ----------------------------------------------------------------


@pytest.mark.parametrize("run_id", [GRAPH_RUN, FIXTURE_CHECK, D466_RUN])
def test_the_api_route_returns_exactly_what_the_cli_prints(repo, runs, run_id):
    printed = json.loads(_cli(repo, "run", run_id, "--graph", "--json"))
    assert printed == runs.graph(run_id).model_dump(mode="json")
    routed = dispatch(f"/api/runs/{run_id}/graph", ApiContext(repo=repo, runs=runs))
    assert routed == printed
    server = make_server(port=0, repo=repo)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        conn = http.client.HTTPConnection(*server.server_address[:2], timeout=10)
        conn.request("GET", f"/api/runs/{run_id}/graph")
        response = conn.getresponse()
        assert response.status == 200
        assert json.loads(response.read()) == printed
    finally:
        server.shutdown()
        server.server_close()


def test_the_cli_text_names_each_column_and_the_groups(repo):
    text = _cli(repo, "run", GRAPH_RUN, "--graph")
    assert not text.startswith("{")
    for heading in ("Task text", "Claims", "Obligations", "Defects", "Tests (5 found, 2 catch"):
        assert heading in text
    assert f"also set aside: {ASIDE_REASON}" in text
    assert "Tests set aside (1)" in text
    assert f"Merged by linking into equal-payments: equal-payments, {ABSORBED}" in text
    decompose = _cli(repo, "run", D466_RUN, "--graph")
    assert "Defects: does not apply to a decompose run" in decompose


# --- nothing is written ----------------------------------------------------------------


def test_reading_the_graph_writes_nothing(repo, runs):
    root = _root(repo)

    def digest() -> str:
        h = hashlib.sha256()
        for path in sorted(root.rglob("*")):
            if path.is_file():
                h.update(path.as_posix().encode() + path.read_bytes())
        return h.hexdigest()

    def reports() -> list[str]:
        return [render_report(read_review(root / run_id)) for run_id in CHECKS]

    before, rendered = digest(), reports()
    ctx = ApiContext(repo=repo, runs=runs)
    for run_id in CHECKS + DECOMPOSES:
        runs.graph(run_id)
        dispatch(f"/api/runs/{run_id}/graph", ctx)
        _cli(repo, "run", run_id, "--graph", "--json")
    assert digest() == before
    assert reports() == rendered


# --- the steps between defects and tests (#488) -------------------------------------


@pytest.mark.parametrize("run_id", CHECKS)
def test_the_pair_steps_catches_are_the_stored_verdicts_that_catch(repo, runs, run_id):
    directory = _root(repo) / run_id
    step = runs.graph(run_id).steps.defects_to_tests
    executed = read_stage_output(directory, "execution tier")
    judged = read_stage_output(directory, "defect-to-test pair mapping")
    if executed is None and judged is None:
        assert step is None
        return
    verdicts = [*(executed.verdicts if executed else []), *(judged.verdicts if judged else [])]
    assert step.judged == len(verdicts)
    assert step.catching == sum(1 for v in verdicts if v.kills)
    assert step.unjudged == len(judged.unjudged if judged else [])
    catching = list(dict.fromkeys((v.defect_id, v.test_id) for v in verdicts if v.kills))
    assert [(c.defect_id, c.test_id) for c in step.catches] == catching
    stored = {(v.defect_id, v.test_id): v for v in reversed(verdicts) if v.kills}
    for c in step.catches:
        assert c.reason == stored[(c.defect_id, c.test_id)].reason
        assert c.tier in ("static", "defect-killed")


def test_the_pair_steps_catches_name_the_call_that_judged_the_pair(repo, runs):
    calls = read_calls(_root(repo) / FIXTURE_CHECK)
    step = runs.graph(FIXTURE_CHECK).steps.defects_to_tests
    assert step.catches
    for c in step.catches:
        assert c.calls
        call = calls[c.calls[0] - 1]
        assert call["stage"] in (JEV_STAGE, "defect-to-test pair mapping")
        subjects = subjects_of(call)
        assert c.defect_id in subjects.ids(SubjectKind.DEFECT)
        assert c.test_id in subjects.ids(SubjectKind.TEST)


def test_a_decompose_run_and_a_run_without_pair_output_have_no_pair_step(runs):
    assert runs.graph(D466_RUN).steps.defects_to_tests is None
    assert runs.graph(GRAPH_NO_PAIRS_RUN).steps.defects_to_tests is None


def test_an_obligation_open_question_judgment_added_is_listed_as_such(runs):
    step = runs.graph(GRAPH_ADDED_RUN).steps.claims_to_obligations
    assert step.from_open_questions == [ADDED]
    assert ADDED not in {d.id for d in step.drafts} | {o.id for o in step.linked}
