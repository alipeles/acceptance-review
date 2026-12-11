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

A step's code hands over what it produced with `OpenStage.output(model)` (#455).
When the log has an output sink — the run record's — the finished step's output
is written to `outputs/<step>.json` in the run directory, and its line names
that file (`output`) and the earlier steps whose outputs it read (`reads`, from
`Stage.reads`, keeping only those that produced an output in this run).

**Nothing here enters review state or the report**, for `run_record`'s reason:
time varies between two runs over the same input.
"""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from pydantic import BaseModel

from acceptance.coverage.classify import _STAGE as COVERAGE_CALLS
from acceptance.coverage.declaration_comparison import _STAGE as DECLARATION_CALLS
from acceptance.coverage.disposition import _STAGE as DISPOSITION_CALLS
from acceptance.coverage.disposition import RISK_CALLS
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
from acceptance.requirement.synthesis import SYNTHESIS_STAGE as SYNTHESIS_CALLS
from acceptance.run_label import LABEL_STAGE as LABEL_CALLS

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

    `reads` names the earlier steps whose outputs this one reads (#455). It is
    declared rather than observed: the pipeline passes values between steps as
    local variables, so this list is the code's dataflow written down, and a
    test pins that it names only steps that run earlier.

    `phase` is the part of the pipeline (§10.1) the step belongs to, one of
    `PHASES`, which the run screen groups steps under (#458). Steps of one
    phase are contiguous in `STAGES`, and a test pins that.
    """

    name: str
    kind: StageKind
    produces: str
    given: str | None = None
    calls: tuple[str, ...] = ()
    commands: frozenset[str] = field(default_factory=lambda: frozenset({CHECK}))
    reads: tuple[str, ...] = ()
    phase: str = ""


# The pipeline's phases, in the order a run passes through them.
CHANGE = "change"
REQUIREMENT = "requirement"
DEFECTS_AND_EVIDENCE = "defects and test evidence"
COVERAGE_AND_SCOPE = "coverage and scope"
VERDICT_PHASE = "verdict"
PHASES: tuple[str, ...] = (
    CHANGE,
    REQUIREMENT,
    DEFECTS_AND_EVIDENCE,
    COVERAGE_AND_SCOPE,
    VERDICT_PHASE,
)

_BOTH = frozenset({CHECK, DECOMPOSE})

_INPUT = "input reading"
_DIFF = "diff resolution"
_PRIOR = "prior run lookup"
_PARSE = "task file parsing"
_DISCOVERY = "test discovery"
_EXECUTION = "execution tier"
_SUPPORT = "support derivation"
_EXTRACTION = "test evidence extraction"
_VERDICT = "verdict"

