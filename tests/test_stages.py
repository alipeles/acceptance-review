"""Every step of a run is named and timed, including those that call no model (#453).

These drive `run_check`, `run_decompose` and `run_review` and read
`stages.jsonl` and `calls.jsonl` back off disk, for `test_run_record.py`'s
reason: a timer nothing calls would pass a timer test.
"""

from __future__ import annotations

import inspect
import json
import time
from contextlib import contextmanager
from datetime import datetime
from itertools import pairwise
from pathlib import Path

import pytest

from acceptance import pipeline
from acceptance.change.diff import extract_change_set
from acceptance.cli import run_check, run_decompose
from acceptance.config import RunConfig
from acceptance.llm import SERVED_FROM_RECORDING, Mode, TranscriptStore
from acceptance.requirement.ledger import LedgerStore
from acceptance.review_store import ReviewStore
from acceptance.run_record import RunStore
from acceptance.runs import read_calls, read_run, read_stages
from acceptance.stages import (
    CHECK,
    DECOMPOSE,
    STAGES,
    StageLog,
    call_label_order,
    stage_for_call,
    stages_for,
)
from acceptance.usage import _PIPELINE_ORDER, summarize
from tests.support import client_dispatching, client_finding_nothing

# Four obligations, so defect enumeration — one call per obligation, sent side
# by side — has several calls in flight at once.
_FOUR_OBLIGATIONS = {
    "_Decomposition": {
        "obligations": [
            {
                "id": f"obligation-{n}",
                "description": f"The CLI parses this file without error, case {n}",
                "type": "functional",
                "importance": "normal",
                "explicit": True,
                "observable_behavior": f"parsing succeeds in case {n}",
                "source_quote": "The CLI parses this file without error.",
            }
            for n in range(4)
        ],
        "open_questions": [],
        "requirement_dispositions": [],
    }
}

_SLEEP = 0.3


def _check(client, git_repo, task, tmp_path, runs, run_id="run", declaration=None):
    return run_check(
        task,
        git_repo["base"],
        git_repo["head"],
        RunConfig(),
        ReviewStore(tmp_path / "reviews"),
        client=client,
        run_id=run_id,
        runs=runs,
        declaration=declaration,
    )


def _sleeping_on(client, schema: str, seconds: float) -> None:
    """Make every call answering `schema` take `seconds` of wall clock."""
    inner = client._completion_fn

    def completion_fn(**kwargs):
        if kwargs["response_format"]["json_schema"]["name"] == schema:
            time.sleep(seconds)
        return inner(**kwargs)

    client._completion_fn = completion_fn


def _at(timestamp: str) -> datetime:
    return datetime.fromisoformat(timestamp)


def _by_name(lines: list[dict]) -> dict[str, dict]:
    return {line["name"]: line for line in lines}


# --- every step, once, in order ---------------------------------------------


def test_every_check_step_appears_once_in_execution_order(git_repo, fixture_task_path, tmp_path):
    runs = RunStore(tmp_path / "runs")
    _check(client_finding_nothing(), git_repo, fixture_task_path, tmp_path, runs)

    lines = read_stages(runs.path_for("run"))
    assert [line["name"] for line in lines] == [stage.name for stage in stages_for(CHECK)]
    # Including the steps that call no model.
    kinds = {line["kind"] for line in lines}
    assert {"local", "model", "sandboxed tests"} <= kinds
    for line in lines:
        assert line["status"] == "completed"
        assert line["seconds"] >= 0
        assert _at(line["started_at"]) <= _at(line["ended_at"])
    # In execution order: each step starts after the one before it ended.
    for before, after in pairwise(lines):
        assert _at(before["ended_at"]) <= _at(after["started_at"])


def test_every_decompose_step_appears_once_in_execution_order(fixture_task_path, tmp_path):
    runs = RunStore(tmp_path / "runs")
    _, _, run_id = run_decompose(
        fixture_task_path,
        RunConfig(),
        ledger=LedgerStore(tmp_path / "ledger"),
        client=client_finding_nothing(),
        runs=runs,
    )

    lines = read_stages(runs.path_for(run_id))
    assert [line["name"] for line in lines] == [stage.name for stage in stages_for(DECOMPOSE)]


