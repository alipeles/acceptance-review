"""Every model call records which obligations, defects or tests it was asked about (#454).

In `tests/test_stage_attribution.py`'s style, two kinds of test that fail for
different reasons. The scan is a tripwire on a NEW call site that names no
subjects. The run tests drive real stages through `run_check` (or, for the two
stages a `check` run cannot reach today, the stage function itself under
`record_run`) and read `subjects` back off `calls.jsonl` on disk, which the scan
cannot: a call site could pass `subjects=` to a client that drops them.
"""

from __future__ import annotations

import ast
import json
import subprocess
import textwrap
from pathlib import Path

import pytest

from acceptance.call_subjects import (
    CallSubjects,
    Subject,
    SubjectKind,
    WholeInput,
    calls_about_obligation,
)
from acceptance.change.diff import extract_change_set
from acceptance.cli import run_check
from acceptance.config import RunConfig
from acceptance.coverage.open_questions import _STAGE as OPEN_QUESTION_STAGE
from acceptance.coverage.open_questions import resolve_open_questions
from acceptance.defects import pair_mapping
from acceptance.defects.pair_mapping import _STAGE as PAIR_STAGE
from acceptance.defects.pair_mapping import JEV_STAGE
from acceptance.llm import request_key
from acceptance.mutation.agent import AGENT_STAGE, AgentDescriptorBuilder
from acceptance.mutation.descriptor import STAGE as DESCRIPTOR_STAGE
from acceptance.mutation.settings import ExecutionSettings
from acceptance.mutation.verification import _MATCH_STAGE as VERIFICATION_STAGE
from acceptance.review_state import OpenQuestion
from acceptance.review_store import ReviewStore
from acceptance.run_record import RunRecord, RunStore, record_run
from acceptance.runs import calls_about, read_calls
from acceptance.stages import call_label_order
from acceptance.verdict import derive_verdict
from tests.support import FakeJev, _fake_response, _supplied_enum, client_dispatching
from tests.test_stage_attribution import _benchmark_imports, _product_modules

_SRC = _product_modules()[0].parent

# Every way a review run reaches a model: `ModelClient.complete`, `embed` and
# `replay_or_run`, and `JevProvider.ask`, which forwards to `replay_or_run` and
# so must be told the subjects by ITS caller.
_ENTRY_POINTS = ("complete", "embed", "replay_or_run", "ask")


def _calls_without_subjects(path: Path) -> list[int]:
    """Lines of model calls in one module that pass no `subjects=`.

    `super().complete(...)` is skipped for the attribution scan's reason: an
    override forwarding to its parent is not an originating call site.
    """
    tree = ast.parse(path.read_text())
    offenders = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        if node.func.attr not in _ENTRY_POINTS:
            continue
        receiver = node.func.value
        if isinstance(receiver, ast.Call) and getattr(receiver.func, "id", None) == "super":
            continue
        if not any(keyword.arg == "subjects" for keyword in node.keywords):
            offenders.append(node.lineno)
    return offenders


def _entry_point_calls(path: Path) -> int:
    tree = ast.parse(path.read_text())
    return sum(
        1
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in _ENTRY_POINTS
    )


# --- the scan ---------------------------------------------------------------


def test_the_scan_finds_the_call_sites_it_is_meant_to_police():
    """Guards the next test from passing vacuously over an empty set."""
    located = {
        str(path.relative_to(_SRC)) for path in _product_modules() if _entry_point_calls(path)
    }
    assert len(located) >= 15, located
    # One site per entry point, named so a move is a visible test edit.
    assert "requirement/claims.py" in located  # complete
    assert "requirement/linking.py" in located  # embed
    assert "mutation/agent.py" in located  # replay_or_run
    assert "defects/pair_mapping.py" in located  # JevProvider.ask


def test_no_review_pipeline_call_site_omits_its_subjects():
    """Acceptance: a call site that passes no subjects fails here."""
    offenders = [
        f"{path.relative_to(_SRC)}:{line}"
        for path in _product_modules()
        for line in _calls_without_subjects(path)
    ]
    assert not offenders, f"these model calls do not say what they were asked about: {offenders}"


