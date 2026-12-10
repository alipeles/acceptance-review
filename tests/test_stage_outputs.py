"""Each step's output is saved per run, and a rerun erases nothing (#455).

Every test drives `run_check` or `run_decompose` and reads what they wrote from
disk, so what is tested is the wiring, not a helper the pipeline might not call.
"""

from __future__ import annotations

import json
from collections import Counter

import pytest

from acceptance.cli import DecomposeResult, run_check, run_decompose
from acceptance.config import RunConfig
from acceptance.defects import pair_mapping
from acceptance.llm import LLMError
from acceptance.mutation.settings import ExecutionSettings
from acceptance.requirement.ledger import LedgerStore
from acceptance.review_store import ReviewStore
from acceptance.run_record import DECOMPOSE_RESULT_FILE, REVIEW_FILE, RunStore
from acceptance.runs import (
    calls_about,
    obligation_trace,
    read_review,
    read_stage_output,
    read_stage_output_file,
    read_stages,
)
from acceptance.serialization import canonical_json
from acceptance.stage_outputs import OUTPUT_MODELS
from acceptance.stages import CHECK, DECOMPOSE, STAGES, output_file, stages_for
from tests.support import FakeJev, _fake_response, _supplied_enum, client_finding_nothing
from tests.test_call_subjects import _client as _loan_client
from tests.test_call_subjects import loan_repo  # noqa: F401  (a fixture)
from tests.test_run_record import _fail_on_call

_TARGET = "equal-payments"


def _jev(defect: str, test_name: str) -> float:
    """Jev sure the test catches a wrong count, unsure about a wrong amount — so
    one defect of each obligation is killed and the other goes to the model,
    which (the stub's default) says it survives."""
    return 0.9 if "wrong number" in defect else 0.3


def _client():
    """The loan repo's client, prescribing a test for every defect it is asked about."""
    client = _loan_client()
    inner = client._completion_fn

    def completion_fn(**kwargs):
        if kwargs["response_format"]["json_schema"]["name"] != "_Recommendations":
            return inner(**kwargs)
        answer = {
            "recommendations": [
                {
                    "defect_id": defect_id,
                    "required_inputs": "a principal and a month count",
                    "boundary_conditions": "one month",
                    "expected_output": "equal payments",
                    "required_assertions": ["every payment equals principal / months"],
                    "repo_conventions": "pytest",
                }
                for defect_id in _supplied_enum("defect_id", **kwargs)
            ]
        }
        return _fake_response(json.dumps(answer))

    client._completion_fn = completion_fn
    return client


def _check(repo, tmp_path, monkeypatch, run_id, *, runs=True, declaration=True, store=None):
    monkeypatch.setattr(pair_mapping, "JevProvider", lambda: FakeJev(_jev))
    client = _client()
    run_store = RunStore(tmp_path / "runs") if runs else None
    review_store = store or ReviewStore(tmp_path / f"reviews-{run_id}")
    review = run_check(
        repo["task"],
        repo["base"],
        repo["head"],
        RunConfig(),
        review_store,
        repo=repo["repo"],
        declaration=repo["declaration"] if declaration else None,
        client=client,
        run_id=run_id,
        execution=ExecutionSettings(),
        runs=run_store,
    )
    directory = run_store.path_for(run_id) if run_store is not None else None
    return review, review_store, directory, client


@pytest.fixture
def checked(loan_repo, tmp_path, monkeypatch):  # noqa: F811
    return _check(loan_repo, tmp_path, monkeypatch, "run-one")


def test_every_step_of_a_check_run_saves_an_output_that_parses_back(checked):
    """Acceptance: for a `check` run, every step that produced something has an
    output file, and each parses back into its model."""
    _, _, directory, _ = checked
    lines = read_stages(directory)
    assert [line["name"] for line in lines] == [stage.name for stage in stages_for(CHECK)]
    for line in lines:
        name = line["name"]
        assert line["output"] == output_file(name), name
        path = directory / line["output"]
        saved = read_stage_output_file(directory, name)
        assert saved.stage == name
        parsed = saved.parsed()
        assert isinstance(parsed, OUTPUT_MODELS[name]), name
        # Canonical: the parsed model writes back to the same bytes.
        rewritten = saved.model_copy(update={"output": parsed.model_dump(mode="json")})
        assert path.read_text(encoding="utf-8") == (
            canonical_json(rewritten.model_dump(mode="json")) + "\n"
        ), name

    # What no later stage and no report needed, now kept.
    discovered = read_stage_output(directory, "test discovery")
    assert [t.test_id for t in discovered.tests] == [
        "test_loan.py::test_returns_a_payment_for_each_month"
    ]
    linking = read_stage_output_file(directory, "obligation linking")
    assert linking.output["obligations"]