def test_a_step_records_what_it_was_given_and_produced_with_nouns(
    git_repo, fixture_task_path, tmp_path
):
    runs = RunStore(tmp_path / "runs")
    client = client_dispatching(_FOUR_OBLIGATIONS)
    _check(client, git_repo, fixture_task_path, tmp_path, runs)

    lines = _by_name(read_stages(runs.path_for("run")))
    assert lines["synthesis"]["produced"] == {"count": 4, "noun": "obligations"}
    assert lines["obligation linking"]["given"] == {"count": 4, "noun": "obligations"}
    assert lines["defect enumeration"]["given"] == {"count": 4, "noun": "obligations"}
    assert lines["defect enumeration"]["produced"] == {"count": 0, "noun": "defects"}
    assert lines["unit classification"]["produced"]["noun"] == "claims"
    assert lines["verdict"]["produced"] == {"count": 1, "noun": "verdicts"}


def _spy_on_pipeline_functions(monkeypatch, log: StageLog) -> set[str]:
    """Wrap every function `pipeline.py` calls by module-level name so that
    calling one while no step is running fails.

    Read off the module's own namespace, not listed here: a step added to
    `run_review` is a call to some function, and that function is wrapped
    whether or not anyone remembered to add it to a list.
    """
    called: set[str] = set()
    for name, value in list(vars(pipeline).items()):
        if not inspect.isfunction(value) or value is pipeline.run_review:
            continue
        if not (value.__module__ or "").startswith("acceptance"):
            continue

        def spy(*args, __name=name, __inner=value, **kwargs):
            if log.current is None:
                raise AssertionError(
                    f"run_review called {__name} outside any step: wrap it in "
                    "`log.stage(...)` and add the step to `acceptance.stages.STAGES`"
                )
            called.add(__name)
            return __inner(*args, **kwargs)

        monkeypatch.setattr(pipeline, name, spy)
    return called


def _run_review(git_repo, task_path, log: StageLog, client=None):
    change_set = extract_change_set(Path(git_repo["path"]), git_repo["base"], git_repo["head"])
    return pipeline.run_review(
        task_text=Path(task_path).read_text(encoding="utf-8"),
        change_set=change_set,
        repo=Path(git_repo["path"]),
        client=client or client_finding_nothing(),
        reviewed_revision=git_repo["head"],
        declaration_text=_DECLARATION,
        stages=log,
    )


_DECLARATION = """# Builder declaration

## Mandate as understood
The CLI parses the task file.

## Implementation summary
Nothing changed.

## Scope exclusions
None.

## Assumptions
None.

## Changed components
None.

## Test evidence
None.

## Regression evidence
None.

## Known limitations
None.

## Additional behavioral changes
None.
"""


def test_a_step_added_to_run_review_without_a_stage_fails(git_repo, fixture_task_path, monkeypatch):
    """Every function `run_review` calls is called while a named step is open.

    A step added to the pipeline outside `log.stage(...)` makes this fail, and
    one added inside it under a name `STAGES` does not hold raises `KeyError`
    from `StageLog.stage`; either way a step cannot be added untimed.
    """
    log = StageLog()
    called = _spy_on_pipeline_functions(monkeypatch, log)

    _run_review(git_repo, fixture_task_path, log)

    # Not vacuous: the steps that call no model, and both sides of the
    # declaration branch's work, went through the spies.
    assert {
        "parse_task_file",
        "discover_tests",
        "derive_support",
        "extract_test_evidence",
        "parse_declaration",
        "compare_declaration",
        "derive_verdict",
    } <= called
    assert [line["name"] for line in log.lines] == [
        stage.name for stage in STAGES if stage.name in {line["name"] for line in log.lines}
    ]


def test_the_step_guard_catches_a_call_made_outside_every_step(
    git_repo, fixture_task_path, monkeypatch
):
    """The guard above discriminates: with test discovery's step removed, the
    call it wrapped is made outside any step, and the guard says so."""
    log = StageLog()
    _spy_on_pipeline_functions(monkeypatch, log)
    real_stage = StageLog.stage

    @contextmanager
    def without_discovery(self, name):
        if name == "test discovery":

            class _Untimed:
                def given(self, count):
                    pass

                def produced(self, count):
                    pass

            yield _Untimed()
            return
        with real_stage(self, name) as step:
            yield step

    monkeypatch.setattr(StageLog, "stage", without_discovery)

    with pytest.raises(AssertionError, match="discover_tests outside any step"):
        _run_review(git_repo, fixture_task_path, log)


def test_a_step_name_not_in_the_stage_list_is_refused():
    with pytest.raises(KeyError), StageLog().stage("a step nobody listed"):
        pass


# --- wall clock against summed call time ------------------------------------