def test_the_scan_catches_a_call_site_that_passes_no_subjects(tmp_path):
    """The guard really fires: the same scan over a module with one call that
    names its stage but no subjects reports exactly that call."""
    module = tmp_path / "new_stage.py"
    module.write_text(
        textwrap.dedent(
            """\
            def judge(client, messages, model, obligation):
                named = client.complete(
                    messages, model, stage="new", subjects=CallSubjects.of(obligations=["o"])
                )
                silent = client.complete(messages, model, stage="new")
                return named, silent
            """
        )
    )
    assert _calls_without_subjects(module) == [5]


def test_no_call_into_benchmark_from_the_pipeline_omits_its_subjects():
    """A call a review makes from inside `benchmark/`, which the scan above
    skips, names subjects here. No product module imports from `benchmark/`
    since `requirement/carry.py` was removed (#466), which ran `align_obligations`
    on a review's behalf; this stays as the tripwire for the next one."""
    offenders = []
    for path in _product_modules():
        imported = _benchmark_imports(path)
        if not imported:
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in imported
                and not any(keyword.arg == "subjects" for keyword in node.keywords)
            ):
                offenders.append(f"{path.relative_to(_SRC)}:{node.lineno}")
    assert not offenders, offenders


# --- the typed record -------------------------------------------------------


def test_subjects_are_never_empty():
    with pytest.raises(ValueError):
        CallSubjects()
    with pytest.raises(ValueError):
        CallSubjects.of(obligations=[])
    assert CallSubjects.mandate().whole is WholeInput.MANDATE


def test_subjects_keep_request_order_without_repeats():
    subjects = CallSubjects.of(obligations=["b", "a", "b"], defects=["d1"])
    assert subjects.items == (
        Subject(kind=SubjectKind.OBLIGATION, id="b"),
        Subject(kind=SubjectKind.OBLIGATION, id="a"),
        Subject(kind=SubjectKind.DEFECT, id="d1"),
    )


def test_subjects_never_reach_the_request_or_its_key(tmp_path):
    """No recording key moves: the same call with different subjects, or none,
    is the same request under the same key, so it replays the same recording."""
    sent: list[dict] = []
    client = client_dispatching({})
    inner = client._completion_fn

    def completion_fn(**kwargs):
        sent.append(kwargs)
        return inner(**kwargs)

    client._completion_fn = completion_fn
    from acceptance.coverage.declaration_comparison import _Mismatches

    messages = [{"role": "user", "content": "anything"}]
    client.complete(messages, _Mismatches, stage="s")
    client.complete(messages, _Mismatches, stage="s", subjects=CallSubjects.of(tests=["t"]))
    client.complete(messages, _Mismatches, stage="s", subjects=CallSubjects.mandate())

    keys = [call["key"] for call in client.observed_calls]
    assert len(set(keys)) == 1
    assert keys[0] == request_key(client.build_request(messages, _Mismatches, stage="s"))
    # Only the first was sent; the other two replayed it.
    assert len(sent) == 1
    assert "subjects" not in str(sent[0])
    assert [call["served_from"] for call in client.observed_calls] == [
        "provider",
        "recording",
        "recording",
    ]
    assert [call["subjects"] for call in client.observed_calls] == [
        None,
        {"whole": None, "items": [{"kind": "test", "id": "t"}]},
        {"whole": "mandate", "items": []},
    ]


# --- through real runs, read off disk ---------------------------------------

_TASK = (
    "# Task\nThe schedule pays the loan off in equal monthly payments.\n\n"
    "## Constraints\n"
    "- Every monthly payment is the same amount\n"
    "- The schedule has one payment per month\n"
)

_BASE = "def amortize(principal, months):\n    raise NotImplementedError\n"

_HEAD = """def amortize(principal, months):
    payment = principal / months
    return [payment for _ in range(months)]
"""

_TEST = """from loan import amortize


def test_returns_a_payment_for_each_month():
    schedule = amortize(1200.0, 12)
    assert len(schedule) == 12
"""

_NOTES = "BANNER = 'loans'\n"

_DECLARATION = """# Builder declaration

## Mandate as understood
Equal monthly payments.

## Implementation summary
amortize divides the principal by the months.
"""


def _obligation(oid: str, quote: str) -> dict:
    return {
        "id": oid,
        "description": quote,
        "type": "functional",
        "importance": "critical",
        "explicit": True,
        "observable_behavior": quote,
        "source_quote": quote,
    }