# In the order a run executes them. `check` runs every step here except those
# marked decompose-only (there are none today); `decompose` runs those marked
# for it, in the same relative order.
STAGES: tuple[Stage, ...] = (
    Stage(_INPUT, StageKind.LOCAL, produces="files", commands=_BOTH, phase=CHANGE),
    Stage(_DIFF, StageKind.LOCAL, produces="changed files", phase=CHANGE),
    Stage(
        _PRIOR,
        StageKind.LOCAL,
        produces="prior records",
        commands=_BOTH,
        reads=(_INPUT, _DIFF),
        phase=REQUIREMENT,
    ),
    Stage(
        _PARSE,
        StageKind.LOCAL,
        produces="blocks",
        commands=_BOTH,
        reads=(_INPUT,),
        phase=REQUIREMENT,
    ),
    Stage(
        UNIT_CALLS,
        StageKind.MODEL,
        given="units",
        produces="claims",
        calls=(UNIT_CALLS,),
        commands=_BOTH,
        reads=(_PARSE,),
        phase=REQUIREMENT,
    ),
    Stage(
        SYNTHESIS_CALLS,
        StageKind.MODEL,
        given="claims",
        produces="obligations",
        calls=(SYNTHESIS_CALLS,),
        commands=_BOTH,
        reads=(UNIT_CALLS,),
        phase=REQUIREMENT,
    ),
    Stage(
        LINKING_CALLS,
        StageKind.MODEL,
        given="obligations",
        produces="obligations",
        calls=(LINKING_CALLS,),
        commands=_BOTH,
        reads=(SYNTHESIS_CALLS, _PRIOR),
        phase=REQUIREMENT,
    ),
    Stage(
        OPEN_QUESTION_CALLS,
        StageKind.MODEL,
        given="open questions",
        produces="obligations",
        calls=(OPEN_QUESTION_CALLS,),
        reads=(_DIFF,),
        phase=REQUIREMENT,
    ),
    Stage(
        ENUMERATION_CALLS,
        StageKind.MODEL,
        given="obligations",
        produces="defects",
        calls=(ENUMERATION_CALLS,),
        reads=(LINKING_CALLS, OPEN_QUESTION_CALLS, _DIFF, _PRIOR),
        phase=DEFECTS_AND_EVIDENCE,
    ),
    Stage(
        _DISCOVERY,
        StageKind.LOCAL,
        given="changed files",
        produces="tests",
        reads=(_DIFF,),
        phase=DEFECTS_AND_EVIDENCE,
    ),
    # Runs the project's tests in the sandbox; its model calls build and check
    # the edits it injects.
    Stage(
        _EXECUTION,
        StageKind.SANDBOXED_TESTS,
        given="defects",
        produces="mutation attempts",
        calls=(DESCRIPTOR_CALLS, AGENT_CALLS, VERIFICATION_CALLS),
        reads=(ENUMERATION_CALLS, _DISCOVERY, _DIFF),
        phase=DEFECTS_AND_EVIDENCE,
    ),
    Stage(
        PAIR_CALLS,
        StageKind.MODEL,
        given="defects",
        produces="pair verdicts",
        calls=(PAIR_CALLS, JEV_CALLS),
        reads=(ENUMERATION_CALLS, _EXECUTION, _DISCOVERY, _DIFF, _PRIOR),
        phase=DEFECTS_AND_EVIDENCE,
    ),
    Stage(
        _SUPPORT,
        StageKind.LOCAL,
        given="obligations",
        produces="obligations",
        reads=(LINKING_CALLS, OPEN_QUESTION_CALLS, ENUMERATION_CALLS, _EXECUTION, PAIR_CALLS),
        phase=DEFECTS_AND_EVIDENCE,
    ),
    Stage(
        _EXTRACTION,
        StageKind.LOCAL,
        given="tests",
        produces="evidence records",
        reads=(_DISCOVERY, _SUPPORT, _DIFF),
        phase=DEFECTS_AND_EVIDENCE,
    ),
    Stage(
        COVERAGE_CALLS,
        StageKind.MODEL,
        given="obligations",
        produces="coverage judgments",
        calls=(COVERAGE_CALLS,),
        reads=(_SUPPORT, _DIFF),
        phase=COVERAGE_AND_SCOPE,
    ),
    Stage(
        UNREQUESTED_CALLS,
        StageKind.MODEL,
        given="obligations",
        produces="unrequested changes",
        calls=(UNREQUESTED_CALLS,),
        reads=(COVERAGE_CALLS, _DIFF),
        phase=COVERAGE_AND_SCOPE,
    ),
    Stage(
        DISPOSITION_CALLS,
        StageKind.MODEL,
        given="unrequested changes",
        produces="dispositions",
        calls=(DISPOSITION_CALLS, RISK_CALLS),
        reads=(UNREQUESTED_CALLS, COVERAGE_CALLS, _DIFF),
        phase=COVERAGE_AND_SCOPE,
    ),
    Stage(
        RECOMMENDATION_CALLS,
        StageKind.MODEL,
        given="obligations",
        produces="recommendations",
        calls=(RECOMMENDATION_CALLS,),
        reads=(COVERAGE_CALLS, ENUMERATION_CALLS, PAIR_CALLS, _DIFF, _PRIOR),
        phase=COVERAGE_AND_SCOPE,
    ),
    Stage(
        DECLARATION_CALLS,
        StageKind.MODEL,
        given="obligations",
        produces="mismatches",
        calls=(DECLARATION_CALLS,),
        reads=(_INPUT, RECOMMENDATION_CALLS, _EXTRACTION, _DIFF),
        phase=COVERAGE_AND_SCOPE,
    ),
    Stage(
        _VERDICT,
        StageKind.LOCAL,
        given="findings",
        produces="verdicts",
        reads=(
            _INPUT,
            _DIFF,
            _PRIOR,
            UNIT_CALLS,
            SYNTHESIS_CALLS,
            OPEN_QUESTION_CALLS,
            ENUMERATION_CALLS,
            _EXECUTION,
            PAIR_CALLS,
            COVERAGE_CALLS,
            DISPOSITION_CALLS,
            RECOMMENDATION_CALLS,
            DECLARATION_CALLS,
        ),
        phase=VERDICT_PHASE,
    ),
    # `check`'s reads; `decompose` names its own at the step (`OpenStage.reading`).
    Stage(
        "result storage",
        StageKind.LOCAL,
        produces="records",
        commands=_BOTH,
        reads=(_INPUT, LINKING_CALLS, ENUMERATION_CALLS, _EXECUTION, PAIR_CALLS, _VERDICT),
        phase=VERDICT_PHASE,
    ),
    # Last, after the review is stored, so nothing it does can reach the review
    # (#492). Its answer goes to `run.json` only.
    Stage(
        LABEL_CALLS,
        StageKind.MODEL,
        given="task sections",
        produces="labels",
        calls=(LABEL_CALLS,),
        commands=_BOTH,
        reads=(_PARSE,),
        phase=VERDICT_PHASE,
    ),
)