def test_concurrent_calls_record_wall_clock_and_summed_call_seconds_apart(
    git_repo, fixture_task_path, tmp_path
):
    runs = RunStore(tmp_path / "runs")
    client = client_dispatching(_FOUR_OBLIGATIONS)
    _sleeping_on(client, "_Enumeration", _SLEEP)

    _check(client, git_repo, fixture_task_path, tmp_path, runs)

    enumeration = _by_name(read_stages(runs.path_for("run")))["defect enumeration"]
    assert enumeration["calls"] == 4
    # Four calls of 0.3s each, sent side by side: their sum is at least 1.2s,
    # while the clock moved by about one call's worth.
    assert enumeration["call_seconds"] >= 4 * _SLEEP
    assert enumeration["seconds"] >= _SLEEP
    assert enumeration["seconds"] < 3 * _SLEEP
    assert enumeration["call_seconds"] > 1.5 * enumeration["seconds"]


# --- a step that did nothing ------------------------------------------------


def test_a_step_that_did_nothing_is_recorded_with_its_reason(git_repo, fixture_task_path, tmp_path):
    runs = RunStore(tmp_path / "runs")
    review = _check(client_finding_nothing(), git_repo, fixture_task_path, tmp_path, runs)

    lines = _by_name(read_stages(runs.path_for("run")))
    assert lines["declaration comparison"]["skipped_because"] == "no declaration was supplied"
    assert lines["open-question judgment"]["skipped_because"] == "no open questions were raised"
    assert review.execution_decision is not None and not review.execution_decision.run
    assert lines["execution tier"]["skipped_because"] == review.execution_decision.reason
    # A step that did its work carries no reason.
    assert lines["test discovery"]["skipped_because"] is None


def test_a_supplied_declaration_is_compared_rather_than_skipped(
    git_repo, fixture_task_path, tmp_path
):
    declaration = tmp_path / "declaration.md"
    declaration.write_text(_DECLARATION, encoding="utf-8")
    runs = RunStore(tmp_path / "runs")
    _check(
        client_finding_nothing(),
        git_repo,
        fixture_task_path,
        tmp_path,
        runs,
        declaration=str(declaration),
    )

    line = _by_name(read_stages(runs.path_for("run")))["declaration comparison"]
    assert line["skipped_because"] is None
    assert line["calls"] == 1


# --- every call inside the step that made it --------------------------------


def test_every_call_falls_inside_the_span_of_the_step_it_names(
    git_repo, fixture_task_path, tmp_path
):
    runs = RunStore(tmp_path / "runs")
    client = client_dispatching(_FOUR_OBLIGATIONS)
    _sleeping_on(client, "_Enumeration", 0.05)
    _check(client, git_repo, fixture_task_path, tmp_path, runs)

    directory = runs.path_for("run")
    lines = _by_name(read_stages(directory))
    calls = read_calls(directory)
    assert len(calls) > 4
    for call in calls:
        stage = stage_for_call(call["stage"])
        assert stage is not None, f"no step names the call label {call['stage']!r}"
        span = lines[stage.name]
        assert _at(span["started_at"]) <= _at(call["started_at"])
        assert _at(call["ended_at"]) <= _at(span["ended_at"])
    # And each step counted exactly the calls placed inside it.
    for name, line in lines.items():
        named = [c for c in calls if (s := stage_for_call(c["stage"])) and s.name == name]
        assert line["calls"] == len(named), name


# --- a failure names the step it happened in --------------------------------


def test_a_failure_in_a_step_without_a_model_call_names_that_step(
    git_repo, fixture_task_path, tmp_path, monkeypatch
):
    """Under the old rule this would have named defect enumeration, the stage of
    the last call started before discovery raised."""

    def broken(*args, **kwargs):
        raise RuntimeError("discovery broke")

    monkeypatch.setattr(pipeline, "discover_tests", broken)
    runs = RunStore(tmp_path / "runs")

    with pytest.raises(RuntimeError, match="discovery broke"):
        _check(client_dispatching(_FOUR_OBLIGATIONS), git_repo, fixture_task_path, tmp_path, runs)

    directory = runs.path_for("run")
    assert read_run(directory).error.stage == "test discovery"
    last = read_stages(directory)[-1]
    assert last["name"] == "test discovery"
    assert last["status"] == "failed"


# --- recorded seconds, kept beside the recording ----------------------------


def _transcripts(root: Path) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in sorted(root.glob("*.json"))}