_JUDGMENTS = {
    "_Decomposition": {
        "obligations": [
            _obligation("equal-payments", "Every monthly payment is the same amount"),
            _obligation("one-per-month", "The schedule has one payment per month"),
        ],
        "open_questions": [],
        "requirement_dispositions": [],
    },
    "_Enumeration": {
        "obligation_id": "",
        "defects": [
            {
                "slug": "wrong-amount",
                "expected_behavior": "the code behaves as the criterion requires",
                "defective_behavior": "the code behaves as this defect describes",
                "type": "other",
                "description": "The payment amount is wrong.",
                "code_refs": ["loan.py#0"],
            },
            {
                "slug": "wrong-count",
                "expected_behavior": "the code behaves as the criterion requires",
                "defective_behavior": "the code behaves as this defect describes",
                "type": "other",
                "description": "The schedule has the wrong number of payments.",
                "code_refs": ["loan.py#0"],
            },
        ],
        "reason": "",
    },
    "_Descriptor": {
        "code_currently_does": "expected",
        "region_label": "loan.py#0",
        "start_line": 2,
        "end_line": 2,
        "replacement": "    payment = principal / months * 3\n",
        "decline": "none",
        "reason": "",
    },
    "_Verification": {
        "before_does": "expected",
        "after_does": "defective",
        "reason": "line 2 now triples the payment",
    },
    "_Coverage": {
        "classifications": [
            {
                "obligation_id": oid,
                "status": "addressed",
                "rationale": "loan.py implements it.",
                "diff_refs": ["loan.py#0"],
            }
            for oid in ("equal-payments", "one-per-month")
        ]
    },
    "_Detections": {
        "unrequested_changes": [
            {
                "kind": "other",
                "rationale": "A banner nobody asked for.",
                "diff_refs": ["notes.py#0"],
                "requested_by_obligation": False,
            }
        ]
    },
    "_DispositionJudgment": {"disposition": "separable", "rationale": "unrelated"},
}


def _git(repo, *args):
    return subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True, check=True
    ).stdout.strip()


@pytest.fixture
def loan_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "t")
    (repo / "loan.py").write_text(_BASE)
    (repo / "notes.py").write_text("BANNER = 'old'\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "base")
    base = _git(repo, "rev-parse", "HEAD")
    (repo / "loan.py").write_text(_HEAD)
    (repo / "test_loan.py").write_text(_TEST)
    (repo / "notes.py").write_text(_NOTES)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "head")
    task = tmp_path / "task.md"
    task.write_text(_TASK)
    declaration = tmp_path / "declaration.md"
    declaration.write_text(_DECLARATION)
    return {
        "repo": repo,
        "base": base,
        "head": _git(repo, "rev-parse", "HEAD"),
        "task": str(task),
        "declaration": str(declaration),
    }


def _client():
    """`_JUDGMENTS`, with each obligation's defects described in its own words.

    One fixed enumeration answer would give both obligations identical defects,
    and identical requests sent side by side race on the transcript store.
    """
    client = client_dispatching(_JUDGMENTS)
    inner = client._completion_fn

    def completion_fn(**kwargs):
        if kwargs["response_format"]["json_schema"]["name"] != "_Enumeration":
            return inner(**kwargs)
        (obligation_id,) = _supplied_enum("obligation_id", **kwargs)
        answer = dict(_JUDGMENTS["_Enumeration"], obligation_id=obligation_id)
        answer["defects"] = [
            dict(defect, description=f"{defect['description']} ({obligation_id})")
            for defect in answer["defects"]
        ]
        return _fake_response(json.dumps(answer))

    client._completion_fn = completion_fn
    return client


def _check(loan_repo, tmp_path, monkeypatch, run_id, *, execution=None, jev=0.3, client=None):
    """`run_check` over the loan repo; Jev unsure at 0.3 sends each pair on to
    the model, so the pair stage's own calls run too."""
    monkeypatch.setattr(pair_mapping, "JevProvider", lambda: FakeJev(lambda defect, test_name: jev))
    runs = RunStore(tmp_path / "runs")
    review = run_check(
        loan_repo["task"],
        loan_repo["base"],
        loan_repo["head"],
        RunConfig(),
        ReviewStore(tmp_path / f"reviews-{run_id}"),
        repo=loan_repo["repo"],
        declaration=loan_repo["declaration"],
        client=client or _client(),
        run_id=run_id,
        execution=execution,
        runs=runs,
    )
    return review, read_calls(runs.path_for(run_id)), runs.path_for(run_id)


