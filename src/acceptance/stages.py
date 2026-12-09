"""Every step of a run, named and timed, including the ones that make no call (#453).

Before this, only model calls were timed, and only live ones. A step that makes
no call — resolving the diff, parsing the task file, discovering tests, running
the project's tests, deriving support, the verdict — left no trace of how long
it took, and a stage that sends calls side by side reported the SUM of its call
times, which is larger than the time on the clock.

`STAGES` is the single ordered list of steps. `pipeline.py::run_review` and the
CLI's `run_check` and `run_decompose` run each step inside `StageLog.stage`,
named from this list, and the footer's stage order (`usage._PIPELINE_ORDER`) is
derived from it rather than maintained beside it.

Each step that runs appends one line to `stages.jsonl` in the run directory: its
name and kind, when it started and ended, its wall-clock seconds, the summed
seconds of the calls it made (a different figure whenever calls overlap), how
many items it was given and produced with their nouns, and, when it did
nothing, why.

**Nothing here enters review state or the report**, for `run_record`'s reason:
time varies between two runs over the same input.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from acceptance.coverage.classify import _STAGE as COVERAGE_CALLS
from acceptance.coverage.declaration_comparison import _STAGE as DECLARATION_CALLS
from acceptance.coverage.disposition import _STAGE as DISPOSITION_CALLS
from acceptance.coverage.open_questions import _STAGE as OPEN_QUESTION_CALLS
from acceptance.coverage.recommendations import _STAGE as RECOMMENDATION_CALLS
from acceptance.coverage.unrequested import _STAGE as UNREQUESTED_CALLS
from acceptance.defects.enumeration import _STAGE as ENUMERATION_CALLS
from acceptance.defects.pair_mapping import _STAGE as PAIR_CALLS
from acceptance.defects.pair_mapping import JEV_STAGE as JEV_CALLS
from acceptance.llm import utc_now
from acceptance.mutation.agent import AGENT_STAGE as AGENT_CALLS
from acceptance.mutation.descriptor import STAGE as DESCRIPTOR_CALLS
from acceptance.mutation.verification import _MATCH_STAGE as VERIFICATION_CALLS
from acceptance.requirement.claims import UNIT_STAGE as UNIT_CALLS
from acceptance.requirement.linking import _STAGE as LINKING_CALLS
from acceptance.requirement.obligations import _STAGE as DECOMPOSE_CALLS
from acceptance.requirement.summary import SUMMARY_STAGE as SUMMARY_CALLS
from acceptance.requirement.synthesis import SYNTHESIS_STAGE as SYNTHESIS_CALLS

CHECK = "check"
DECOMPOSE = "decompose"


class StageKind(str, Enum):
    """What a step spends its time on."""

    MODEL = "model"
    LOCAL = "local"
    SANDBOXED_TESTS = "sandboxed tests"


@dataclass(frozen=True)
class Stage:
    """One step of a run.

    `calls` names the labels its model calls carry (`ModelClient.complete`'s
    `stage`), so a call in `calls.jsonl` can be placed inside the step that made
    it. A model step's name is its first call label, which keeps a failed run's
    recorded stage reading the way it did when that was a call label.
    """

    name: str
    kind: StageKind
    produces: str
    given: str | None = None
    calls: tuple[str, ...] = ()
    commands: frozenset[str] = field(default_factory=lambda: frozenset({CHECK}))


_BOTH = frozenset({CHECK, DECOMPOSE})

# In the order a run executes them. `check` runs every step here except those
# marked decompose-only (there are none today); `decompose` runs those marked
# for it, in the same relative order.
STAGES: tuple[Stage, ...] = (
    Stage("input reading", StageKind.LOCAL, produces="files", commands=_BOTH),
    Stage("diff resolution", StageKind.LOCAL, produces="changed files"),
    Stage("prior run lookup", StageKind.LOCAL, produces="prior records", commands=_BOTH),
    Stage("task file parsing", StageKind.LOCAL, produces="blocks", commands=_BOTH),
    Stage(
        UNIT_CALLS,
        StageKind.MODEL,
        given="units",
        produces="claims",
        calls=(UNIT_CALLS,),
        commands=_BOTH,
    ),
    Stage(
        SYNTHESIS_CALLS,
        StageKind.MODEL,
        given="claims",
        produces="obligations",
        calls=(SYNTHESIS_CALLS,),
        commands=_BOTH,
    ),
    Stage(
        LINKING_CALLS,
        StageKind.MODEL,
        given="obligations",
        produces="obligations",
        calls=(LINKING_CALLS,),
        commands=_BOTH,
    ),
    Stage(
        OPEN_QUESTION_CALLS,
        StageKind.MODEL,
        given="open questions",
        produces="obligations",
        calls=(OPEN_QUESTION_CALLS,),
    ),
    Stage(
        ENUMERATION_CALLS,
        StageKind.MODEL,
        given="obligations",
        produces="defects",
        calls=(ENUMERATION_CALLS,),
    ),
    Stage("test discovery", StageKind.LOCAL, given="changed files", produces="tests"),
    # Runs the project's tests in the sandbox; its model calls build and check
    # the edits it injects.
    Stage(
        "execution tier",
        StageKind.SANDBOXED_TESTS,
        given="defects",
        produces="mutation attempts",
        calls=(DESCRIPTOR_CALLS, AGENT_CALLS, VERIFICATION_CALLS),
    ),
    Stage(
        PAIR_CALLS,
        StageKind.MODEL,
        given="defects",
        produces="pair verdicts",
        calls=(PAIR_CALLS, JEV_CALLS),
    ),
    Stage("support derivation", StageKind.LOCAL, given="obligations", produces="obligations"),
    Stage("test evidence extraction", StageKind.LOCAL, given="tests", produces="evidence records"),
    Stage(
        COVERAGE_CALLS,
        StageKind.MODEL,
        given="obligations",
        produces="coverage judgments",
        calls=(COVERAGE_CALLS,),
    ),
    Stage(
        UNREQUESTED_CALLS,
        StageKind.MODEL,
        given="obligations",
        produces="unrequested changes",
        calls=(UNREQUESTED_CALLS,),
    ),
    Stage(
        DISPOSITION_CALLS,
        StageKind.MODEL,
        given="unrequested changes",
        produces="dispositions",
        calls=(DISPOSITION_CALLS,),
    ),
    Stage(
        RECOMMENDATION_CALLS,
        StageKind.MODEL,
        given="obligations",
        produces="recommendations",
        calls=(RECOMMENDATION_CALLS,),
    ),
    Stage(
        DECLARATION_CALLS,
        StageKind.MODEL,
        given="obligations",
        produces="mismatches",
        calls=(DECLARATION_CALLS,),
    ),
    Stage("verdict", StageKind.LOCAL, given="findings", produces="verdicts"),
    Stage("result storage", StageKind.LOCAL, produces="records", commands=_BOTH),
)

STAGE_BY_NAME: dict[str, Stage] = {stage.name: stage for stage in STAGES}

# Call labels no step of a run issues any more, kept so the footer still orders
# them if a caller outside the pipeline makes such a call: the per-requirement
# decomposition (`requirement/obligations.py::decompose`) and its summary pass,
# which #449 took out of `check` and `decompose`. They are ordered first, where
# decomposition used to run.
OFF_PIPELINE_CALL_LABELS: tuple[str, ...] = (DECOMPOSE_CALLS, SUMMARY_CALLS)


def stages_for(command: str) -> tuple[Stage, ...]:
    """The steps `command` runs, in the order it runs them."""
    return tuple(stage for stage in STAGES if command in stage.commands)


def call_label_order() -> tuple[str, ...]:
    """Every call label, in the order the steps that issue them run."""
    labels = list(OFF_PIPELINE_CALL_LABELS)
    for stage in STAGES:
        for label in stage.calls:
            if label not in labels:
                labels.append(label)
    return tuple(labels)


def stage_for_call(label: str) -> Stage | None:
    """The step whose calls carry `label`, or None if no step names it."""
    for stage in STAGES:
        if label in stage.calls:
            return stage
    return None


class OpenStage:
    """The step running now. The step's code says what it was given and produced."""

    def __init__(self, stage: Stage) -> None:
        self.stage = stage
        self.started_at = utc_now()
        self._clock = time.perf_counter()
        self.given_count: int | None = None
        self.produced_count: int | None = None
        self.skipped_because: str | None = None
        self.calls = 0
        self.call_seconds: float | None = None
        self.recorded_call_seconds: float | None = None

    def given(self, count: int) -> None:
        self.given_count = count

    def produced(self, count: int) -> None:
        self.produced_count = count

    def skipped(self, reason: str) -> None:
        """Record that the step did nothing, and why."""
        self.skipped_because = reason

    def _note_call(self, call: Mapping[str, Any]) -> None:
        self.calls += 1
        seconds = call.get("seconds")
        if isinstance(seconds, (int, float)) and not isinstance(seconds, bool):
            self.call_seconds = (self.call_seconds or 0.0) + seconds
        recorded = call.get("recorded_seconds")
        if isinstance(recorded, (int, float)) and not isinstance(recorded, bool):
            self.recorded_call_seconds = (self.recorded_call_seconds or 0.0) + recorded

    def _line(self, status: str) -> dict[str, Any]:
        seconds = time.perf_counter() - self._clock
        stage = self.stage

        def counted(count: int | None, noun: str | None) -> dict[str, Any] | None:
            if count is None or noun is None:
                return None
            return {"count": count, "noun": noun}

        return {
            "name": stage.name,
            "kind": stage.kind.value,
            "status": status,
            "started_at": self.started_at,
            "ended_at": utc_now(),
            # Wall clock, measured around the step.
            "seconds": seconds,
            "calls": self.calls,
            # Summed over the step's live calls; larger than `seconds` when its
            # calls overlapped. None when none was live.
            "call_seconds": self.call_seconds,
            # Summed over what each call took when it was recorded, replayed
            # calls included. None when no call carried a recorded time.
            "recorded_call_seconds": self.recorded_call_seconds,
            "given": counted(self.given_count, stage.given),
            "produced": counted(self.produced_count, stage.produces),
            "skipped_because": self.skipped_because,
        }


