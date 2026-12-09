"""Every `check` and `decompose` run writes a record of itself (#452).

These drive `run_check`, `run_decompose` and `main` and read the record back off
disk, rather than unit-testing the writer alone: a writer nothing calls would
pass a writer test.
"""

from __future__ import annotations

import json
import pathlib

import pytest

from acceptance.cli import main, run_check, run_decompose
from acceptance.config import RunConfig
from acceptance.llm import SERVED_FROM_RECORDING, LLMError, Mode
from acceptance.mutation.agent import AGENT_STAGE
from acceptance.mutation.descriptor import STAGE as DESCRIPTOR_STAGE
from acceptance.requirement.ledger import LedgerStore
from acceptance.requirement.synthesis import SYNTHESIS_STAGE
from acceptance.rerun import task_digest
from acceptance.review_store import ReviewStore
from acceptance.run_record import (
    DEFAULT_RUNS_ROOT,
    FORMAT_VERSION,
    RunStore,
)
from acceptance.runs import read_calls, read_run, render_footer
from acceptance.usage import render as render_usage
from acceptance.usage import render_per_label
from acceptance.usage import summarize as summarize_usage
from tests.support import RECORDED_TRANSCRIPTS, _corpus_config, client_finding_nothing

_FIXTURES = pathlib.Path(__file__).parent / "fixtures"


def _fail_on_call(client, n: int, stage: str | None = None) -> None:
    """Make the client's `n`th live completion raise `LLMError`."""
    inner = client._completion_fn
    seen = {"calls": 0}

    def completion_fn(**kwargs):
        seen["calls"] += 1
        if seen["calls"] == n:
            raise LLMError("the provider went away")
        return inner(**kwargs)

    client._completion_fn = completion_fn


def test_check_writes_a_record_holding_every_observed_call(git_repo, fixture_task_path, tmp_path):
    client = client_finding_nothing()
    runs = RunStore(tmp_path / "runs")

    review = run_check(
        fixture_task_path,
        git_repo["base"],
        git_repo["head"],
        RunConfig(),
        ReviewStore(tmp_path / "reviews"),
        client=client,
        run_id="run-check",
        runs=runs,
    )

    directory = runs.path_for("run-check")
    assert directory.is_dir()
    calls = read_calls(directory)
    assert calls, "the fixture task must make at least one model call"
    assert calls == client.observed_calls

    record = read_run(directory)
    assert record.format_version == FORMAT_VERSION
    assert record.command == "check"
    assert record.status == "completed"
    assert record.outcome == {"verdict": review.completion.verdict.value}
    assert record.error is None
    assert record.base == git_repo["base"]
    assert record.head == git_repo["head"]
    assert record.task_path == fixture_task_path
    text = pathlib.Path(fixture_task_path).read_text(encoding="utf-8")
    assert record.task_digest == task_digest(text)
    assert record.mode == "replay"
    assert record.run_config["model"] == RunConfig().model
    assert record.arguments["base"] == git_repo["base"]
    assert record.ended_at is not None and record.started_at <= record.ended_at
    # Run identity stays in the record and out of review state.
    assert "run-check" not in json.dumps(review.to_dict())


def test_decompose_writes_a_record_holding_every_observed_call(fixture_task_path, tmp_path):
    client = client_finding_nothing()
    runs = RunStore(tmp_path / "runs")

    result, _, run_id = run_decompose(
        fixture_task_path,
        RunConfig(),
        ledger=LedgerStore(tmp_path / "ledger"),
        client=client,
        runs=runs,
    )

    directory = runs.path_for(run_id)
    calls = read_calls(directory)
    assert calls
    assert calls == client.observed_calls
    record = read_run(directory)
    assert record.command == "decompose"
    assert record.status == "completed"
    assert record.outcome == {"obligation_count": len(result.obligations)}
    assert record.base is None and record.head is None