def _subjects(call) -> CallSubjects:
    assert call["subjects"] is not None, f"a {call['stage']!r} call named no subjects"
    return CallSubjects.model_validate(call["subjects"])


@pytest.fixture
def two_checks(loan_repo, tmp_path, monkeypatch):
    """One run with the execution tier off, so the pair stage judges every
    defect, and one with edits verified, so the tier's own calls run."""
    static = _check(loan_repo, tmp_path, monkeypatch, "static", execution=ExecutionSettings())
    executed = _check(
        loan_repo, tmp_path, monkeypatch, "executed", execution=ExecutionSettings(verify_edits=True)
    )
    return static, executed


# Call labels a `check` run cannot issue today, each covered below by driving
# its stage function under `record_run`: no stage raises an open question until
# #439, and the coding-agent edit builder runs only when a coding agent is
# configured.
_NOT_REACHED_BY_CHECK = {OPEN_QUESTION_STAGE, AGENT_STAGE}


def test_every_call_a_check_run_makes_names_its_subjects(two_checks):
    """Acceptance: every stage the pipeline can issue names subjects on each of
    its calls, read off `calls.jsonl`."""
    (_, static_calls, _), (_, executed_calls, _) = two_checks
    calls = static_calls + executed_calls
    for call in calls:
        _subjects(call)
    issued = {call["stage"] for call in calls}
    expected = set(call_label_order()) - _NOT_REACHED_BY_CHECK
    assert issued == expected, f"missing: {expected - issued}, unexpected: {issued - expected}"


def test_each_stage_names_the_items_its_request_covers(two_checks):
    """What each stage's calls name, read off `calls.jsonl`."""
    (review, static_calls, _), (_, executed_calls, _) = two_checks
    by_stage: dict[str, list[CallSubjects]] = {}
    for call in static_calls:
        by_stage.setdefault(call["stage"], []).append(_subjects(call))
    by_stage[VERIFICATION_STAGE] = [
        _subjects(call) for call in executed_calls if call["stage"] == VERIFICATION_STAGE
    ]
    obligations = ["equal-payments", "one-per-month"]
    defect_ids = sorted(d.id for s in review.defect_sets for d in s.defects)
    test_id = "test_loan.py::test_returns_a_payment_for_each_month"
    assert len(defect_ids) == 4

    # The whole mandate, said rather than left empty.
    assert by_stage["unit classification"] == [CallSubjects.mandate()]
    (synthesis,) = by_stage["synthesis"]
    assert synthesis.whole is WholeInput.MANDATE
    assert synthesis.ids(SubjectKind.CLAIM) == ["claim-01", "claim-02", "claim-03"]

    # Linking: the embedding over the whole set, and the batch of its one pair.
    assert by_stage["obligation linking"] == [CallSubjects.of(obligations=obligations)] * 2

    # Enumeration: one call per obligation, about that obligation alone.
    assert sorted(s.ids(SubjectKind.OBLIGATION)[0] for s in by_stage["defect enumeration"]) == (
        obligations
    )
    assert all(len(s.items) == 1 for s in by_stage["defect enumeration"])

    # Jev and the model's fallback: one defect and its test per question. The
    # pair stage's ranking embedding carries every defect and the test.
    one_pair = {CallSubjects.of(defects=[d], tests=[test_id]) for d in defect_ids}
    assert set(by_stage[JEV_STAGE]) == one_pair
    assert len(by_stage[JEV_STAGE]) == 4
    ranking = [s for s in by_stage[PAIR_STAGE] if len(s.ids(SubjectKind.DEFECT)) > 1]
    assert [sorted(s.ids(SubjectKind.DEFECT)) for s in ranking] == [defect_ids]
    assert set(by_stage[PAIR_STAGE]) - set(ranking) == one_pair

    # Coverage, detection and declaration surveyed the change, over the set.
    for stage in ("coverage classification", "unrequested-change detection"):
        assert by_stage[stage] == [
            CallSubjects.of(whole=WholeInput.CHANGE, obligations=obligations)
        ]
    assert by_stage["declaration comparison"] == [
        CallSubjects.of(whole=WholeInput.CHANGE, obligations=obligations, tests=[test_id])
    ]

    # The disposition call names the hunk of the change it judged.
    assert by_stage["disposition judgment"] == [CallSubjects.of(hunks=["notes.py#@@ -1 +1 @@"])]
    # ...and so does its separate risk call (DR-485).
    assert by_stage["risk judgment"] == [CallSubjects.of(hunks=["notes.py#@@ -1 +1 @@"])]

    # Recommendations: the batch's defects, and nothing else.
    (recommendation,) = by_stage["test recommendation"]
    assert sorted(recommendation.ids(SubjectKind.DEFECT)) == defect_ids
    assert len(recommendation.items) == 4

    # The execution tier: one defect per call, each defect once.
    for stage in (DESCRIPTOR_STAGE, VERIFICATION_STAGE):
        assert sorted(s.ids(SubjectKind.DEFECT)[0] for s in by_stage[stage]) == defect_ids
        assert all(len(s.items) == 1 for s in by_stage[stage])


