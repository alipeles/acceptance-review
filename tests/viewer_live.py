"""A run that can be stopped part-way, for the tests of watching a run (#463).

`SlowRun` writes a real run directory through the real writer
(`run_record.record_run`, `RunRecorder`, `StageLog`), one step at a time, with
model calls appended as `ModelClient`'s listener would append them. Between
steps and calls the caller reads the directory, so what a reader sees mid-run
is exactly what the writer leaves on disk mid-run. No model is called.

`python -m tests.viewer_live <runs root> <seconds per call>` drives one such
run slowly from start to end, for looking at the viewer by hand.
"""

from __future__ import annotations

import hashlib
import sys
import time
from contextlib import ExitStack
from pathlib import Path
from typing import Any

from acceptance.llm import SERVED_FROM_PROVIDER
from acceptance.run_record import RunRecord, RunRecorder, RunStore, record_run
from acceptance.stages import STAGE_BY_NAME, StageKind, stages_for
from tests.support import client_finding_nothing


def call_line(step: str, i: int, *, cost: float = 0.0021) -> dict[str, Any]:
    """One `calls.jsonl` line for a live call made by `step`."""
    label = STAGE_BY_NAME[step].calls[0]
    return {
        "key": hashlib.sha256(f"{step}|{i}".encode()).hexdigest(),
        "stage": label,
        "served_from": SERVED_FROM_PROVIDER,
        "model": "anthropic/claude-sonnet-4-5",
        "provider": "anthropic",
        "seconds": 1.5,
        "recorded_seconds": 1.5,
        "usage": {"prompt_tokens": 1200, "completion_tokens": 300, "cost_usd": cost},
        "controls": {"temperature": 0.0},
    }


class SlowRun:
    """A `check` or `decompose` run whose steps the caller advances."""

    def __init__(
        self, root: Path, run_id: str, command: str = "check", task: str = "current-task.md"
    ) -> None:
        self.run_id = run_id
        self.command = command
        self._stack = ExitStack()
        client = client_finding_nothing()
        record = RunRecord(
            run_id=run_id,
            command=command,
            task_path=task,
            mode="record",
            base="4f1c2d9e0b7a6c5d4e3f2a1b0c9d8e7f6a5b4c3d" if command == "check" else None,
            head="<working-tree>" if command == "check" else None,
        )
        self.recorder: RunRecorder = self._stack.enter_context(
            record_run(RunStore(root), client, record)
        )
        self._step = None
        self.steps = [stage.name for stage in stages_for(command)]
        self._calls = 0

    def begin(self, name: str) -> None:
        """Start step `name`; the previous step, if open, must be ended first."""
        self._step_context = self.recorder.stages.stage(name)
        self._step = self._step_context.__enter__()

    def call(self, n: int = 1) -> None:
        """`n` model calls of the open step complete."""
        name = self._step.stage.name
        for _ in range(n):
            self._calls += 1
            self.recorder.record_call(call_line(name, self._calls))

    def end(self) -> None:
        """End the open step: given and produced counts, then its line."""
        stage = self._step.stage
        if stage.given:
            self._step.given(4)
        self._step.produced(4 if stage.kind is not StageKind.LOCAL else 1)
        self._step_context.__exit__(None, None, None)
        self._step = None

    def finish(self) -> None:
        """Record the run's end and close its record."""
        outcome = {"verdict": "incomplete"} if self.command == "check" else {"obligation_count": 4}
        self.recorder.succeed(outcome)
        self._stack.close()


def drive(root: Path, seconds_per_call: float, run_id: str = "5c0ffee0d15ea5e1") -> None:
    """Run a `check` from start to end, `seconds_per_call` per model call."""
    run = SlowRun(root, run_id)
    for name in run.steps:
        run.begin(name)
        stage = STAGE_BY_NAME[name]
        if stage.calls:
            for _ in range(6):
                time.sleep(seconds_per_call)
                run.call()
        else:
            time.sleep(seconds_per_call / 2)
        run.end()
    run.finish()


if __name__ == "__main__":
    drive(Path(sys.argv[1]), float(sys.argv[2]))