def test_each_step_names_the_earlier_steps_whose_outputs_it_read(checked):
    _, _, directory, _ = checked
    lines = read_stages(directory)
    seen: set[str] = set()
    for line in lines:
        assert set(line["reads"]) <= seen, line["name"]
        seen.add(line["name"])
    by_name = {line["name"]: line for line in lines}
    assert by_name["input reading"]["reads"] == []
    assert by_name["synthesis"]["reads"] == ["unit classification"]
    assert "defect enumeration" in by_name["defect-to-test pair mapping"]["reads"]
    assert "verdict" in by_name["result storage"]["reads"]


def test_every_declared_read_names_a_step_that_runs_earlier():
    names = [stage.name for stage in STAGES]
    for index, stage in enumerate(STAGES):
        assert set(stage.reads) <= set(names[:index]), stage.name
    assert set(OUTPUT_MODELS) == set(names)


def test_the_saved_review_is_byte_identical_to_the_stored_one(checked):
    """Acceptance: compared as bytes, not as parsed models."""
    review, store, directory, _ = checked
    saved = (directory / REVIEW_FILE).read_bytes()
    stored = store.path_for(review.reviewed_revision).read_bytes()
    assert saved == stored
    assert read_review(directory) == review


def test_two_runs_at_the_same_head_leave_two_run_directories_each_with_its_own_review(
    loan_repo,  # noqa: F811
    tmp_path,
    monkeypatch,
):
    """Acceptance. The second run differs (it has a declaration), and the store
    keeps only it; the first run's directory still holds the first review."""
    store = ReviewStore(tmp_path / "reviews")
    first, _, first_dir, _ = _check(
        loan_repo, tmp_path, monkeypatch, "first", declaration=False, store=store
    )
    second, _, second_dir, _ = _check(loan_repo, tmp_path, monkeypatch, "second", store=store)

    assert first.reviewed_revision == second.reviewed_revision
    assert first_dir != second_dir
    assert len(list(store.root.glob("*.json"))) == 1
    stored = store.path_for(second.reviewed_revision).read_bytes()
    assert (second_dir / REVIEW_FILE).read_bytes() == stored
    assert (first_dir / REVIEW_FILE).read_bytes() != stored
    assert read_review(first_dir) == first
    assert read_review(first_dir).declaration is None
    assert read_review(second_dir).declaration is not None


def test_a_decompose_run_saves_its_units_claims_obligations_and_linking_decisions(
    loan_repo,  # noqa: F811
    tmp_path,
):
    """Acceptance: units, claims, synthesized obligations and linking decisions,
    each in its step's file, and the whole `DecomposeResult`."""
    runs = RunStore(tmp_path / "runs")
    result, _, run_id = run_decompose(
        loan_repo["task"],
        RunConfig(),
        ledger=LedgerStore(tmp_path / "ledger"),
        client=_client(),
        runs=runs,
    )
    directory = runs.path_for(run_id)
    lines = read_stages(directory)
    assert [line["name"] for line in lines] == [stage.name for stage in stages_for(DECOMPOSE)]
    assert all(line["output"] == output_file(line["name"]) for line in lines)

    claims = read_stage_output(directory, "unit classification")
    assert claims.units and claims.claims
    assert claims == result.claim_set
    synthesis = read_stage_output(directory, "synthesis")
    assert synthesis.obligations == result.synthesized
    linking = read_stage_output(directory, "obligation linking")
    assert linking.obligations == result.obligations
    assert linking.merge_decisions == result.merge_decisions
    assert linking.merge_decisions, "the loan task's two obligations form one pair"

    saved = DecomposeResult.model_validate(
        json.loads((directory / DECOMPOSE_RESULT_FILE).read_text(encoding="utf-8"))
    )
    assert saved == result

    by_name = {line["name"]: line for line in lines}
    assert by_name["prior run lookup"]["reads"] == []
    assert by_name["result storage"]["reads"] == [
        "input reading",
        "unit classification",
        "synthesis",
        "obligation linking",
    ]


