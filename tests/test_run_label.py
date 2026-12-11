"""Each run is labelled with what its task is (#492).

Driven through `run_check`, `run_decompose` and the read layer rather than the
label helper alone: a label call nothing makes would pass a unit test.
"""

from __future__ import annotations

import json
import pathlib
import tempfile

import pytest

from acceptance import cli
from acceptance.cli import run_check, run_decompose
from acceptance.config import DEFAULT_STAGE_MODELS, LABEL_MODEL, RunConfig
from acceptance.llm import SERVED_FROM_RECORDING, Mode, ModelClient, TranscriptStore
from acceptance.report import render_report
from acceptance.requirement.ledger import LedgerStore
from acceptance.requirement.task_file import parse_task_file
from acceptance.review_store import ReviewStore
from acceptance.run_label import LABEL_STAGE, MAX_LABEL_LENGTH, fallback_label, write_label
from acceptance.run_record import DEFAULT_RUNS_ROOT, RUN_FILE, RunStore
from acceptance.runs import Runs, read_calls, read_run, read_stage_output
from acceptance.stages import STAGES, stages_for
from tests.support import (
    DEFAULT_EMBEDDING_MODEL,
    client_dispatching,
    constant_embedding_fn,
)

LABEL = "Minimal fixture task for the CLI"


def _labelling(label: str = LABEL, capture: list | None = None) -> ModelClient:
    return client_dispatching({"_Label": {"label": label}}, capture=capture)


def _check(git_repo, task: str, tmp_path, client, run_id: str = "run-check", reviews=None):
    runs = RunStore(tmp_path / "runs")
    review = run_check(
        task,
        git_repo["base"],
        git_repo["head"],
        RunConfig(),
        ReviewStore(reviews or tmp_path / "reviews"),
        client=client,
        run_id=run_id,
        runs=runs,
    )
    return review, runs.path_for(run_id)


# --- a recorded run stores its label ------------------------------------------


def test_a_check_run_stores_its_label_in_run_json(git_repo, fixture_task_path, tmp_path):
    _, directory = _check(git_repo, fixture_task_path, tmp_path, _labelling())

    record = read_run(directory)
    assert record.status == "completed"
    assert record.label == LABEL
    # The call is in the run's record of model calls, under its own step.
    (call,) = [c for c in read_calls(directory) if c["stage"] == LABEL_STAGE]
    assert call["subjects"] == {"whole": "mandate", "items": []}
    lines = [json.loads(x) for x in (directory / "stages.jsonl").read_text().splitlines()]
    assert lines[-1]["name"] == LABEL_STAGE
    assert lines[-1]["calls"] == 1


def test_a_decompose_run_stores_its_label_in_run_json(fixture_task_path, tmp_path):
    runs = RunStore(tmp_path / "runs")
    _, _, run_id = run_decompose(
        fixture_task_path,
        RunConfig(),
        ledger=LedgerStore(tmp_path / "ledger"),
        client=_labelling(),
        runs=runs,
    )
    directory = runs.path_for(run_id)
    assert read_run(directory).label == LABEL
    assert [c["stage"] for c in read_calls(directory)].count(LABEL_STAGE) == 1
    assert read_stage_output(directory, LABEL_STAGE).label == LABEL


def test_the_label_step_runs_last_in_both_commands():
    assert STAGES[-1].name == LABEL_STAGE
    for command in ("check", "decompose"):
        assert stages_for(command)[-1].name == LABEL_STAGE


def test_the_label_runs_on_a_cheap_model_of_its_own():
    assert DEFAULT_STAGE_MODELS == {LABEL_STAGE: LABEL_MODEL}
    assert LABEL_MODEL == "anthropic/claude-haiku-5-5"
    client = RunConfig().build_client()
    assert client.model_for(LABEL_STAGE) == LABEL_MODEL
    # Every other stage keeps the run's model.
    assert client.model_for("synthesis") == RunConfig().model


# --- replay ------------------------------------------------------------------


def test_two_replays_of_a_run_give_the_same_label(fixture_task_path, tmp_path):
    store_root = tempfile.mkdtemp()
    recorder = client_dispatching({"_Label": {"label": LABEL}})
    recorder.store = TranscriptStore(store_root)

    labels = []
    runs = RunStore(tmp_path / "runs")
    for index, client in enumerate(
        [
            recorder,
            *(
                ModelClient(
                    model=recorder.model,
                    mode=Mode.REPLAY,
                    store=TranscriptStore(store_root),
                    embedding_model=DEFAULT_EMBEDDING_MODEL,
                    embedding_fn=constant_embedding_fn,
                )
                for _ in range(2)
            ),
        ]
    ):
        _, _, run_id = run_decompose(
            fixture_task_path,
            RunConfig(),
            ledger=LedgerStore(tmp_path / f"ledger-{index}"),
            client=client,
            runs=runs,
        )
        directory = runs.path_for(run_id)
        labels.append(read_run(directory).label)
        if index:
            (call,) = [c for c in read_calls(directory) if c["stage"] == LABEL_STAGE]
            assert call["served_from"] == SERVED_FROM_RECORDING
    assert labels == [LABEL, LABEL, LABEL]