STAGE_BY_NAME: dict[str, Stage] = {stage.name: stage for stage in STAGES}

# One sentence per step saying what it does, for the stage screen's header
# (#459). A test pins that every step in `STAGES` has one.
PURPOSES: dict[str, str] = {
    _INPUT: "Reads the task file, and the builder declaration when one is given, from disk.",
    _DIFF: "Resolves the two revisions and builds the change under review: the files changed "
    "between them and their hunks.",
    _PRIOR: "Finds the earlier review of this change and the run this one continues, so their "
    "results can be reused rather than asked again.",
    _PARSE: "Splits the task file into blocks under its headings, without a model.",
    UNIT_CALLS: "Splits the mandate into units and asks the model which of them state something "
    "the change must do. Those become claims; the rest are set aside as background.",
    SYNTHESIS_CALLS: "Builds the obligations from the claims. Each obligation cites the claims it "
    "rests on, and a claim no obligation cites is given a reason.",
    LINKING_CALLS: "Finds obligations that say the same thing and merges them, using embeddings "
    "to choose which pairs to compare.",
    OPEN_QUESTION_CALLS: "Asks whether the change settles each open question the mandate left, "
    "and turns each settled one into an obligation.",
    ENUMERATION_CALLS: "Lists the plausible ways the delivered code could fail each obligation "
    "that is owed a test. Every later judgement about test evidence is made against these "
    "defects.",
    _DISCOVERY: "Finds the tests that could bear on the changed files.",
    _EXECUTION: "Injects defects into the code as edits and runs the project's tests in the "
    "sandbox, to see which tests fail.",
    PAIR_CALLS: "Judges, for each defect and each candidate test, whether the test would fail "
    "if the defect were present.",
    _SUPPORT: "Counts, for each obligation, how many of its defects some test was found or "
    "judged to catch.",
    _EXTRACTION: "Reads each mapped test's inputs, assertions and mocks.",
    COVERAGE_CALLS: "Judges whether the change addresses each obligation.",
    UNREQUESTED_CALLS: "Finds parts of the change that no obligation asked for.",
    DISPOSITION_CALLS: "Judges each unrequested change: whether the mandate needs it, and "
    "separately whether it is risky.",
    RECOMMENDATION_CALLS: "Prescribes the test still needed for each defect no test was found "
    "to catch.",
    DECLARATION_CALLS: "Compares the builder's declaration with what the review found.",
    _VERDICT: "Derives the completion verdict from the findings.",
    "result storage": "Saves the review and the run's ledger entry, so a later run can build "
    "on them.",
    LABEL_CALLS: "Asks a small model for a few words saying what the task is, so the list of "
    "runs can tell this run from others. The label goes in the run's record only, never in "
    "the review.",
}


