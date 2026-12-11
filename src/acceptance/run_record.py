"""The run record: what one `check` or `decompose` run was, and what it called (#452).

Each run writes `.acceptance/runs/<run id>/`, named by the id `new_run_id`
already mints:

- `run.json` says what the run was — the command and its arguments, the task
  file, the revisions, the mode, the model configuration, the tool's version,
  when it started and ended, the run it continues, and how it ended. It is
  rewritten whole at each change (written to a temporary file and renamed), so a
  reader never sees half of one. It also names the process writing the run and
  the step the run most recently began (#463), which is how a reader tells a
  run in progress from one whose process died without recording an end.
- `calls.jsonl` holds one line per model call, appended as each call completes,
  in the order `ModelClient.observed_calls` holds them and with the same fields,
  including `subjects`, what the call was asked about (#454,
  `acceptance.call_subjects`).
  Appending as the run goes is what leaves a record of a run that fails or is
  interrupted part-way.

- `stages.jsonl` holds one line per step of the run, appended as each step
  ends (#453): see `acceptance.stages`.

- `outputs/<step>.json` holds what each step produced, written as the step ends
  (#455): see `acceptance.stage_outputs`. Its line in `stages.jsonl` names the
  file and the earlier steps whose outputs it read.
- `review.json` is the `Review` a `check` run produced, byte for byte what the
  run wrote to the review store. That store keeps one review per revision and a
  rerun overwrites it; this copy is kept per run, so a rerun erases nothing.
- `decompose-result.json` is a `decompose` run's `DecomposeResult`.

Later work adds fields to these (#454, #455). A reader branches on `format_version` (#456), so a change
that a reader of the current version would misread must raise it. Adding a
field does not.

This module only writes. `acceptance.runs` is the one module that reads run
directories back (#456); every surface — the CLI, the viewer — goes through it.

**Nothing here enters review state, the stored review or the rendered report.**
Time, cost and run identity vary between two runs over the same input, so a
byte-identical rerun (M0.5) is impossible if any of it does. The directory sits
outside `.acceptance/cache/`, so clearing recordings keeps run history.
"""

from __future__ import annotations

import json
import os
import socket
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from acceptance.llm import ModelClient
from acceptance.serialization import canonical_json
from acceptance.stage_outputs import (
    ObservedRecord,
    StageOutputFile,
)
from acceptance.stages import STAGE_BY_NAME, StageLog, output_file
from acceptance.usage import RunTotals
from acceptance.usage import summarize as summarize_usage

FORMAT_VERSION = 1

DEFAULT_RUNS_ROOT = Path(".acceptance") / "runs"
RUN_FILE = "run.json"
CALLS_FILE = "calls.jsonl"
STAGES_FILE = "stages.jsonl"
REVIEW_FILE = "review.json"
DECOMPOSE_RESULT_FILE = "decompose-result.json"

_DISTRIBUTION = "acceptance-tool"

RunStatus = Literal["running", "completed", "failed", "interrupted"]


def tool_version() -> str:
    """The installed version of this tool, or `unknown` when it is not installed."""
    try:
        return metadata.version(_DISTRIBUTION)
    except metadata.PackageNotFoundError:
        return "unknown"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class RunError(BaseModel):
    """How a failed run failed: the exception, its message, and where it was."""

    type: str
    message: str
    # The step (`acceptance.stages.STAGES`) that was running when the exception
    # left it, or None when it failed outside every step.
    stage: str | None = None


class StageStarted(BaseModel):
    """The step a run most recently began, and when (#463).

    A step's line reaches `stages.jsonl` only when the step ends, so without
    this a reader could not tell which step a run in progress is in, nor, for
    a run whose process died, the last step it reached.
    """

    name: str
    started_at: str