# --- the label never reaches the review --------------------------------------


def test_the_stored_review_and_the_report_are_byte_identical_with_and_without_the_label(
    git_repo, fixture_task_path, tmp_path, monkeypatch
):
    with_label, dir_with = _check(
        git_repo, fixture_task_path, tmp_path / "a", _labelling("One label"), run_id="a"
    )
    other_label, _ = _check(
        git_repo, fixture_task_path, tmp_path / "b", _labelling("Another label"), run_id="b"
    )
    # "Without this change": the label step removed entirely.
    monkeypatch.setattr(cli, "_label_run", lambda *args, **kwargs: None)
    without, dir_without = _check(
        git_repo, fixture_task_path, tmp_path / "c", _labelling(), run_id="c"
    )
    assert read_run(dir_with).label == "One label"
    assert read_run(dir_without).label is None

    serialized = {ReviewStore.serialize(r) for r in (with_label, other_label, without)}
    assert len(serialized) == 1
    assert len({render_report(r) for r in (with_label, other_label, without)}) == 1
    stored = {
        p.read_bytes()
        for p in (
            tmp_path / "a" / "reviews",
            tmp_path / "b" / "reviews",
            tmp_path / "c" / "reviews",
        )
        for p in p.rglob("*.json")
    }
    assert len(stored) == 1
    assert (dir_with / "review.json").read_bytes() == (dir_without / "review.json").read_bytes()
    for review in (with_label, other_label):
        text = json.dumps(review.to_dict())
        assert "One label" not in text and "Another label" not in text
        assert LABEL_STAGE not in text


# --- failure -----------------------------------------------------------------


def test_a_failed_label_call_leaves_the_run_completed_with_the_fallback(
    git_repo, fixture_task_path, tmp_path
):
    # No `_Label` answer: the double raises on the label call.
    client = client_dispatching({})
    client._completion_fn = _raising_on_label(client._completion_fn)
    review, directory = _check(git_repo, fixture_task_path, tmp_path, client)

    record = read_run(directory)
    assert record.status == "completed"
    assert record.outcome == {"verdict": review.completion.verdict.value}
    assert record.label is None
    saved = read_stage_output(directory, LABEL_STAGE)
    assert saved.label is None and "provider went away" in saved.failure

    (entry,) = Runs(directory.parent).list_runs().runs
    assert entry.label.source == "task sentence"
    assert entry.label.text == (
        "Minimal fixture task used to exercise the `acceptance check` CLI in tests."
    )
    assert entry.label.task_file == "minimal_task.md"


def _raising_on_label(inner):
    def completion_fn(**kwargs):
        if kwargs["response_format"]["json_schema"]["name"] == "_Label":
            raise ConnectionError("the provider went away")
        return inner(**kwargs)

    return completion_fn


# --- what the call is given --------------------------------------------------


def test_the_call_is_given_the_task_section_as_typed_fields_not_markdown():
    capture: list = []
    parsed = parse_task_file(
        "# Task\nAdd coupon codes.\nSAVE10 takes 10% off.\n\n"
        "A second paragraph.\n\n## Scope exclusions\n- No CLI change.\n"
    )
    assert write_label(parsed, _labelling(capture=capture)) == LABEL
    (sent,) = capture
    assert "[1] Add coupon codes. SAVE10 takes 10% off." in sent["prompt"]
    assert "[2] A second paragraph." in sent["prompt"]
    assert "# Task" not in sent["prompt"]
    assert "No CLI change" not in sent["prompt"]


def test_no_call_is_made_for_a_task_file_with_no_task_section():
    capture: list = []
    assert write_label(parse_task_file("## Notes\nNothing.\n"), _labelling(capture=capture)) is None
    assert capture == []


@pytest.mark.parametrize(
    ("answer", "stored"),
    [
        ('"Coupon codes with a capped discount."', "Coupon codes with a capped discount"),
        ("  Coupon\n codes  ", "Coupon codes"),
    ],
)
def test_the_answer_is_stored_on_one_line_without_quotes_or_a_full_stop(answer, stored):
    assert write_label(parse_task_file("# Task\nX.\n"), _labelling(answer)) == stored


def test_an_overlong_answer_is_shortened():
    label = write_label(parse_task_file("# Task\nX.\n"), _labelling("word " * 60))
    assert len(label) <= MAX_LABEL_LENGTH and label.endswith("…")


# --- the read layer's fallback for old runs ----------------------------------