def test_a_run_failing_part_way_records_the_failure_and_the_calls_before_it(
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
    record = read_run(directory)
    assert record.status == "failed"
    assert record.error is not None
    assert record.error.type == "LLMError"
    assert record.error.message == "the provider went away"
    assert record.error.stage == SYNTHESIS_STAGE
    assert record.outcome is None
    assert record.ended_at is not None
    calls = read_calls(directory)
    assert len(calls) == 1
    assert calls == client.observed_calls


def test_a_failed_cli_run_prints_its_usage_from_the_record(
    git_repo, fixture_task_path, capsys, monkeypatch
):
    def failing_client(self, completion_fn=None):
        client = client_finding_nothing(model=self.model, seed=self.seed)
        _fail_on_call(client, 2)
        return client

    monkeypatch.setattr(RunConfig, "build_client", failing_client)

    exit_code = main(
        [
            "check",
            "--task",
            fixture_task_path,
            "--base",
            git_repo["base"],
            "--head",
            git_repo["head"],
        ]
    )

    assert exit_code == 1
    [directory] = list(DEFAULT_RUNS_ROOT.iterdir())
    record = read_run(directory)
    assert record.status == "failed"
    assert record.error.type == "LLMError"
    assert len(read_calls(directory)) == 1
    err = capsys.readouterr().err
    assert "model error: the provider went away" in err
    assert err.endswith(render_footer(directory) + "\n")


def _run_id_from(stderr: str) -> str:
    return next(line.split()[1] for line in stderr.splitlines() if line.startswith("run "))


@pytest.mark.parametrize("command", ["check", "decompose"])
def test_the_footer_is_rendered_from_the_record_and_matches_the_calls_made(
    git_repo, fixture_task_path, capsys, monkeypatch, command
):
    built = []

    def capturing_client(self, completion_fn=None):
        built.append(client_finding_nothing(model=self.model, seed=self.seed))
        return built[-1]

    monkeypatch.setattr(RunConfig, "build_client", capturing_client)
    args = {
        "check": ["check", "--task", fixture_task_path, "--base", git_repo["base"]],
        "decompose": ["decompose", "--task", fixture_task_path, "--mode", "replay"],
    }[command]

    assert main(args) == 0

    err = capsys.readouterr().err
    directory = DEFAULT_RUNS_ROOT / _run_id_from(err)
    footer = render_footer(directory)
    assert err.endswith(footer + "\n")
    # And the record says what the client observed: the footer the CLI printed
    # before #452, rendered off the client in memory, is the same text.
    observed = built[-1].observed_calls
    assert observed
    expected = render_usage(summarize_usage(observed))
    by_defect = render_per_label(observed, (DESCRIPTOR_STAGE, AGENT_STAGE), only_with=AGENT_STAGE)
    if by_defect:
        expected += "\n" + by_defect
    assert footer == expected


def test_the_footer_reads_the_record_not_the_client(
    git_repo, fixture_task_path, capsys, monkeypatch, stub_model
):
    """Discriminating: with nothing written to `calls.jsonl`, the footer shows a
    run with no calls, although the client made several."""
    from acceptance.run_record import RunRecorder

    monkeypatch.setattr(RunRecorder, "record_call", lambda self, call: None)

    assert main(["check", "--task", fixture_task_path, "--base", git_repo["base"]]) == 0

    err = capsys.readouterr().err
    assert err.endswith(render_usage(summarize_usage([])) + "\n")


def test_a_replayed_run_requests_only_keys_the_recorded_corpus_holds(tmp_path):
    """No recording key moves: a run replayed from the committed corpus asks for
    exactly the transcripts it holds, so writing the record orphans none."""
    config = _corpus_config(None, Mode.REPLAY)
    client = config.build_client()
    runs = RunStore(tmp_path / "runs")

    _, _, run_id = run_decompose(
        str(_FIXTURES / "synthesis" / "one-claim-two-things.md"),
        config,
        ledger=LedgerStore(tmp_path / "ledger"),
        client=client,
        runs=runs,
    )

    calls = read_calls(runs.path_for(run_id))
    assert calls
    assert all(call["served_from"] == SERVED_FROM_RECORDING for call in calls)
    held = {path.stem for path in RECORDED_TRANSCRIPTS.glob("*.json")}
    assert {call["key"] for call in calls} <= held
    assert [call["key"] for call in calls] == [call["key"] for call in client.observed_calls]


def test_the_run_directory_is_outside_the_transcript_cache():
    assert DEFAULT_RUNS_ROOT == pathlib.Path(".acceptance") / "runs"
    assert pathlib.Path(".acceptance/cache") not in DEFAULT_RUNS_ROOT.parents