class RunRecord(BaseModel):
    """`run.json`. Extra fields are kept on read so a newer record still loads."""

    model_config = ConfigDict(extra="allow")

    format_version: int = FORMAT_VERSION
    run_id: str
    command: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    task_path: str | None = None
    task_digest: str | None = None
    # Resolved revisions; `head` is `<working-tree>` for a working-tree review.
    # None until resolved, and for a command that has none (`decompose`).
    base: str | None = None
    head: str | None = None
    mode: str
    run_config: dict[str, Any] = Field(default_factory=dict)
    tool_version: str = Field(default_factory=tool_version)
    started_at: str = Field(default_factory=_now)
    ended_at: str | None = None
    continues: str | None = None
    status: RunStatus = "running"
    # A completed run's result: `{"verdict": ...}` for `check`,
    # `{"obligation_count": n}` for `decompose`.
    outcome: dict[str, Any] | None = None
    error: RunError | None = None
    # The run's model-call figures, written when the run ends (#456), so the
    # list of runs reads them from this file alone. Summed by `usage.summarize`
    # over the calls the run appended to `calls.jsonl`, the same code the footer
    # uses. None while the run is going, and in a record written before #456.
    totals: RunTotals | None = None
    # The process writing the record and the machine it runs on (#463), so a
    # reader can tell a run still going from one whose process died without
    # recording an end. None in a record written before #463, which a reader
    # must not mistake for this process's id: neither has a default that
    # names the reading process.
    pid: int | None = None
    host: str | None = None
    # The step the run most recently began (#463). Rewritten as each step
    # starts and left in place when the run ends, so it also names the last
    # step a run reached. None before the first step, and before #463.
    current_stage: StageStarted | None = None
    # A few words saying what the task is, written by the model at the end of
    # the run (#492, `acceptance.run_label`). None while the run is going, when
    # the label call failed or had no Task section to read, and in a record
    # written before #492; the read layer then computes a fallback, and nothing
    # is written back. Run identity, so never in review state.
    label: str | None = None


class RunStore:
    """Run directories under `root`, one per run id."""

    def __init__(self, root: Path | str = DEFAULT_RUNS_ROOT) -> None:
        self.root = Path(root)

    def path_for(self, run_id: str) -> Path:
        return self.root / run_id