def _old_run(
    root: pathlib.Path, run_id: str, task_text: str | None, task_path="task.md", label=None
):
    directory = root / run_id
    (directory / "outputs").mkdir(parents=True)
    (directory / RUN_FILE).write_text(
        json.dumps(
            {
                "run_id": run_id,
                "command": "check",
                "mode": "replay",
                "status": "completed",
                "task_path": task_path,
                "started_at": "2026-12-01T10:00:00+00:00",
                "label": label,
            }
        )
    )
    if task_text is not None:
        (directory / "outputs" / "input-reading.json").write_text(
            json.dumps(
                {
                    "stage": "input reading",
                    "output": {"task_text": task_text, "declaration_text": None},
                    "partitions": [],
                    "prefilters": [],
                }
            )
        )
    return directory


def test_an_old_run_shows_its_first_task_sentence_shortened_and_nothing_is_written(tmp_path):
    long = "Add coupon codes to the invoice " + "and much more " * 10 + "here. Second."
    directory = _old_run(tmp_path, "old", "# Task\n" + long + "\n")
    before = (directory / RUN_FILE).read_bytes()

    (entry,) = Runs(tmp_path).list_runs().runs
    assert entry.label.source == "task sentence"
    assert entry.label.text.startswith("Add coupon codes to the invoice")
    assert entry.label.text.endswith("…") and len(entry.label.text) <= MAX_LABEL_LENGTH
    assert Runs(tmp_path).summary("old").label == entry.label
    assert (directory / RUN_FILE).read_bytes() == before


def test_an_old_run_with_no_task_section_or_no_saved_text_shows_its_file_name(tmp_path):
    _old_run(tmp_path, "no-task-section", "## Notes\nnothing\n", task_path="a/notes.md")
    _old_run(tmp_path, "no-outputs", None, task_path="b/current-task.md")
    labels = {e.run.run_id: e.label for e in Runs(tmp_path).list_runs().runs}
    assert labels["no-task-section"].model_dump() == {
        "text": "notes.md",
        "source": "file name",
        "task_file": "notes.md",
    }
    assert labels["no-outputs"].text == "current-task.md"


def test_fallback_label_reads_only_the_task_section():
    assert fallback_label("## Scope exclusions\n- x\n") is None
    assert fallback_label("# Task\nFirst one. Second one.\n") == "First one."
    assert fallback_label(None) is None


# --- the CLI reaches it through the same read layer --------------------------


def test_acceptance_runs_shows_the_label_as_text_and_json(
    git_repo, fixture_task_path, tmp_path, capsys
):
    # `acceptance runs` reads `.acceptance/runs/` under the current directory,
    # which `git_repo` has made the repository.
    run_check(
        fixture_task_path,
        git_repo["base"],
        git_repo["head"],
        RunConfig(),
        ReviewStore(tmp_path / "reviews"),
        client=_labelling(),
        run_id="labelled",
        runs=RunStore(DEFAULT_RUNS_ROOT),
    )

    assert cli.main(["runs", "--json"]) == 0
    listing = json.loads(capsys.readouterr().out)
    (entry,) = listing["runs"]
    assert entry["label"] == {"text": LABEL, "source": "model", "task_file": "minimal_task.md"}

    assert cli.main(["runs"]) == 0
    assert f"{LABEL}  ({fixture_task_path})" in capsys.readouterr().out

    assert cli.main(["run", "labelled"]) == 0
    assert f"task:        {LABEL}  ({fixture_task_path})" in capsys.readouterr().out


# --- searching by label (#502) -------------------------------------------------


def _labelled_runs(root: pathlib.Path) -> None:
    # A stored label, an old run whose label is its first task sentence, and a
    # run about something else. All three share one task file name, so the path
    # cannot tell them apart.
    _old_run(root, "stored", None, task_path="current-task.md", label="Coupon codes with a cap")
    _old_run(root, "fallback", "# Task\nAccept COUPON codes at checkout.\n", "current-task.md")
    _old_run(root, "other", None, task_path="current-task.md", label="Late fee on overdue invoices")


def test_the_task_filter_matches_the_label_as_listed_case_ignored(tmp_path):
    _labelled_runs(tmp_path)
    runs = Runs(tmp_path)
    found = {e.run.run_id for e in runs.list_runs(task="coupon").runs}
    assert found == {"stored", "fallback"}
    assert {e.run.run_id for e in runs.list_runs(task="LATE FEE").runs} == {"other"}
    assert runs.list_runs(task="refund").runs == []
    # The path still matches as before.
    assert len(runs.list_runs(task="current-task").runs) == 3


def test_acceptance_runs_task_finds_runs_by_label(tmp_path, monkeypatch, capsys):
    # `acceptance runs` reads `.acceptance/runs/` under the current directory.
    _labelled_runs(tmp_path / DEFAULT_RUNS_ROOT)
    monkeypatch.chdir(tmp_path)

    assert cli.main(["runs", "--task", "coupon", "--json"]) == 0
    listing = json.loads(capsys.readouterr().out)
    assert {entry["run"]["run_id"] for entry in listing["runs"]} == {"stored", "fallback"}