# Stages whose request constrains an id field to the ids that call offered
# (`constrain`), so the enum in the request it sent IS its batch.
_BATCH_FIELD = {
    "synthesis": ("claim_id", SubjectKind.CLAIM),
    "defect enumeration": ("obligation_id", SubjectKind.OBLIGATION),
    "coverage classification": ("obligation_id", SubjectKind.OBLIGATION),
    "test recommendation": ("defect_id", SubjectKind.DEFECT),
}


def test_a_batched_call_names_exactly_the_ids_in_its_batch(loan_repo, tmp_path, monkeypatch):
    """Acceptance: for a batched call, the subjects are exactly the ids in the
    batch, read off the request each call actually sent (its recording)."""
    client = _client()
    _, calls, _ = _check(
        loan_repo, tmp_path, monkeypatch, "batched", execution=ExecutionSettings(), client=client
    )
    checked = set()
    for call in calls:
        if call["stage"] not in _BATCH_FIELD:
            continue
        field, kind = _BATCH_FIELD[call["stage"]]
        sent = client.store.read(call["key"])["request"]
        batch = _supplied_enum(field, response_format={"json_schema": sent["response_schema"]})
        assert batch, (call["stage"], field)
        assert _subjects(call).ids(kind) == batch, call["stage"]
        checked.add(call["stage"])
    assert checked == set(_BATCH_FIELD)


def test_the_calls_about_one_obligation_are_listed_from_the_run_directory(two_checks):
    """Acceptance: from a run directory, the calls that concerned one obligation,
    across stages, including the calls about its defects, connected to it by the
    run's own defect sets."""
    (review, calls, directory), _ = two_checks
    target = "equal-payments"
    mine = {d.id for s in review.defect_sets if s.obligation_id == target for d in s.defects}
    theirs = {d.id for s in review.defect_sets if s.obligation_id != target for d in s.defects}
    assert mine and theirs

    listed = calls_about(directory, target, review.defect_sets)

    stages = {call["stage"] for call in listed}
    # Named directly, and through a defect.
    assert {"defect enumeration", "coverage classification", JEV_STAGE} <= stages
    assert "test recommendation" in stages
    for call in listed:
        subjects = _subjects(call)
        assert target in subjects.ids(SubjectKind.OBLIGATION) or mine & set(
            subjects.ids(SubjectKind.DEFECT)
        )
    # A call only about the other obligation's defects is not listed.
    only_theirs = [
        call
        for call in calls
        if _subjects(call).ids(SubjectKind.DEFECT)
        and set(_subjects(call).ids(SubjectKind.DEFECT)) <= theirs
    ]
    assert only_theirs
    assert not [call for call in only_theirs if call in listed]
    # Nor is a call about the whole mandate that names no obligation.
    assert "unit classification" not in stages
    # The JSON form of the defect sets serves equally.
    as_json = [s.model_dump(mode="json") for s in review.defect_sets]
    assert calls_about(directory, target, as_json) == listed
    assert listed == calls_about_obligation(calls, target, review.defect_sets)