# The question each call label's calls answer, for the call screen's heading
# (#460). `{about}` is filled with what the call was asked about, from its
# subjects (`runs.about`). A test pins that every call label has one. An
# embedding answers no question of the model; `EMBEDDING_QUESTION` is used for
# any call that was one, whatever its label.
QUESTIONS: dict[str, str] = {
    UNIT_CALLS: "Which units of {about} state something the change must do?",
    SYNTHESIS_CALLS: "Which obligations do {about} support?",
    LINKING_CALLS: "Do any of {about} say the same thing?",
    OPEN_QUESTION_CALLS: "Does the change settle {about}?",
    ENUMERATION_CALLS: "Which defects could break {about}?",
    DESCRIPTOR_CALLS: "What edit to the code would introduce {about}?",
    AGENT_CALLS: "Can the coding agent build {about} as an edit to the code?",
    VERIFICATION_CALLS: "Does the edit that was built introduce {about}?",
    PAIR_CALLS: "Would the test fail if the defect were present, for {about}?",
    JEV_CALLS: "Would the test fail if the defect were present, for {about}?",
    COVERAGE_CALLS: "Does the change address {about}?",
    UNREQUESTED_CALLS: "Which parts of the change did none of {about} ask for?",
    DISPOSITION_CALLS: "What is the unrequested change in {about}, and does it need attention?",
    RISK_CALLS: "Would the unrequested change in {about} surprise the requester?",
    RECOMMENDATION_CALLS: "What test would catch {about}?",
    DECLARATION_CALLS: "Does the builder's declaration match what the review found, for {about}?",
    LABEL_CALLS: "What few words say what {about} asks for?",
}
EMBEDDING_QUESTION = "Where do {about} sit in embedding space, so that close ones can be compared?"


def stages_for(command: str) -> tuple[Stage, ...]:
    """The steps `command` runs, in the order it runs them."""
    return tuple(stage for stage in STAGES if command in stage.commands)


def call_label_order() -> tuple[str, ...]:
    """Every call label, in the order the steps that issue them run."""
    labels: list[str] = []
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


OUTPUTS_DIRECTORY = "outputs"


def output_file(name: str) -> str:
    """Where step `name`'s output is written, relative to the run directory."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return f"{OUTPUTS_DIRECTORY}/{slug}.json"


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
        self.output_model: BaseModel | None = None
        self.read_from: tuple[str, ...] = stage.reads

    def output(self, model: BaseModel) -> None:
        """Hand over what the step produced, as one typed model (#455)."""
        self.output_model = model

    def reading(self, *names: str) -> None:
        """Name the earlier steps this step read, where it differs from `Stage.reads`.

        For a step two commands share whose inputs differ between them.
        """
        self.read_from = names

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

    def _line(self, status: str, output: str | None, reads: list[str]) -> dict[str, Any]:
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
            # The step's output file in the run directory, or None when it
            # handed over none or the log writes none (#455).
            "output": output,
            # The earlier steps whose outputs this step read, among those that
            # produced one in this run.
            "reads": reads,
        }


class StageLog:
    """Times each step of one run and hands each finished step's line to `sink`.

    Steps run one after another, so at most one is open; calls a step sends
    side by side are all attributed to it. With no sink the lines are only kept
    in `lines`, which is what a caller keeping no run history (the benchmark)
    gets.

    `output_sink` receives each completed step's name and the output it handed
    over, before the step's line goes to `sink`, so a line never names a file
    that is not yet written. With none, outputs are not serialized at all.

    `start_sink` receives each step's name and start time as the step begins
    (#463), so a reader can tell which step a run is in while it is going: a
    step's line only reaches `sink` when the step ends.
    """

    def __init__(
        self,
        sink: Callable[[dict[str, Any]], None] | None = None,
        output_sink: Callable[[str, BaseModel], None] | None = None,
        start_sink: Callable[[str, str], None] | None = None,
    ) -> None:
        self._sink = sink
        self._output_sink = output_sink
        self._start_sink = start_sink
        self._lock = threading.Lock()
        self._open: OpenStage | None = None
        self.lines: list[dict[str, Any]] = []
        # Steps that handed over an output in this run, in the order they ran.
        self.with_output: list[str] = []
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
            if self._start_sink is not None:
                self._start_sink(name, open_stage.started_at)
                # Restarted so a step's seconds are its own work, not the record's.
                open_stage._clock = time.perf_counter()
            yield open_stage
        except BaseException:
            status = "failed"
            if self.failed_in is None:
                self.failed_in = name
            raise
        finally:
            with self._lock:
                self._open = None
            reads = [read for read in open_stage.read_from if read in self.with_output]
            model = open_stage.output_model if status == "completed" else None
            writes = model is not None and self._output_sink is not None
            # Timed before the output is written, so a step's seconds are its
            # own work and not the run record's.
            line = open_stage._line(status, output_file(name) if writes else None, reads)
            if model is not None:
                self.with_output.append(name)
                if writes:
                    self._output_sink(name, model)
            with self._lock:
                self.lines.append(line)
            if self._sink is not None:
                self._sink(line)