class StageLog:
    """Times each step of one run and hands each finished step's line to `sink`.

    Steps run one after another, so at most one is open; calls a step sends
    side by side are all attributed to it. With no sink the lines are only kept
    in `lines`, which is what a caller keeping no run history (the benchmark)
    gets.
    """

    def __init__(self, sink: Callable[[dict[str, Any]], None] | None = None) -> None:
        self._sink = sink
        self._lock = threading.Lock()
        self._open: OpenStage | None = None
        self.lines: list[dict[str, Any]] = []
        # The step that was running when an exception left it, so a failed run
        # can say where it was. The first step the exception leaves wins.
        self.failed_in: str | None = None

    @property
    def current(self) -> str | None:
        """The name of the step running now, or None between steps."""
        open_stage = self._open
        return open_stage.stage.name if open_stage is not None else None

    def note_call(self, call: Mapping[str, Any]) -> None:
        """Attribute one observed model call to the step running now."""
        with self._lock:
            if self._open is not None:
                self._open._note_call(call)

    @contextmanager
    def stage(self, name: str) -> Iterator[OpenStage]:
        """Run the block as the step `name`, which must be in `STAGES`."""
        spec = STAGE_BY_NAME[name]
        with self._lock:
            if self._open is not None:
                raise RuntimeError(
                    f"step {name!r} started while {self._open.stage.name!r} is running"
                )
            self._open = OpenStage(spec)
            open_stage = self._open
        status = "completed"
        try:
            yield open_stage
        except BaseException:
            status = "failed"
            if self.failed_in is None:
                self.failed_in = name
            raise
        finally:
            with self._lock:
                self._open = None
                line = open_stage._line(status)
                self.lines.append(line)
            if self._sink is not None:
                self._sink(line)