def test_the_question_149_was_filed_over_is_answerable_from_one_run_directory(checked):
    """Acceptance: for an obligation, its enumerated defects, how each was
    judged, and which surviving defect each recommendation came from — read
    from the run directory alone, and agreeing with the review."""
    review, _, directory, _ = checked
    trace = obligation_trace(directory, _TARGET)

    expected = next(s for s in review.defect_sets if s.obligation_id == _TARGET)
    assert trace.defect_set == expected
    assert [d.defect for d in trace.defects] == expected.defects
    assert len(trace.defects) == 2
    for defect in trace.defects:
        # Every defect was judged against the one test, by verdict or not at all.
        assert len(defect.verdicts) + len(defect.unjudged) == 1
        assert [v for v in review.pair_verdicts if v.defect_id == defect.defect.id] == (
            defect.verdicts
        )
    killed = [d for d in trace.defects if not d.survived]
    survived = [d for d in trace.defects if d.survived]
    assert len(killed) == 1 and "wrong number" in killed[0].defect.description
    assert len(survived) == 1
    # Each recommendation came from a surviving defect, and the review agrees.
    assert survived[0].recommendations
    assert not killed[0].recommendations
    recommended = {r.defect_id for d in trace.defects for r in d.recommendations}
    assert recommended == {
        r.defect_id
        for r in review.recommendations
        if r.defect_id in {d.id for d in expected.defects}
    }


def test_the_calls_about_one_obligation_come_from_the_run_directory_alone(checked):
    """#454's question, answered without passing the defect sets in."""
    review, _, directory, _ = checked
    alone = calls_about(directory, _TARGET)
    assert alone == calls_about(directory, _TARGET, review.defect_sets)
    mine = {d.id for s in review.defect_sets if s.obligation_id == _TARGET for d in s.defects}
    about_defects_only = [
        call
        for call in alone
        if not any(item["kind"] == "obligation" for item in call["subjects"]["items"])
    ]
    assert about_defects_only, "calls about the obligation's defects need the saved defect sets"
    for call in about_defects_only:
        assert {i["id"] for i in call["subjects"]["items"] if i["kind"] == "defect"} & mine


def test_saving_outputs_issues_no_model_call_and_moves_no_recording_key(
    loan_repo,  # noqa: F811
    tmp_path,
    monkeypatch,
):
    """Acceptance: the same run with outputs saved and with nothing saved asks
    for exactly the same requests, and produces the same review."""
    saved, _, directory, saving_client = _check(loan_repo, tmp_path, monkeypatch, "saved")
    unsaved, _, _, plain_client = _check(loan_repo, tmp_path, monkeypatch, "plain", runs=False)

    assert (directory / REVIEW_FILE).is_file()
    keys = Counter(call["key"] for call in saving_client.observed_calls)
    assert keys == Counter(call["key"] for call in plain_client.observed_calls)
    assert saved.to_canonical_json() == unsaved.to_canonical_json()


def test_a_failed_run_keeps_the_outputs_of_the_steps_before_the_failure(
    fixture_task_path, tmp_path
):
    client = client_finding_nothing()
    # The first call is unit classification; the second is synthesis.
    _fail_on_call(client, 2)
    runs = RunStore(tmp_path / "runs")
    with pytest.raises(LLMError):
        run_decompose(
            fixture_task_path,
            RunConfig(),
            ledger=LedgerStore(tmp_path / "ledger"),
            client=client,
            runs=runs,
            run_id="run-fails",
        )
    directory = runs.path_for("run-fails")
    assert read_stage_output(directory, "unit classification").claims
    assert read_stage_output(directory, "synthesis") is None
    synthesis_line = next(line for line in read_stages(directory) if line["name"] == "synthesis")
    assert synthesis_line["status"] == "failed" and synthesis_line["output"] is None