def _record_decompose(task: str, root: Path, tmp_path: Path, runs: RunStore | None = None):
    client = client_finding_nothing()
    client.store = TranscriptStore(root)
    return run_decompose(
        task, RunConfig(), ledger=LedgerStore(tmp_path / "ledger"), client=client, runs=runs
    )


def test_a_replayed_run_reports_recorded_seconds_and_the_transcripts_are_untouched(
    fixture_task_path, tmp_path, monkeypatch
):
    root = tmp_path / "transcripts"
    _record_decompose(fixture_task_path, root, tmp_path)
    recorded = _transcripts(root)
    assert recorded
    sidecars = sorted(root.glob("*.seconds"))
    assert {path.name.removesuffix(".seconds") for path in sidecars} == {
        name.removesuffix(".json") for name in recorded
    }

    # The same recording made with no sidecar at all, as before #453: the
    # transcripts are byte-identical, so nothing about timing reached them.
    monkeypatch.setattr(TranscriptStore, "write_seconds", lambda self, key, seconds: None)
    before_sidecars = tmp_path / "before"
    _record_decompose(fixture_task_path, before_sidecars, tmp_path)
    monkeypatch.undo()
    assert _transcripts(before_sidecars) == recorded
    assert not list(before_sidecars.glob("*.seconds"))

    # Replay, with a client that cannot make a live call.
    replaying = client_finding_nothing()
    replaying.store = TranscriptStore(root)
    replaying.mode = Mode.REPLAY

    def no_live_call(**kwargs):
        raise AssertionError("a replayed run made a live call")

    replaying._completion_fn = no_live_call
    runs = RunStore(tmp_path / "runs")
    _, _, run_id = run_decompose(
        fixture_task_path,
        RunConfig(),
        ledger=LedgerStore(tmp_path / "ledger"),
        client=replaying,
        runs=runs,
    )

    calls = read_calls(runs.path_for(run_id))
    assert calls
    for call in calls:
        assert call["served_from"] == SERVED_FROM_RECORDING
        assert call["seconds"] is None
        sidecar = json.loads((root / f"{call['key']}.seconds").read_text())
        assert call["recorded_seconds"] == sidecar["recorded_seconds"]
        assert isinstance(call["recorded_seconds"], float)
    assert _transcripts(root) == recorded
    # And the step that made them sums what they took when recorded.
    linked = [line for line in read_stages(runs.path_for(run_id)) if line["calls"]]
    assert linked and all(line["recorded_call_seconds"] is not None for line in linked)
    assert all(line["call_seconds"] is None for line in linked)


def test_a_recording_older_than_the_sidecar_shows_no_recorded_time(fixture_task_path, tmp_path):
    root = tmp_path / "transcripts"
    _record_decompose(fixture_task_path, root, tmp_path)
    for sidecar in root.glob("*.seconds"):
        sidecar.unlink()

    replaying = client_finding_nothing()
    replaying.store = TranscriptStore(root)
    replaying.mode = Mode.REPLAY
    runs = RunStore(tmp_path / "runs")
    _, _, run_id = run_decompose(
        fixture_task_path,
        RunConfig(),
        ledger=LedgerStore(tmp_path / "ledger"),
        client=replaying,
        runs=runs,
    )

    calls = read_calls(runs.path_for(run_id))
    assert calls and all(call["recorded_seconds"] is None for call in calls)


# --- the footer's order comes from the stage list ---------------------------


def test_the_footer_order_is_the_stage_lists_call_labels():
    assert _PIPELINE_ORDER == call_label_order()
    position = {label: i for i, label in enumerate(_PIPELINE_ORDER)}
    step_of = [
        STAGES.index(stage_for_call(label)) for label in _PIPELINE_ORDER if stage_for_call(label)
    ]
    assert step_of == sorted(step_of)
    # Reordering the steps reorders the footer: linking runs before coverage.
    usage = summarize(
        [
            {"stage": "coverage classification", "served_from": "provider"},
            {"stage": "obligation linking", "served_from": "provider"},
        ]
    )
    assert [stage.stage for stage in usage.stages] == [
        "obligation linking",
        "coverage classification",
    ]
    assert position["obligation linking"] < position["coverage classification"]


def test_each_call_label_belongs_to_exactly_one_step():
    labels = [label for stage in STAGES for label in stage.calls]
    assert len(labels) == len(set(labels))
    names = [stage.name for stage in STAGES]
    assert len(names) == len(set(names))