class RunRecorder:
    """Writes one run's directory as the run goes.

    Built by `record_run`, which is how the pipeline entry points use it. A
    recorder with no store writes nothing, so a caller that keeps no history
    (the benchmark, most tests) runs the same code path.
    """

    def __init__(
        self, store: RunStore | None, record: RunRecord, client: ModelClient | None = None
    ) -> None:
        self.record = record
        self.directory = store.path_for(record.run_id) if store is not None else None
        self._lock = threading.Lock()
        # Every call appended to `calls.jsonl`, kept so the run's totals can be
        # written to `run.json` when it ends.
        self._calls: list[dict[str, Any]] = []
        # Partition and prefilter records are read off the client, from where
        # its lists stood when the run began, so a client shared by two runs
        # does not credit one run with the other's.
        self._client = client
        self._partitions_seen = len(client.observed_partitions) if client is not None else 0
        self._prefilters_seen = len(client.observed_prefilters) if client is not None else 0
        # Every step of the run, timed; each finished step's line is appended to
        # `stages.jsonl`, and its output to `outputs/` (#455). Model calls are
        # attributed to the step running when they complete. With no directory,
        # outputs are not serialized at all.
        self.stages = StageLog(
            sink=self._record_stage,
            output_sink=self._record_output if self.directory is not None else None,
            start_sink=self._record_stage_start if self.directory is not None else None,
        )
        if self.directory is not None:
            # Who is writing this run, so a reader can tell whether it is still
            # going (#463). Only a recorder that writes sets it.
            self.record = self.record.model_copy(
                update={"pid": os.getpid(), "host": socket.gethostname()}
            )
            if self.directory.exists():
                # A collision means something minted one id twice; history is
                # append-only, so that is an error rather than a clobber.
                raise FileExistsError(f"run record already written for run {record.run_id}")
            self.directory.mkdir(parents=True)
            (self.directory / CALLS_FILE).touch()
            (self.directory / STAGES_FILE).touch()
            self._write_run()

    def note(self, **fields: Any) -> None:
        """Set fields of `run.json` learned part-way, such as the task digest."""
        self.record = self.record.model_copy(update=fields)
        self._write_run()

    def record_call(self, call: Mapping[str, Any]) -> None:
        """Append one observed call to `calls.jsonl`."""
        self.stages.note_call(call)
        with self._lock:
            self._calls.append(dict(call))
        self._append(CALLS_FILE, call)

    def _record_stage(self, line: Mapping[str, Any]) -> None:
        self._append(STAGES_FILE, line)

    def _record_stage_start(self, name: str, started_at: str) -> None:
        """Name the step the run has just begun in `run.json` (#463)."""
        self.note(current_stage=StageStarted(name=name, started_at=started_at))

    def _record_output(self, name: str, output: BaseModel) -> None:
        """Write one finished step's output to `outputs/<step>.json`.

        Canonical JSON, like every other persisted record, so two runs that
        produced the same output wrote the same bytes. Reads only what the step
        handed over and what the client already observed: no model call.
        """
        labels = set(STAGE_BY_NAME[name].calls)
        partitions, prefilters = [], []
        if self._client is not None and labels:
            partitions = [
                ObservedRecord(label=label, record=record)
                for label, record in self._client.observed_partitions[self._partitions_seen :]
                if label in labels
            ]
            prefilters = [
                ObservedRecord(label=label, record=record)
                for label, record in self._client.observed_prefilters[self._prefilters_seen :]
                if label in labels
            ]
        envelope = StageOutputFile(
            stage=name,
            output=output.model_dump(mode="json"),
            partitions=partitions,
            prefilters=prefilters,
        )
        self.save(output_file(name), canonical_json(envelope.model_dump(mode="json")) + "\n")

    def save(self, name: str, text: str) -> None:
        """Write `text` to `name` in the run directory, whole (temporary file, then rename)."""
        if self.directory is None:
            return
        path = self.directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        staging = path.with_name(path.name + ".tmp")
        staging.write_text(text, encoding="utf-8")
        os.replace(staging, path)

    def _append(self, name: str, entry: Mapping[str, Any]) -> None:
        if self.directory is None:
            return
        line = canonical_json(dict(entry)) + "\n"
        with self._lock, (self.directory / name).open("a", encoding="utf-8") as handle:
            handle.write(line)
            handle.flush()

    def _totals(self) -> RunTotals:
        with self._lock:
            calls = list(self._calls)
        return summarize_usage(calls).totals()

    def succeed(self, outcome: dict[str, Any]) -> None:
        self.note(status="completed", outcome=outcome, ended_at=_now(), totals=self._totals())

    def fail(self, error: BaseException, stage: str | None) -> None:
        status: RunStatus = "interrupted" if isinstance(error, KeyboardInterrupt) else "failed"
        self.note(
            status=status,
            error=RunError(type=type(error).__name__, message=str(error), stage=stage),
            ended_at=_now(),
            totals=self._totals(),
        )

    def _write_run(self) -> None:
        if self.directory is None:
            return
        path = self.directory / RUN_FILE
        staging = path.with_suffix(".json.tmp")
        staging.write_text(
            json.dumps(self.record.model_dump(mode="json"), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        os.replace(staging, path)


@contextmanager
def record_run(
    store: RunStore | None, client: ModelClient, record: RunRecord
) -> Iterator[RunRecorder]:
    """Record a run around the block: its calls as they complete, and how it ended.

    The caller marks success with `recorder.succeed(outcome)`. Any exception
    leaving the block is recorded as the run's failure and re-raised unchanged.
    """
    recorder = RunRecorder(store, record, client)
    remove = client.add_call_listener(recorder.record_call)
    try:
        yield recorder
    except BaseException as exc:
        recorder.fail(exc, recorder.stages.failed_in)
        raise
    finally:
        remove()
