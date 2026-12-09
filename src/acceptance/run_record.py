"""The run record: what one `check` or `decompose` run was, and what it called (#452).

Each run writes `.acceptance/runs/<run id>/`, named by the id `new_run_id`
already mints:

- `run.json` says what the run was — the command and its arguments, the task
  file, the revisions, the mode, the model configuration, the tool's version,
  when it started and ended, the run it continues, and how it ended. It is
  rewritten whole at each change (written to a temporary file and renamed), so a
  reader never sees half of one.
- `calls.jsonl` holds one line per model call, appended as each call completes,
  in the order `ModelClient.observed_calls` holds them and with the same fields.
  Appending as the run goes is what leaves a record of a run that fails or is
  interrupted part-way.

Later work adds files beside these two (#453's `stages.jsonl`) and fields to
both (#454, #455). A reader branches on `format_version` (#456), so a change
that a reader of the current version would misread must raise it. Adding a
field does not.

**Nothing here enters review state, the stored review or the rendered report.**
Time, cost and run identity vary between two runs over the same input, so a
byte-identical rerun (M0.5) is impossible if any of it does. The directory sits
outside `.acceptance/cache/`, so clearing recordings keeps run history.
"""

from __future__ import annotations

import json
import os
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from acceptance.llm import ModelClient
from acceptance.mutation.agent import AGENT_STAGE
from acceptance.mutation.descriptor import STAGE as DESCRIPTOR_STAGE
from acceptance.serialization import canonical_json
from acceptance.usage import render as render_usage
from acceptance.usage import render_per_label
from acceptance.usage import summarize as summarize_usage

FORMAT_VERSION = 1

DEFAULT_RUNS_ROOT = Path(".acceptance") / "runs"
RUN_FILE = "run.json"
CALLS_FILE = "calls.jsonl"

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
    # The stage of the last model call the run started, or None when it failed
    # before making any (a missing task file, say). Under concurrency this is
    # the latest call started, not necessarily the one that raised.
    stage: str | None = None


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

    def __init__(self, store: RunStore | None, record: RunRecord) -> None:
        self.record = record
        self.directory = store.path_for(record.run_id) if store is not None else None
        self._lock = threading.Lock()
        if self.directory is not None:
            if self.directory.exists():
                # A collision means something minted one id twice; history is
                # append-only, so that is an error rather than a clobber.
                raise FileExistsError(f"run record already written for run {record.run_id}")
            self.directory.mkdir(parents=True)
            (self.directory / CALLS_FILE).touch()
            self._write_run()

    def note(self, **fields: Any) -> None:
        """Set fields of `run.json` learned part-way, such as the task digest."""
        self.record = self.record.model_copy(update=fields)
        self._write_run()

    def record_call(self, call: Mapping[str, Any]) -> None:
        """Append one observed call to `calls.jsonl`."""
        if self.directory is None:
            return
        line = canonical_json(dict(call)) + "\n"
        with self._lock, (self.directory / CALLS_FILE).open("a", encoding="utf-8") as handle:
            handle.write(line)
            handle.flush()

    def succeed(self, outcome: dict[str, Any]) -> None:
        self.note(status="completed", outcome=outcome, ended_at=_now())

    def fail(self, error: BaseException, stage: str | None) -> None:
        status: RunStatus = "interrupted" if isinstance(error, KeyboardInterrupt) else "failed"
        self.note(
            status=status,
            error=RunError(type=type(error).__name__, message=str(error), stage=stage),
            ended_at=_now(),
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
    recorder = RunRecorder(store, record)
    remove = client.add_call_listener(recorder.record_call)
    try:
        yield recorder
    except BaseException as exc:
        recorder.fail(exc, client.last_stage_started)
        raise
    finally:
        remove()


def read_run(directory: Path | str) -> RunRecord:
    path = Path(directory) / RUN_FILE
    return RunRecord.model_validate(json.loads(path.read_text(encoding="utf-8")))


def read_calls(directory: Path | str) -> list[dict[str, Any]]:
    """The calls a run recorded, in the order they completed."""
    path = Path(directory) / CALLS_FILE
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def render_footer(directory: Path | str) -> str:
    """The usage footer the CLI prints on stderr, rendered from a run's record.

    The CLI prints exactly this, so the footer and the record cannot disagree:
    the per-stage table (#264), and beside it the per-defect one when a defect
    reached the coding agent (#338).
    """
    calls = read_calls(directory)
    lines = [render_usage(summarize_usage(calls))]
    by_defect = render_per_label(calls, (DESCRIPTOR_STAGE, AGENT_STAGE), only_with=AGENT_STAGE)
    if by_defect:
        lines.append(by_defect)
    return "\n".join(lines)