def test_the_listing_needs_the_defect_sets_to_find_defect_calls(two_checks):
    """Discriminating: without the defect sets, a call naming only one of the
    obligation's defects is not found, so the listing really uses them."""
    (review, _, directory), _ = two_checks
    with_sets = calls_about(directory, "equal-payments", review.defect_sets)
    without = calls_about(directory, "equal-payments", [])
    assert len(without) < len(with_sets)
    assert all("equal-payments" in _subjects(c).ids(SubjectKind.OBLIGATION) for c in without)


def test_an_open_question_call_names_its_questions(tmp_path, loan_repo):
    """A `check` run raises no open question until #439; the stage still names
    the questions it is asked about, read back off a run directory."""
    client = client_dispatching({})
    runs = RunStore(tmp_path / "runs")
    questions = [
        OpenQuestion(id="q-1", question="Rounded to cents?"),
        OpenQuestion(id="q-2", question="What of zero months?"),
    ]
    change_set = extract_change_set(loan_repo["repo"], loan_repo["base"], loan_repo["head"])
    with record_run(runs, client, RunRecord(run_id="oq", command="check", mode="record")):
        resolve_open_questions(questions, change_set, client)

    (call,) = read_calls(runs.path_for("oq"))
    assert call["stage"] == OPEN_QUESTION_STAGE
    assert _subjects(call) == CallSubjects.of(open_questions=["q-1", "q-2"])


def test_a_coding_agent_edit_names_its_defect(tmp_path):
    """The coding-agent fallback runs only with an agent configured; its call
    names the defect it was asked to inject, beside `label`."""
    from tests.test_mutation_agent import DEFECT, LOAN, REGION, FakeAgent

    project = tmp_path / "project"
    project.mkdir()
    (project / "loan.py").write_text(LOAN)
    client = client_dispatching({})
    runs = RunStore(tmp_path / "runs")
    with record_run(runs, client, RunRecord(run_id="agent", command="check", mode="record")):
        AgentDescriptorBuilder(FakeAgent(), client, project)(DEFECT, [REGION], {"loan.py": LOAN})

    (call,) = read_calls(runs.path_for("agent"))
    assert call["stage"] == AGENT_STAGE
    assert call["label"] == DEFECT.id
    assert _subjects(call) == CallSubjects.of(defects=[DEFECT.id])


def test_a_risky_unrequested_change_reaches_the_review_and_its_verdict(
    loan_repo, tmp_path, monkeypatch
):
    """DR-485 wiring, end to end through `run_check`: the risk call's answer
    lands on the stored finding beside its disposition, and a risky change
    keeps the review from `no_material_gaps`. The same run with the change
    judged not risky is the control: everything else is identical."""

    def judged(risky: bool):
        client = _client()
        inner = client._completion_fn

        def completion_fn(**kwargs):
            if kwargs["response_format"]["json_schema"]["name"] != "_RiskJudgment":
                return inner(**kwargs)
            answer = {"risky": risky, "risk_rationale": f"risky={risky}: the banner changed"}
            return _fake_response(json.dumps(answer))

        client._completion_fn = completion_fn
        return client

    safe, _, _ = _check(loan_repo, tmp_path, monkeypatch, "safe", client=judged(False))
    risky, _, _ = _check(loan_repo, tmp_path, monkeypatch, "risky", client=judged(True))

    def change(review):
        (finding,) = [f for f in review.findings if f.type == "unrequested_change"]
        return finding

    assert (change(safe).disposition.value, change(safe).risky) == ("separable", False)
    assert (change(risky).disposition.value, change(risky).risky) == ("separable", True)
    assert change(risky).risk_rationale == "risky=True: the banner changed"
    assert change(risky).severity == "high"
    # This fixture's review is `incomplete` either way, and a risky change never
    # softens a verdict that is already negative. That it blocks a POSITIVE one
    # is `test_verdict.py`'s; here, that the finding the verdict reads is the
    # one the risk call produced.
    assert safe.completion.verdict.value == risky.completion.verdict.value == "incomplete"
    assert (
        derive_verdict(
            [
                o.model_copy(update={"evidence_class": "strongly_supported"})
                for o in risky.obligation_map
            ],
            [f for f in risky.findings if f.type != "coverage_gap"],
            [],
        ).verdict.value
        == "needs_non_code_review"
    )
