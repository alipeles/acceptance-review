"""The one read layer over run records (#456).

`acceptance.run_record` writes `.acceptance/runs/<run id>/` as a run goes. This
module is the only code that reads those directories back, and the only code
outside `llm.py` that looks a recording up by its key. Every surface goes
through it: the `acceptance runs` and `acceptance run` commands, the viewer's
HTTP API, and the later MCP server. Anything one of them shows is reachable from
the CLI, and each command's `--json` is one of the models below, dumped.

`Runs` answers six questions, each with a typed model:

- `list` — the runs, newest first, filterable by command, outcome and task.
  Reads each run's `run.json`, and for a run with no stored label its saved
  task text too (#492), so it stays cheap over a long history; the figures it
  shows are the totals a run wrote there when it ended.
- `run` — one run's summary (`RunSummary`) and its steps in order (`StageView`).
- `progress` — where a run stands (`RunProgress`, #463): the step it is in and
  the calls that step has completed so far, the steps still to come, and
  whether a run recorded as running is in fact `interrupted`, its process gone.
  A run in progress may have a half-written last line in `calls.jsonl` or
  `stages.jsonl`; it is left out until finished.
- `stage` — one step: its line, its saved output, and the calls it made.
- `call` — one call, joined to its recording. A recording deleted since is
  reported as missing on that call (`CallDetail.recording_missing`), not raised.
- `obligation` — one obligation: the claims it cites, its defects, how each was
  judged, its coverage, its rating and its recommendations, and the calls
  behind each.

**Two money figures, never one.** They are defined once, in `acceptance.usage`,
and every figure here comes from `usage.summarize`, the function the footer is
rendered with: `run_spend_usd`, spend in this run, is what the run's LIVE calls
cost; `evidence_cost_usd` is what all of its calls cost when they were recorded,
replayed calls included at their recorded price. A run's totals therefore equal
the footer that run printed, by construction rather than by a second sum.

**Older directories.** `format_version` in `run.json` is what a reader branches
on (`REQUIRED_FILES`). Version 1 covers every layout #452 to #455 wrote:
`stages.jsonl` arrived with #453 and `outputs/` with #455 without the version
moving, so in a version-1 directory every file but `run.json` is optional and a
missing one loads as an absent part (`None`), never as an error. A version this
reader does not know is still listed, marked unsupported, and refused by the
other questions with `RunFormatError`.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import socket
from collections.abc import Iterable
from datetime import datetime
from enum import Enum
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from acceptance.call_subjects import CallSubjects, SubjectKind, calls_about_obligation
from acceptance.coverage.classify import ImplementationCoverage
from acceptance.defects.support import DerivedSupport
from acceptance.evidence_tier import EvidenceTier
from acceptance.llm import DEFAULT_TRANSCRIPT_ROOT, SERVED_FROM_PROVIDER, TranscriptStore
from acceptance.mutation.agent import AGENT_STAGE
from acceptance.mutation.attempt import SETTLING_KINDS, MutationOutcomeKind
from acceptance.mutation.descriptor import STAGE as DESCRIPTOR_STAGE
from acceptance.review_state import (
    Claim,
    ClaimSet,
    DefectSet,
    ExecutionDecision,
    Obligation,
    OpenQuestion,
    Review,
    TestRecommendation,
    UnjudgedCause,
    UnjudgedPair,
    UnobtainedRecommendation,
)
from acceptance.run_label import fallback_label
from acceptance.run_record import (
    CALLS_FILE,
    DECOMPOSE_RESULT_FILE,
    DEFAULT_RUNS_ROOT,
    REVIEW_FILE,
    RUN_FILE,
    STAGES_FILE,
    RunError,
    RunRecord,
    RunStatus,
)
from acceptance.runs_report import ReportView, breakdown, review_report
from acceptance.stage_outputs import (
    OUTPUT_MODELS,
    CoverageOutput,
    DefectEnumerationOutput,
    DefectTrace,
    ExecutionTierOutput,
    HeldBack,
    InputReadingOutput,
    LinkingOutput,
    ObligationTrace,
    RecommendationOutput,
    StageOutputFile,
    SynthesisOutput,
    VerdictOutput,
)
from acceptance.stages import (
    EMBEDDING_QUESTION,
    OUTPUTS_DIRECTORY,
    PURPOSES,
    QUESTIONS,
    STAGE_BY_NAME,
    STAGES,
    output_file,
    stage_for_call,
    stages_for,
)
from acceptance.usage import RunTotals, StageUsage, render_per_label
from acceptance.usage import render as render_usage
from acceptance.usage import summarize as summarize_usage

# The files each format version must hold. Every other file is optional and a
# missing one is an absent part. See the module docstring.
REQUIRED_FILES: dict[int, frozenset[str]] = {1: frozenset({RUN_FILE})}


class RunNotFound(LookupError):
    """No run, step, call or obligation by that name in the runs root."""


class RunFormatError(ValueError):
    """The run directory was written in a format this reader does not know, or
    lacks a file its format requires."""


# ---------------------------------------------------------------------------
# Reading one directory. These are the primitives; `Runs` builds on them.
# ---------------------------------------------------------------------------


def _jsonl(path: Path) -> list[dict[str, Any]] | None:
    """The lines of a `.jsonl` file, parsed; None when there is no file.

    A run in progress appends to its files as it goes (#463), so the last line
    may be caught half-written. A final line with no newline that does not
    parse is that line, and is left out until it is finished; any other line
    that does not parse is still an error.
    """
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    lines = text.split("\n")
    # After a complete last line, `split` leaves an empty string; otherwise the
    # final element is a line still being written.
    unfinished = lines.pop()
    parsed = [json.loads(line) for line in lines if line]
    if unfinished:
        try:
            parsed.append(json.loads(unfinished))
        except json.JSONDecodeError:
            pass
    return parsed


def process_alive(pid: int | None, host: str | None) -> bool | None:
    """Whether process `pid` on machine `host` is still running (#463).

    None when this cannot be told: no process id was recorded (a run written
    before #463), or the run was written on another machine, whose process ids
    mean nothing here. A process that exists but belongs to someone else counts
    as alive. A process id the system has since given to another process also
    reads as alive; that is the limit of a process id as a signal.
    """
    if pid is None or pid <= 0:
        return None
    if host is not None and host != socket.gethostname():
        return None
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return None
    return True


def directory_bytes(directory: Path) -> int:
    """Bytes the files under `directory` take, symbolic links not followed.

    A file that vanishes while it is being counted (a run still writing)
    counts as nothing rather than failing the count.
    """
    total = 0
    for path in directory.rglob("*"):
        try:
            if path.is_file() and not path.is_symlink():
                total += path.stat().st_size
        except OSError:
            continue
    return total


def run_status(record: RunRecord) -> tuple[RunStatus, bool | None]:
    """A run's status as it stands now, and whether its process is alive.

    The stored status, except that a run stored as `running` whose process is
    gone is `interrupted`: it died without recording an end (#463). A running
    run whose process cannot be checked stays `running`.
    """
    if record.status != "running":
        return record.status, None
    alive = process_alive(record.pid, record.host)
    return ("interrupted" if alive is False else "running"), alive


def read_run(directory: Path | str) -> RunRecord:
    """`run.json`, parsed. Extra fields a newer writer added are kept."""
    path = Path(directory) / RUN_FILE
    return RunRecord.model_validate(json.loads(path.read_text(encoding="utf-8")))


def read_calls(directory: Path | str) -> list[dict[str, Any]]:
    """The calls a run recorded, in the order they completed; empty when none."""
    return _jsonl(Path(directory) / CALLS_FILE) or []


def read_stages(directory: Path | str) -> list[dict[str, Any]]:
    """The steps a run recorded, in the order they ran; empty when none."""
    return _jsonl(Path(directory) / STAGES_FILE) or []


def read_stage_output_file(directory: Path | str, stage: str) -> StageOutputFile | None:
    """Step `stage`'s saved output with its envelope, or None if it saved none."""
    path = Path(directory) / output_file(stage)
    if not path.is_file():
        return None
    return StageOutputFile.model_validate(json.loads(path.read_text(encoding="utf-8")))


def read_stage_output(directory: Path | str, stage: str) -> BaseModel | None:
    """Step `stage`'s saved output, parsed into its model, or None if it saved none."""
    saved = read_stage_output_file(directory, stage)
    return saved.parsed() if saved is not None else None


def read_review(directory: Path | str) -> Review | None:
    """The `Review` a `check` run saved, or None if it saved none."""
    path = Path(directory) / REVIEW_FILE
    if not path.is_file():
        return None
    return Review.from_dict(json.loads(path.read_text(encoding="utf-8")))


def read_defect_sets(directory: Path | str) -> list[DefectSet]:
    """The defect sets a run enumerated; empty when it enumerated none."""
    saved = read_stage_output(directory, "defect enumeration")
    if not isinstance(saved, DefectEnumerationOutput):
        return []
    return list(saved.defect_sets)


def calls_about(
    directory: Path | str, obligation_id: str, defect_sets: Iterable[Any] | None = None
) -> list[dict[str, Any]]:
    """The calls a run made about one obligation, across stages, in call order.

    Read off the run's `calls.jsonl`: each call's `subjects` (#454) name the
    obligation or one of its defects. `defect_sets` connects a defect to its
    obligation. Left out, they are read from the run's own saved defect
    enumeration (#455), so the run directory alone answers the question.
    """
    if defect_sets is None:
        defect_sets = read_defect_sets(directory)
    return calls_about_obligation(read_calls(directory), obligation_id, defect_sets)


def obligation_trace(directory: Path | str, obligation_id: str) -> ObligationTrace:
    """For one obligation, read from the run directory alone: its enumerated
    defects, how each was judged, and which defect each recommendation came from.

    The question #149 was filed over. Assembled from the saved outputs of the
    steps that decided each part — enumeration, the execution tier, pair
    judgement and recommendation — so a wrong conclusion traces to its step.
    """
    defect_set = next(
        (s for s in read_defect_sets(directory) if s.obligation_id == obligation_id), None
    )
    executed = read_stage_output(directory, "execution tier")
    judged = read_stage_output(directory, "defect-to-test pair mapping")
    recommended = read_stage_output(directory, "test recommendation")
    attempts = executed.attempts if isinstance(executed, ExecutionTierOutput) else []
    verdicts = list(executed.verdicts) if isinstance(executed, ExecutionTierOutput) else []
    unjudged = []
    if judged is not None:
        verdicts += judged.verdicts
        unjudged = judged.unjudged
    recommendations = []
    if isinstance(recommended, RecommendationOutput):
        recommendations = recommended.prescribed.recommendations + recommended.carried
    defects = [
        DefectTrace(
            defect=defect,
            verdicts=[v for v in verdicts if v.defect_id == defect.id],
            unjudged=[u for u in unjudged if u.defect_id == defect.id],
            attempts=[a for a in attempts if a.defect_id == defect.id],
            recommendations=[r for r in recommendations if r.defect_id == defect.id],
        )
        for defect in (defect_set.defects if defect_set is not None else [])
    ]
    return ObligationTrace(obligation_id=obligation_id, defect_set=defect_set, defects=defects)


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


# ---------------------------------------------------------------------------
# The models every surface receives.
# ---------------------------------------------------------------------------


class CallRecord(BaseModel):
    """One line of `calls.jsonl`, typed, with where it sits in the run.

    Fields a call written before #453 or #454 lacks (its times, its subjects)
    load as None. Extra fields a newer writer added are kept.
    """

    model_config = ConfigDict(extra="allow")

    # Its position in `calls.jsonl`, from 0.
    index: int
    # The call label it was issued under (`ModelClient.complete`'s `stage`).
    stage: str
    # The step of `stages.STAGES` whose calls carry that label, or None for a
    # label no step issues.
    step: str | None = None
    key: str
    # `provider` for a live call, `recording` for one replayed.
    served_from: str
    model: str | None = None
    provider: str | None = None
    usage: dict[str, Any] = Field(default_factory=dict)
    # Provider time this run, live calls only.
    seconds: float | None = None
    # What the call took when it was recorded, replayed calls included.
    recorded_seconds: float | None = None
    started_at: str | None = None
    ended_at: str | None = None
    subjects: CallSubjects | None = None
    # The controls a completion ran under, from its transcript. Absent from an
    # embedding, which sends none: `completion` says which it was.
    controls: dict[str, Any] | None = None
    completion: bool = True
    label: str | None = None

    @property
    def live(self) -> bool:
        return self.served_from == SERVED_FROM_PROVIDER


class Counted(BaseModel):
    count: int
    noun: str


class StageLine(BaseModel):
    """One line of `stages.jsonl` (#453), typed. Extra fields are kept."""

    model_config = ConfigDict(extra="allow")

    name: str
    kind: str
    status: str
    started_at: str | None = None
    ended_at: str | None = None
    # Wall clock, measured around the step.
    seconds: float | None = None
    calls: int = 0
    call_seconds: float | None = None
    recorded_call_seconds: float | None = None
    given: Counted | None = None
    produced: Counted | None = None
    skipped_because: str | None = None
    output: str | None = None
    reads: list[str] = Field(default_factory=list)


class StageView(BaseModel):
    """One step of a run and its figures: its line, and its calls summarized by
    `usage.summarize` with every call label the step issues counted under the
    step's name.

    `phase` is the part of the pipeline the step belongs to (`stages.PHASES`),
    for grouping the steps (#458); None for a step this version does not know.
    """

    line: StageLine
    usage: StageUsage
    phase: str | None = None


class RunParts(BaseModel):
    """Which parts of a run directory exist. Absent is a valid answer: an older
    run, or one that failed before writing the part."""

    calls: bool
    stages: bool
    # The steps with a saved output file, in step order.
    outputs: list[str] = Field(default_factory=list)
    review: bool
    decompose_result: bool


LabelSource = Literal["model", "task sentence", "file name"]


class RunLabel(BaseModel):
    """What a run is about, in a few words, and where those words came from (#492).

    `model` is the label the run's label call wrote to `run.json`. A run with
    none (written before #492, or whose call failed) gets a fallback computed
    here and never written back: the first sentence of its Task section,
    shortened (`task sentence`), or else its task file's name (`file name`).
    `task_file` is the task file's name, shown beside the label.
    """

    text: str
    source: LabelSource
    task_file: str | None = None


class RunListEntry(BaseModel):
    """One run as the list shows it, read from its `run.json` alone.

    `run.totals` holds the model-call figures the run wrote when it ended; it is
    None for a run still going and for one recorded before #456. `run.error`
    names the step a failed run stopped in.
    """

    run: RunRecord
    # The run's result in a word: a check's verdict, a decompose run's
    # obligation count, or, for a run that did not complete, its status.
    result: str
    wall_seconds: float | None = None
    format_supported: bool
    # The run's status as it stands now (`run_status`): the stored one, except
    # that a run stored as running whose process is gone is `interrupted`
    # (#463). `process_alive` is None when that could not be checked.
    status: RunStatus = "completed"
    process_alive: bool | None = None
    # For a run that has not ended: the step it is in, or, for one interrupted,
    # the last step it reached, from `run.current_stage`. None otherwise.
    stage: str | None = None
    # For a run with no recorded end (still going, or interrupted with its
    # process gone): its model-call figures so far, summed by `usage.summarize`
    # over `calls.jsonl` as it stands. `run.totals` is written only at the end.
    totals_so_far: RunTotals | None = None
    # What the run is about (#492). None only for a run with no task file.
    label: RunLabel | None = None


class UnreadableRun(BaseModel):
    run_id: str
    reason: str


class RunList(BaseModel):
    runs: list[RunListEntry] = Field(default_factory=list)
    # Directories under the runs root with no readable `run.json`.
    unreadable: list[UnreadableRun] = Field(default_factory=list)
    # Bytes every run directory under the runs root takes on disk, filters
    # ignored, readable or not (#465): what `acceptance runs prune` can free.
    disk_bytes: int = 0


class RunSummary(BaseModel):
    """One run: what it was, how long it took, and what its calls cost.

    `totals` and `by_label` are `usage.summarize` over `calls.jsonl`, exactly
    what the footer the run printed was rendered from. `by_label` is the
    footer's rows, one per call label.

    `rationale` is the verdict's own one-sentence reason, exactly as the
    verdict step saved it (`CompletionResult.rationale`); None for a run whose
    verdict step saved no output, which includes every decompose run (#458).
    """

    run: RunRecord
    result: str
    rationale: str | None = None
    wall_seconds: float | None = None
    totals: RunTotals
    by_label: list[StageUsage] = Field(default_factory=list)
    parts: RunParts
    # What the run is about (#492), as the list shows it.
    label: RunLabel | None = None


class StepInProgress(BaseModel):
    """A step of a run that has not finished (#463): the one running now, the
    one a dead run was in, or one still to come. Figures are as they stand."""

    name: str
    kind: str | None = None
    phase: str | None = None
    # When it began; None for a step still to come.
    started_at: str | None = None
    # Lines in `calls.jsonl` attributed to the step so far, and those calls
    # summarized; zero and None for a step still to come.
    calls: int = 0
    usage: StageUsage | None = None


class RunProgress(BaseModel):
    """Where a run stands (#463).

    `status` is `run_status`'s: the stored status, except that a run stored as
    running whose process is gone is `interrupted`. For a running run,
    `current` is the step it is in and `upcoming` the steps its command runs
    that have not started, in order. For an interrupted run, `current` is the
    step it was in when it stopped, when it had not finished it. A finished
    step is in `RunView.stages`, never here.
    """

    status: RunStatus
    process_alive: bool | None = None
    current: StepInProgress | None = None
    upcoming: list[StepInProgress] = Field(default_factory=list)
    # The last step the run reached: the one it is in, or else the last one it
    # finished. None before its first step.
    last_stage: str | None = None


class RunView(BaseModel):
    """`acceptance run <id>`: the summary, and the steps in the order they ran.
    `stages` is None for a run directory without `stages.jsonl`. `progress`
    says where a run stands, for one that is still going or died (#463)."""

    summary: RunSummary
    stages: list[StageView] | None = None
    progress: RunProgress | None = None


class GivenInput(BaseModel):
    """One earlier step whose output this step read, as its line names it
    (`StageLine.reads`), with what that step produced (#459)."""

    stage: str
    # That step's number in this run, from 1; None when the run has no line for it.
    position: int | None = None
    produced: Counted | None = None
    # Why that step did nothing, as it stored it; None when it did something.
    skipped_because: str | None = None


class ReusedItem(BaseModel):
    """An item a step took from an earlier review rather than producing it
    again: a defect set, a pair verdict, an obligation's judgement or a
    recommendation whose stored `carried_from` (or `carried_forward_from`) is set."""

    kind: str
    id: str
    # The stored value: the revision the item was established against.
    carried_from: str | None = None


class StageFigures(BaseModel):
    """A step's figures beyond its usage row, each read off its calls (#459)."""

    # Fraction of prompt tokens served from cache, over the calls that reported
    # it (`StageUsage.cached_prompt_share`); None when none did.
    cached_share: float | None = None
    # The most calls in flight at one moment, from each call's recorded start
    # and end; None when no call recorded both.
    max_concurrent: int | None = None
    # The distinct controls the step's completions ran under, as each call's
    # line stores them, in the order first seen.
    controls: list[dict[str, Any]] = Field(default_factory=list)


class StageDetail(BaseModel):
    """`acceptance run <id> --stage <name>`.

    Beyond the step's line, output and calls, it carries what the stage screen
    (#459) shows and the CLI prints: what the step does, where it sits in the
    run, what it was given and by which step, what it held back and why, what
    it reused from an earlier review, and, for the steps whose outputs refer to
    claims or defects by id, those claims and defects with what later steps did
    to each. A step this version does not know (named in the run's record but
    not in `stages.STAGES`) is still returned: its output unparsed, its calls by
    label.
    """

    run_id: str
    name: str
    # One sentence saying what the step does (`stages.PURPOSES`); None for a
    # step this version does not know.
    purpose: str | None = None
    # None when the run has no line for the step (no `stages.jsonl`, or the
    # step never ran).
    stage: StageView | None = None
    # Its number among the run's steps, from 1, and how many steps the run has.
    position: int | None = None
    steps: int = 0
    previous: str | None = None
    next: str | None = None
    given: list[GivenInput] = Field(default_factory=list)
    # The saved output with its envelope; None when the step saved none.
    output: StageOutputFile | None = None
    held_back: list[HeldBack] = Field(default_factory=list)
    reused: list[ReusedItem] = Field(default_factory=list)
    # The run's claims (unit classification's), for a step whose output holds
    # obligations citing claims by id.
    claims: list[Claim] = Field(default_factory=list)
    # Each enumerated obligation's defects and what later steps did to each,
    # for defect enumeration and pair mapping.
    traces: list[ObligationTrace] = Field(default_factory=list)
    figures: StageFigures = Field(default_factory=StageFigures)
    calls: list[CallRecord] = Field(default_factory=list)


class Recording(BaseModel):
    """A call's recording in `.acceptance/cache/transcripts/`, by its key."""

    model_config = ConfigDict(extra="allow")

    request: dict[str, Any] = Field(default_factory=dict)
    # The schema the answer was constrained to; None for an embedding.
    response_schema: dict[str, Any] | None = None
    # The determinism controls the request asked for.
    controls_requested: dict[str, Any] = Field(default_factory=dict)
    # What the provider honoured; None when the recording does not say.
    controls_applied: dict[str, Any] | None = None
    response: Any = None
    usage: dict[str, Any] = Field(default_factory=dict)
    stop_reason: str | None = None


class SavedRecord(BaseModel):
    """One item a call was asked about, as the run saved it (#460).

    Read from the saved output of a step that ran before the call's step, by
    the item's kind and id: never parsed back out of the prompt. `record` is
    None when no earlier step saved one, and the call screen then points to the
    messages, which hold what the model was actually given.
    """

    # A subject kind (`call_subjects.SubjectKind`), or `whole` for an input
    # the call surveyed as a whole (`id` is then `mandate` or `change`).
    kind: str
    id: str
    # The step whose saved output holds the record, and its number in the run.
    stage: str | None = None
    position: int | None = None
    record: Any = None
    # For a claim listed because an obligation the call was asked about cites
    # it: that obligation's id. None for an item the call's subjects name.
    cited_by: str | None = None


class MessageSharing(BaseModel):
    """Whether one message of a call's request is the same in every call
    issued under the same label in the run: the stage's instructions are, its
    data is not. Compared by content, over the recordings still on disk."""

    # The message's position in `request.messages` (or `request.input`, for
    # an embedding), from 0.
    index: int
    # Calls under this label in the run, and how many of their recordings
    # could be read and compared (this call's included).
    calls: int
    compared: int
    # True when every compared recording holds this exact message at this
    # position; None when this call's is the only recording compared.
    same_in_every_call: bool | None = None


class CallLink(BaseModel):
    """A call named from another call's screen."""

    # Its number in the run, from 1 (`CallRecord.index` + 1).
    number: int
    key: str
    step: str | None = None
    subjects: CallSubjects | None = None


class UsedBy(BaseModel):
    """A later step that used what a call produced (#460).

    Either its calls name something the call produced among their subjects
    (`calls`, with the items they name in `named`), or the step read the
    output of the call's own step (`reads_output`), or both.
    """

    stage: str
    position: int | None = None
    reads_output: bool = False
    calls: list[CallLink] = Field(default_factory=list)
    named: list[str] = Field(default_factory=list)


class CallDetail(BaseModel):
    """`acceptance run <id> --call <key or number>`: the call, joined to its
    recording, and what the call screen (#460) shows around it.

    A run can issue one request twice; `occurrences` lists every position in
    `calls.jsonl` the key holds. Asked by key, `call` is the first of them;
    asked by number, it is that one.

    Everything past `recording` is built from the run record and the saved
    step outputs, so it is there even when the recording has been deleted:
    `fields`, `used_by` and `obligations` from the call's subjects, and
    `produced` from its subjects and, when the recording is there, its answer.
    """

    run_id: str
    call: CallRecord
    occurrences: list[int] = Field(default_factory=list)
    recording_path: str
    # True when the recording has been deleted since the run: the call is
    # still returned, with the usage `calls.jsonl` holds for it.
    recording_missing: bool
    recording: Recording | None = None
    # The question the call answered, in words, with what it was asked about
    # set in backticks (`stages.QUESTIONS`); None for a label no step issues.
    question: str | None = None
    # The call's step, its number in the run, and the step's calls in run order.
    step_position: int | None = None
    step_calls: int = 0
    # This call's place among its step's calls, from 1.
    position_in_step: int | None = None
    previous: CallLink | None = None
    next: CallLink | None = None
    # The items the call was asked about, as the run saved them.
    fields: list[SavedRecord] = Field(default_factory=list)
    # One entry per message of the request; empty when the recording is gone.
    message_sharing: list[MessageSharing] = Field(default_factory=list)
    # The response parsed from the JSON string the recording stores; None for
    # an embedding, a missing recording, or a response that does not parse
    # (`answer_error` then says why).
    answer: Any = None
    answer_error: str | None = None
    # The ids of what the call produced, for `used_by`.
    produced: list[str] = Field(default_factory=list)
    used_by: list[UsedBy] = Field(default_factory=list)
    # The obligations the call bears on, where following it ends.
    obligations: list[str] = Field(default_factory=list)


class Rating(BaseModel):
    """An obligation's evidence rating, with the denominator it rests on."""

    evidence_class: str | None = None
    enumerated_defects: int = 0
    covered_defects: int = 0
    achieved_evidence_tier: str | None = None


class StageCalls(BaseModel):
    stage: str
    calls: list[CallRecord] = Field(default_factory=list)


# --- one obligation's chain, for the Obligation screen (#461) ----------------


class ChainState(str, Enum):
    """Whether one step of an obligation's chain is drawn, and if not, why."""

    # The run holds what this step produced for the obligation.
    SHOWN = "shown"
    # The step has nothing to say about this obligation by design: a decompose
    # run ends before it, or no test is owed. `ChainStep.note` says which.
    NOT_APPLICABLE = "not applicable"
    # The step should have produced something and the run holds nothing: it
    # stopped first, or the step held the obligation back. `note` says which.
    NOT_IN_RECORD = "not in record"


class ChainStep(BaseModel):
    """One of the six steps of an obligation's chain, top to bottom.

    `stage` names the step of the run that produced it, and `calls` the calls
    of that step that were about this obligation, its claims or its defects:
    each is the "open the call" link. A step that made no model call (support
    derivation is arithmetic) has none, and `kind` says so.
    """

    n: int
    title: str
    stage: str
    # The step's place in the run's own step record, from 1; None when the run
    # recorded no line for it.
    position: int | None = None
    # `local`, `model` or `sandboxed tests`, from the run's step record.
    kind: str | None = None
    state: ChainState = ChainState.SHOWN
    note: str | None = None
    calls: list[CallLink] = Field(default_factory=list)


class ChainCalls(BaseModel):
    """The calls one step made about one item."""

    stage: str
    position: int | None = None
    calls: list[CallLink] = Field(default_factory=list)


class SharedClaim(BaseModel):
    """A claim this obligation cites, and the other obligations that cite it."""

    claim_id: str
    obligations: list[str] = Field(default_factory=list)


class DefectState(str, Enum):
    """What the run concluded about one defect, in `defects/support.py`'s terms.

    A defect is `killed` when some verdict says a test fails on it; `in_code`
    when it is not killed and the mutation stage found the delivered code
    already has it (`already_present`), so no edit could add it and no test
    could fail on its being added; `unknown` when it is neither and a pair about
    it was offered to a judge and never answered (or passed under an unverified
    edit), which is what that module counts as unknown; `survived` otherwise —
    every verdict passes, or the prefilter proved no test reaches it, or no test
    was paired with it.

    `in_code` is a presentation state only (#524). The rating counts such a
    defect exactly as before — not killed, and unknown or survived by its pairs
    — and the stored review is not changed.
    """

    KILLED = "killed"
    IN_CODE = "in_code"
    SURVIVED = "survived"
    UNKNOWN = "unknown"


def tier_name(tier: EvidenceTier | int | None) -> str | None:
    """A stored evidence tier by its name (`static`, `defect-killed`, ...)."""
    if tier is None:
        return None
    return EvidenceTier(tier).name.lower().replace("_", "-")


class DefectConclusion(BaseModel):
    """One defect of the obligation, and what the run concluded about it.

    `tier` is the stored tier of the verdict the conclusion rests on: for a
    killed defect, the strongest tier among the verdicts that kill it; for a
    survived one, the weakest among all its verdicts. None when no verdict
    exists, so no tier was stored. It is never raised: a verdict made by
    reading stays `static` whatever an unverified edit observed.
    """

    defect_id: str
    state: DefectState
    tier: str | None = None
    # The tests a verdict says fail on it.
    caught_by: list[str] = Field(default_factory=list)
    # An edit was built and the tests run against it (outcome killed or survived).
    edit_run: bool = False
    # A test was read against it: a verdict by Jev or the model.
    read: bool = False
    # Unjudged pairs the rating counts as unknown (offered and not answered).
    unanswered: int = 0
    # The calls about this defect, by the step that made them.
    calls: list[ChainCalls] = Field(default_factory=list)


class RatingRule(BaseModel):
    """One line of the rule `defects/support.py::_class_for` applies."""

    when: str
    gives: str
    applies: bool = False


class PriorRating(BaseModel):
    """The obligation's rating in the run this one continues (`--continue`)."""

    run_id: str
    # False when the continued run is not under this runs root, or holds no
    # obligation by this id.
    found: bool = False
    evidence_class: str | None = None
    enumerated_defects: int | None = None
    covered_defects: int | None = None
    # Whether the rating moved; None when nothing was found to compare.
    changed: bool | None = None


class RecommendationStep(BaseModel):
    """A test recommended for one surviving defect.

    `confirmed` is whether the recommended test has been run against the
    defect and seen to catch it. Nothing in a run does that yet, so it is
    always False, and stored as such rather than left for a reader to assume.
    """

    recommendation: TestRecommendation
    # Carried from the prior review rather than asked for in this run (#275).
    carried: bool = False
    confirmed: bool = False


class ObligationView(BaseModel):
    """`acceptance run <id> --obligation <id>`: one obligation through the run.

    Each part is None or empty when the run did not produce it — a decompose
    run has no defects, a run that failed early has no coverage.
    """

    run_id: str
    obligation_id: str
    # The run's last word on the obligation: the saved review's copy, or else
    # the copy in the latest step output that holds one.
    obligation: Obligation | None = None
    # Where `obligation` was read from: `review.json` or a step's name.
    obligation_from: str | None = None
    claims: list[Claim] = Field(default_factory=list)
    trace: ObligationTrace
    coverage: ImplementationCoverage | None = None
    rating: Rating | None = None
    # The calls about the obligation, its claims or its defects, grouped by the
    # step that made them, in step order.
    calls: list[StageCalls] = Field(default_factory=list)

    # --- the Obligation screen's chain (#461) ---------------------------------
    command: str | None = None
    task_path: str | None = None
    # Its place among the run's obligations, from 1, and how many there are.
    position: int | None = None
    total: int = 0
    previous: str | None = None
    next: str | None = None
    # The six steps, in order, each with the step that produced it and its calls.
    steps: list[ChainStep] = Field(default_factory=list)
    # Step 2: for each cited claim, the other obligations built from it.
    shared_claims: list[SharedClaim] = Field(default_factory=list)
    # Step 3: why enumeration held the obligation back, as stored.
    enumeration_held_back: str | None = None
    # Step 3: whether the run ran the project's tests, and why, as stored.
    execution: ExecutionDecision | None = None
    defects: list[DefectConclusion] = Field(default_factory=list)
    # Step 4: the stored derivation, and the rule it applied.
    support: DerivedSupport | None = None
    rules: list[RatingRule] = Field(default_factory=list)
    prior: PriorRating | None = None
    # Step 5: why coverage held the obligation back, as stored.
    coverage_held_back: str | None = None
    # Step 6.
    recommendations: list[RecommendationStep] = Field(default_factory=list)
    unobtained: list[UnobtainedRecommendation] = Field(default_factory=list)
    # The run's open questions whose text overlaps a claim this obligation cites.
    open_questions: list[OpenQuestion] = Field(default_factory=list)


class ObligationLine(BaseModel):
    """One obligation as the run's obligation list shows it."""

    id: str
    description: str
    type: str
    required_evidence: str
    satisfied_by_absence: bool = False
    # The stored rating and its denominator; None when the run rated nothing.
    evidence_class: str | None = None
    enumerated_defects: int = 0
    covered_defects: int = 0
    # Defects with an unanswered pair (`DerivedSupport.unknown`), when derived.
    unknown_defects: int | None = None
    achieved_evidence_tier: str | None = None
    coverage_status: str | None = None


class ObligationList(BaseModel):
    """`acceptance run <id> --obligation` with no id: the run's obligations."""

    run_id: str
    command: str
    # Where the list was read from: `review.json` or a step's name.
    source: str | None = None
    obligations: list[ObligationLine] = Field(default_factory=list)
    open_questions: list[OpenQuestion] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# The read layer.
# ---------------------------------------------------------------------------

_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def run_label(record: RunRecord, directory: Path | str) -> RunLabel | None:
    """What the run is about: its stored label, or else a fallback (#492).

    The fallback reads the task text the run saved at its first step
    (`outputs/input-reading.json`), never the task file on disk, which may have
    changed since. Nothing is written back. None for a run with no task file.
    """
    task_file = Path(record.task_path).name if record.task_path else None
    if record.label:
        return RunLabel(text=record.label, source="model", task_file=task_file)
    try:
        saved = read_stage_output(directory, "input reading")
    except (OSError, ValueError, ValidationError):
        saved = None
    if isinstance(saved, InputReadingOutput):
        sentence = fallback_label(saved.task_text)
        if sentence:
            return RunLabel(text=sentence, source="task sentence", task_file=task_file)
    if task_file is None:
        return None
    return RunLabel(text=task_file, source="file name", task_file=task_file)


def _wall_seconds(record: RunRecord) -> float | None:
    if record.ended_at is None:
        return None
    try:
        started = datetime.fromisoformat(record.started_at)
        ended = datetime.fromisoformat(record.ended_at)
    except ValueError:
        return None
    return (ended - started).total_seconds()


def _result(record: RunRecord, status: str | None = None) -> str:
    """The run's result in a word. `status` is the run's status as it stands
    (`run_status`), when the caller has it; else the stored one."""
    status = status or record.status
    if status != "completed":
        return status
    outcome = record.outcome or {}
    if "verdict" in outcome:
        return str(outcome["verdict"])
    if "obligation_count" in outcome:
        return f"{outcome['obligation_count']} obligations"
    return record.status


def _matches(
    record: RunRecord,
    command: str | None,
    outcome: str | None,
    task: str | None,
    status: str | None = None,
    label: RunLabel | None = None,
) -> bool:
    if command is not None and record.command != command:
        return False
    if outcome is not None and outcome not in {
        status or record.status,
        _result(record, status),
        str((record.outcome or {}).get("verdict")),
    }:
        return False
    if task is None or task == record.task_digest or task in (record.task_path or ""):
        return True
    # The label as listed, stored or fallback (#502), case ignored.
    return label is not None and task.casefold() in label.text.casefold()


def _call_record(index: int, raw: dict[str, Any]) -> CallRecord:
    step = stage_for_call(raw.get("stage") or "")
    return CallRecord.model_validate(
        {
            **raw,
            "index": index,
            "step": step.name if step is not None else None,
            "completion": "controls" in raw,
        }
    )


def _step_usage(name: str, calls: list[CallRecord]) -> StageUsage:
    raw = [c.model_dump(mode="json") | {"stage": name} for c in calls]
    summarized = summarize_usage(raw).stages
    return summarized[0] if summarized else StageUsage(stage=name)


def _recording(raw: dict[str, Any]) -> Recording:
    request = raw.get("request") or {}
    return Recording(
        **{k: v for k, v in raw.items() if k not in Recording.model_fields},
        request=request,
        response_schema=request.get("response_schema"),
        controls_requested={
            name: request[name]
            for name in ("temperature", "seed", "reasoning_effort")
            if name in request
        },
        controls_applied=raw.get("controls_applied"),
        response=raw.get("response"),
        usage=raw.get("usage") or {},
        stop_reason=raw.get("stop_reason"),
    )


class Runs:
    """Every run under `root`, and the recordings their calls were served from.

    `transcripts` is where recordings are looked up. Left out, each run's own
    `run_config.transcript_root` is used, which is where its calls went.
    """

    def __init__(
        self, root: Path | str = DEFAULT_RUNS_ROOT, transcripts: Path | str | None = None
    ) -> None:
        self.root = Path(root)
        self.transcripts = Path(transcripts) if transcripts is not None else None

    # -- locating ---------------------------------------------------------

    def directory(self, run_id: str) -> Path:
        """The run's directory. Refuses an id that could name a path elsewhere."""
        if not _SAFE_ID.match(run_id):
            raise RunNotFound(f"no run {run_id!r}")
        directory = self.root / run_id
        if not (directory / RUN_FILE).is_file():
            raise RunNotFound(f"no run {run_id!r} under {self.root}")
        return directory

    def _open(self, run_id: str) -> tuple[Path, RunRecord]:
        directory = self.directory(run_id)
        record = read_run(directory)
        required = REQUIRED_FILES.get(record.format_version)
        if required is None:
            raise RunFormatError(
                f"run {run_id} was written in format {record.format_version}; "
                f"this reader knows {sorted(REQUIRED_FILES)}"
            )
        missing = sorted(name for name in required if not (directory / name).is_file())
        if missing:
            raise RunFormatError(f"run {run_id} lacks {', '.join(missing)}")
        return directory, record

    def _calls(self, directory: Path) -> list[CallRecord]:
        return [_call_record(i, raw) for i, raw in enumerate(read_calls(directory))]

    def _store(self, record: RunRecord) -> TranscriptStore:
        if self.transcripts is not None:
            return TranscriptStore(self.transcripts)
        root = record.run_config.get("transcript_root") or DEFAULT_TRANSCRIPT_ROOT
        return TranscriptStore(root)

    # -- the questions ----------------------------------------------------

    def list_runs(
        self, *, command: str | None = None, outcome: str | None = None, task: str | None = None
    ) -> RunList:
        """Every run, newest first, reading only each run's `run.json`.

        `command` matches `check` or `decompose`. `outcome` matches a run's
        status (`completed`, `failed`, `interrupted`, `running`), its verdict,
        or its result as listed. `task` matches the task file's digest, any
        part of its path, or any part of the run's label as listed, case
        ignored.
        """
        listing = RunList()
        if not self.root.is_dir():
            return listing
        for child in sorted(self.root.iterdir()):
            if not child.is_dir():
                continue
            listing.disk_bytes += directory_bytes(child)
            try:
                record = read_run(child)
            except FileNotFoundError:
                listing.unreadable.append(UnreadableRun(run_id=child.name, reason="no run.json"))
                continue
            except (ValueError, ValidationError) as error:
                listing.unreadable.append(
                    UnreadableRun(run_id=child.name, reason=f"run.json unreadable: {error}")
                )
                continue
            status, alive = run_status(record)
            label = run_label(record, child)
            if not _matches(record, command, outcome, task, status, label):
                continue
            listing.runs.append(
                RunListEntry(
                    run=record,
                    result=_result(record, status),
                    wall_seconds=_wall_seconds(record),
                    format_supported=record.format_version in REQUIRED_FILES,
                    status=status,
                    process_alive=alive,
                    stage=_stage_reached(record) if record.status == "running" else None,
                    # Read only for a run with no recorded end, so a long history
                    # of finished runs is still listed from `run.json` alone.
                    totals_so_far=summarize_usage(read_calls(child)).totals()
                    if record.status == "running"
                    else None,
                    label=label,
                )
            )
        listing.runs.sort(key=lambda entry: (entry.run.started_at, entry.run.run_id), reverse=True)
        return listing

    def summary(self, run_id: str) -> RunSummary:
        directory, record = self._open(run_id)
        usage = summarize_usage(read_calls(directory))
        verdict = read_stage_output(directory, "verdict")
        return RunSummary(
            run=record,
            result=_result(record, run_status(record)[0]),
            rationale=verdict.completion.rationale if isinstance(verdict, VerdictOutput) else None,
            wall_seconds=_wall_seconds(record),
            totals=usage.totals(),
            by_label=usage.stages,
            parts=RunParts(
                calls=(directory / CALLS_FILE).is_file(),
                stages=(directory / STAGES_FILE).is_file(),
                outputs=[
                    stage.name
                    for stage in STAGES
                    if (directory / output_file(stage.name)).is_file()
                ]
                if (directory / OUTPUTS_DIRECTORY).is_dir()
                else [],
                review=(directory / REVIEW_FILE).is_file(),
                decompose_result=(directory / DECOMPOSE_RESULT_FILE).is_file(),
            ),
            label=run_label(record, directory),
        )

    def stages(self, run_id: str) -> list[StageView] | None:
        """The run's steps in the order they ran, each with its figures; None
        when the directory has no `stages.jsonl`."""
        directory, _ = self._open(run_id)
        lines = _jsonl(directory / STAGES_FILE)
        if lines is None:
            return None
        calls = self._calls(directory)
        return [
            StageView(
                line=StageLine.model_validate(line),
                usage=_step_usage(line["name"], [c for c in calls if c.step == line["name"]]),
                phase=_phase(line["name"]),
            )
            for line in lines
        ]

    def run(self, run_id: str) -> RunView:
        stages = self.stages(run_id)
        return RunView(
            summary=self.summary(run_id), stages=stages, progress=self.progress(run_id, stages)
        )

    def progress(self, run_id: str, stages: list[StageView] | None = None) -> RunProgress:
        """Where the run stands (#463): its status as it stands now, the step it
        is in with the calls that step has completed so far, and the steps
        still to come.

        Read off the files as they are at this moment, so two reads a second
        apart can differ for a run still going. `stages` is the run's finished
        steps when the caller has already read them.
        """
        directory, record = self._open(run_id)
        if stages is None:
            stages = self.stages(run_id)
        finished = [view.line.name for view in stages or []]
        status, alive = run_status(record)
        started = record.current_stage
        current = None
        if started is not None and started.name not in finished and status != "completed":
            calls = [c for c in self._calls(directory) if c.step == started.name]
            known = STAGE_BY_NAME.get(started.name)
            current = StepInProgress(
                name=started.name,
                kind=known.kind.value if known is not None else None,
                phase=_phase(started.name),
                started_at=started.started_at,
                calls=len(calls),
                usage=_step_usage(started.name, calls),
            )
        upcoming = []
        if status == "running":
            begun = {*finished, *([current.name] if current is not None else [])}
            upcoming = [
                StepInProgress(name=stage.name, kind=stage.kind.value, phase=stage.phase or None)
                for stage in stages_for(record.command)
                if stage.name not in begun
            ]
        if current is not None:
            last = current.name
        elif finished:
            last = finished[-1]
        else:
            last = started.name if started is not None else None
        return RunProgress(
            status=status, process_alive=alive, current=current, upcoming=upcoming, last_stage=last
        )

    def stage(self, run_id: str, name: str) -> StageDetail:
        """One step, named as `stages.STAGES` names it, by its output file's
        slug (`defect-enumeration`), or as the run's own record names it (a
        step this version does not know)."""
        directory, _ = self._open(run_id)
        views = self.stages(run_id) or []
        resolved = _resolve_stage(name, [v.line.name for v in views])
        index = next((i for i, v in enumerate(views) if v.line.name == resolved), None)
        view = views[index] if index is not None else None
        known = resolved in STAGE_BY_NAME
        calls = [
            c
            for c in self._calls(directory)
            if c.step == resolved or (not known and c.step is None and c.stage == resolved)
        ]
        if view is not None and not known:
            # A step no `Stage` names: its calls are summed under its own name.
            view = view.model_copy(update={"usage": _step_usage(resolved, calls)})
        saved = read_stage_output_file(directory, resolved)
        parsed = _parsed(saved)
        positions = {v.line.name: i + 1 for i, v in enumerate(views)}
        lines = {v.line.name: v.line for v in views}
        given = [
            GivenInput(
                stage=read,
                position=positions.get(read),
                produced=lines[read].produced if read in lines else None,
                skipped_because=lines[read].skipped_because if read in lines else None,
            )
            for read in (view.line.reads if view is not None else [])
        ]
        usage = view.usage if view is not None else _step_usage(resolved, calls)
        return StageDetail(
            run_id=run_id,
            name=resolved,
            purpose=PURPOSES.get(resolved),
            stage=view,
            position=index + 1 if index is not None else None,
            steps=len(views),
            previous=views[index - 1].line.name if index else None,
            next=views[index + 1].line.name
            if index is not None and index + 1 < len(views)
            else None,
            given=given,
            output=saved,
            held_back=list(getattr(parsed, "held_back", None) or []),
            reused=_reused(parsed),
            claims=_cited_claims(directory, parsed),
            traces=[
                obligation_trace(directory, s.obligation_id) for s in read_defect_sets(directory)
            ]
            if resolved in _TRACED
            else [],
            figures=StageFigures(
                cached_share=usage.cached_prompt_share,
                max_concurrent=_max_concurrent(calls),
                controls=_distinct([c.controls for c in calls if c.controls is not None]),
            ),
            calls=calls,
        )

    def call(self, run_id: str, ref: str) -> CallDetail:
        """One call, by its recording key or by its number in the run (from
        1, as every screen numbers calls)."""
        directory, record = self._open(run_id)
        calls = self._calls(directory)
        if _is_number(ref):
            number = int(ref)
            if not 1 <= number <= len(calls):
                raise RunNotFound(f"run {run_id} made {len(calls)} calls; there is no call {ref}")
            chosen = calls[number - 1]
        else:
            chosen = next((c for c in calls if c.key == ref), None)
            if chosen is None:
                raise RunNotFound(f"run {run_id} made no call with recording key {ref}")
        key = chosen.key
        store = self._store(record)
        path = store.path_for(key)
        raw = store.read(key) if _SAFE_ID.match(key) else None
        recording = _recording(raw) if raw is not None else None

        views = self.stages(run_id) or []
        order = [v.line.name for v in views] or [stage.name for stage in STAGES]
        positions = {v.line.name: i + 1 for i, v in enumerate(views)}
        step = chosen.step or chosen.stage
        siblings = [c for c in calls if (c.step or c.stage) == step]
        here = next(i for i, c in enumerate(siblings) if c.index == chosen.index)
        answer, answer_error = _answer(chosen, recording)
        outputs = _SavedOutputs(directory, order)
        produced = _produced(chosen, answer, outputs.raw(step), sole=len(siblings) == 1)
        return CallDetail(
            run_id=run_id,
            call=chosen,
            occurrences=[c.index for c in calls if c.key == key],
            recording_path=str(path),
            recording_missing=raw is None,
            recording=recording,
            question=_question(chosen),
            step_position=positions.get(step),
            step_calls=len(siblings),
            position_in_step=here + 1,
            previous=_link(siblings[here - 1]) if here > 0 else None,
            next=_link(siblings[here + 1]) if here + 1 < len(siblings) else None,
            fields=_fields(chosen, outputs, step, positions),
            message_sharing=_message_sharing(store, chosen, calls, recording),
            answer=answer,
            answer_error=answer_error,
            produced=produced,
            used_by=_used_by(chosen, produced, calls, views, order),
            obligations=_followed_obligations(chosen, produced, outputs),
        )

    def obligation(self, run_id: str, obligation_id: str) -> ObligationView:
        directory, _ = self._open(run_id)
        obligation, source = _find_obligation(directory, obligation_id)
        trace = obligation_trace(directory, obligation_id)
        if obligation is None and trace.defect_set is None:
            raise RunNotFound(f"run {run_id} holds no obligation {obligation_id!r}")

        claim_ids = [ref.id for ref in obligation.claims] if obligation is not None else []
        claim_set = read_stage_output(directory, "unit classification")
        claims = []
        if isinstance(claim_set, ClaimSet):
            claims = [c for c in (claim_set.claim(i) for i in claim_ids) if c is not None]

        coverage_output = read_stage_output(directory, "coverage classification")
        coverage = None
        if isinstance(coverage_output, CoverageOutput):
            coverage = next(
                (c for c in coverage_output.coverages if c.obligation_id == obligation_id), None
            )

        rating = None
        if obligation is not None:
            rating = Rating(
                evidence_class=_value(obligation.evidence_class),
                enumerated_defects=obligation.enumerated_defects,
                covered_defects=obligation.covered_defects,
                achieved_evidence_tier=tier_name(obligation.achieved_evidence_tier),
            )

        defect_ids = {d.defect.id for d in trace.defects}
        about = [
            c
            for c in self._calls(directory)
            if c.subjects is not None
            and (
                obligation_id in c.subjects.ids(SubjectKind.OBLIGATION)
                or defect_ids.intersection(c.subjects.ids(SubjectKind.DEFECT))
                or set(claim_ids).intersection(c.subjects.ids(SubjectKind.CLAIM))
            )
        ]
        order = {stage.name: i for i, stage in enumerate(STAGES)}
        steps = sorted({c.step or c.stage for c in about}, key=lambda s: (order.get(s, 99), s))
        grouped = [
            StageCalls(stage=step, calls=[c for c in about if (c.step or c.stage) == step])
            for step in steps
        ]
        view = ObligationView(
            run_id=run_id,
            obligation_id=obligation_id,
            obligation=obligation,
            obligation_from=source,
            claims=claims,
            trace=trace,
            coverage=coverage,
            rating=rating,
            calls=grouped,
        )
        return self._follow(view, directory)

    def obligations(self, run_id: str) -> ObligationList:
        """The run's obligations, each with its stored rating, the defects
        killed of those listed, and its coverage status; and the run's open
        questions."""
        directory, record = self._open(run_id)
        obligations, source = _all_obligations(directory)
        support = {s.obligation_id: s for s in _derived_support(directory)}
        return ObligationList(
            run_id=run_id,
            command=record.command,
            source=source,
            obligations=[
                ObligationLine(
                    id=o.id,
                    description=o.description,
                    type=o.type.value,
                    required_evidence=o.required_evidence.value,
                    satisfied_by_absence=o.satisfied_by_absence,
                    evidence_class=_value(o.evidence_class),
                    enumerated_defects=o.enumerated_defects,
                    covered_defects=o.covered_defects,
                    unknown_defects=support[o.id].unknown if o.id in support else None,
                    achieved_evidence_tier=tier_name(o.achieved_evidence_tier),
                    coverage_status=o.coverage_status,
                )
                for o in obligations
            ],
            open_questions=_open_questions(directory),
        )

    def compare(self, run_id: str, other_id: str) -> Any:
        """Two runs of one command side by side (#464): their inputs, what
        changed in the obligations and their ratings, and each step's time,
        calls and spend. Returns `runs_compare.RunComparison`."""
        from acceptance import runs_compare

        return runs_compare.compare(self, run_id, other_id)

    def compare_choices(self, run_id: str) -> Any:
        """The runs offered to compare `run_id` with, natural pairs first.
        Returns `runs_compare.CompareChoices`."""
        from acceptance import runs_compare

        return runs_compare.choices(self, run_id)

    def _follow(self, view: ObligationView, directory: Path) -> ObligationView:
        """`view` with the Obligation screen's chain filled in (#461): each of
        the six steps, the step and calls that produced it, and the stored
        records each step draws on."""
        record = read_run(directory)
        obligation = view.obligation
        oid = view.obligation_id
        everyone, _ = _all_obligations(directory)
        ids = [o.id for o in everyone]
        here = ids.index(oid) if oid in ids else None
        views = self.stages(view.run_id) or []
        positions = {v.line.name: i + 1 for i, v in enumerate(views)}
        kinds = {v.line.name: v.line.kind for v in views}
        calls = self._calls(directory)

        claim_ids = [c.id for c in view.claims]
        unit_ids = [c.unit_id for c in view.claims]
        defect_ids = [d.defect.id for d in view.trace.defects]
        decompose = record.command == "decompose"
        no_test = obligation is not None and not obligation.required_evidence.requires_tests

        enumeration = read_stage_output(directory, "defect enumeration")
        enumeration_held = _held_back(enumeration, oid)
        coverage_output = read_stage_output(directory, "coverage classification")
        coverage_held = _held_back(coverage_output, oid)
        executed = read_stage_output(directory, "execution tier")
        support = next((s for s in _derived_support(directory) if s.obligation_id == oid), None)
        recommended = read_stage_output(directory, "test recommendation")

        def step(n: int, title: str, stage: str, ids_: list[str], whole: bool = False) -> ChainStep:
            return ChainStep(
                n=n,
                title=title,
                stage=stage,
                position=positions.get(stage),
                kind=kinds.get(stage) or _stage_kind(stage),
                calls=[_link(c) for c in _naming(calls, stage, ids_, whole=whole)],
            )

        def off(s: ChainStep, state: ChainState, note: str) -> ChainStep:
            return s.model_copy(update={"state": state, "note": note, "calls": []})

        # An obligation that cites no claim was derived from a resolved open
        # question, which is where it was stated.
        origin = (
            "synthesis" if obligation is None or obligation.claims else "open-question judgment"
        )
        steps = []

        first = step(1, STEP_TITLES[1], "unit classification", claim_ids + unit_ids, whole=True)
        if obligation is not None and not obligation.claims:
            first = step(1, STEP_TITLES[1], origin, [oid]).model_copy(
                update={
                    "note": "This obligation cites no claim. It was derived from an open "
                    "question, and cites the task text that question was about."
                }
            )
        elif not view.claims:
            first = off(
                first,
                ChainState.NOT_IN_RECORD,
                "This run saved no claims for this obligation to cite.",
            )
        steps.append(first)

        second = step(2, STEP_TITLES[2], origin, [oid, *claim_ids], whole=True)
        if obligation is None:
            second = off(second, ChainState.NOT_IN_RECORD, "This run saved no copy of it.")
        steps.append(second)

        later = [
            step(3, STEP_TITLES[3], "defect enumeration", [oid]),
            step(4, STEP_TITLES[4], "support derivation", []),
            step(5, STEP_TITLES[5], "coverage classification", [oid], whole=True),
            step(6, STEP_TITLES[6], "test recommendation", [oid, *defect_ids]),
        ]
        if decompose:
            later = [off(s, ChainState.NOT_APPLICABLE, DECOMPOSE_NOTE) for s in later]
        else:
            third, fourth, fifth, sixth = later
            if no_test:
                third = off(third, ChainState.NOT_APPLICABLE, NO_TEST_NOTE)
                fourth = off(fourth, ChainState.NOT_APPLICABLE, NO_TEST_NOTE)
                sixth = off(sixth, ChainState.NOT_APPLICABLE, NO_TEST_NOTE)
            else:
                if view.trace.defect_set is None:
                    third = off(
                        third,
                        ChainState.NOT_IN_RECORD,
                        f"Defect enumeration held it back: {enumeration_held}"
                        if enumeration_held
                        else "This run saved no defect enumeration for it.",
                    )
                if support is None and (obligation is None or obligation.evidence_class is None):
                    fourth = off(fourth, ChainState.NOT_IN_RECORD, "This run saved no rating.")
                if recommended is None:
                    sixth = off(
                        sixth,
                        ChainState.NOT_IN_RECORD,
                        "This run saved no test recommendation output.",
                    )
            if view.coverage is None:
                fifth = off(
                    fifth,
                    ChainState.NOT_IN_RECORD,
                    f"Coverage classification held it back: {coverage_held}"
                    if coverage_held
                    else "This run saved no coverage record for it.",
                )
            later = [third, fourth, fifth, sixth]
        steps += later

        carried = []
        if isinstance(recommended, RecommendationOutput):
            carried = [r.defect_id for r in recommended.carried if r.obligation_id == oid]
        recommendations = [
            RecommendationStep(recommendation=r, carried=r.defect_id in carried)
            for d in view.trace.defects
            for r in d.recommendations
        ]
        unobtained = []
        if isinstance(recommended, RecommendationOutput):
            unobtained = [u for u in recommended.prescribed.unobtained if u.obligation_id == oid]

        return view.model_copy(
            update={
                "command": record.command,
                "task_path": record.task_path,
                "position": here + 1 if here is not None else None,
                "total": len(ids),
                "previous": ids[here - 1] if here else None,
                "next": ids[here + 1] if here is not None and here + 1 < len(ids) else None,
                "steps": steps,
                "shared_claims": [
                    SharedClaim(
                        claim_id=c,
                        obligations=[
                            o.id
                            for o in everyone
                            if o.id != oid and any(r.id == c for r in o.claims)
                        ],
                    )
                    for c in claim_ids
                ],
                "enumeration_held_back": enumeration_held,
                "execution": executed.decision
                if isinstance(executed, ExecutionTierOutput)
                else None,
                "defects": [_conclusion(d, calls, positions) for d in view.trace.defects],
                "support": support,
                "rules": _rules(support),
                "prior": self._prior(record, oid, obligation),
                "coverage_held_back": coverage_held,
                "recommendations": recommendations,
                "unobtained": unobtained,
                "open_questions": _questions_about(directory, obligation, view.claims),
            }
        )

    def _prior(
        self, record: RunRecord, obligation_id: str, obligation: Obligation | None
    ) -> PriorRating | None:
        """The obligation's rating in the run this one continues, if any."""
        if not record.continues:
            return None
        prior = PriorRating(run_id=record.continues)
        try:
            directory = self.directory(record.continues)
        except RunNotFound:
            return prior
        before, _ = _find_obligation(directory, obligation_id)
        if before is None:
            return prior
        prior.found = True
        prior.evidence_class = _value(before.evidence_class)
        prior.enumerated_defects = before.enumerated_defects
        prior.covered_defects = before.covered_defects
        if obligation is not None:
            prior.changed = (
                _value(before.evidence_class) != _value(obligation.evidence_class)
                or before.enumerated_defects != obligation.enumerated_defects
                or before.covered_defects != obligation.covered_defects
            )
        return prior

    def graph(self, run_id: str) -> Any:
        """One run's whole graph (#486): task text, claims, obligations,
        defects and tests, the links between them, each step's own output
        between task text and obligations and between defects and tests
        (#488), and every test discovery found.
        Returns `runs_graph.RunGraph`."""
        from acceptance import runs_graph

        directory, record = self._open(run_id)
        return runs_graph.build(directory, record)

    def report(self, run_id: str) -> ReportView:
        """The Report tab (#462): the run's stored review, read as
        `report.render_report` reads it; or, for a run that saved no review,
        its obligation breakdown from the saved unit classification, synthesis
        and linking outputs, as `cli.render_synthesis` prints it."""
        directory, record = self._open(run_id)
        view = ReportView(run_id=run_id, command=record.command, status=record.status)
        review = read_review(directory)
        if review is not None:
            reading = read_stage_output(directory, "input reading")
            view.review = review_report(review, getattr(reading, "task_text", None))
            return view
        claim_set = read_stage_output(directory, "unit classification")
        synthesis = read_stage_output(directory, "synthesis")
        linking = read_stage_output(directory, "obligation linking")
        if isinstance(claim_set, ClaimSet) and isinstance(synthesis, SynthesisOutput):
            final = linking if isinstance(linking, LinkingOutput) else synthesis
            view.breakdown = breakdown(
                claim_set,
                synthesis.obligations,
                final.obligations,
                synthesis.uncited,
                sources={
                    "units": "unit classification",
                    "claims": "unit classification",
                    "obligations": "obligation linking" if final is linking else "synthesis",
                    "uncited": "synthesis",
                },
            )
            return view
        view.missing = (
            "This run saved no review, and no unit classification and synthesis "
            "outputs to show a breakdown from."
            if record.status == "completed"
            else f"This run is {record.status} and saved no review or breakdown."
        )
        return view


def _stage_reached(record: RunRecord) -> str | None:
    """The step a run most recently began, from `run.json` alone."""
    return record.current_stage.name if record.current_stage is not None else None


def _value(item: Any) -> str | None:
    if item is None:
        return None
    return str(getattr(item, "value", item))


def _phase(name: str) -> str | None:
    stage = STAGE_BY_NAME.get(name)
    if stage is None or not stage.phase:
        return None
    return stage.phase


def _resolve_stage(name: str, in_run: Iterable[str] = ()) -> str:
    in_run = list(in_run)
    if name in STAGE_BY_NAME or name in in_run:
        return name
    for candidate in [*(stage.name for stage in STAGES), *in_run]:
        if output_file(candidate) == f"{OUTPUTS_DIRECTORY}/{name}.json":
            return candidate
    raise RunNotFound(f"no step {name!r}; the steps are: {', '.join(STAGE_BY_NAME)}")


# The steps whose detail carries each enumerated obligation's defect trace.
_TRACED = frozenset({"defect enumeration", "defect-to-test pair mapping"})


def _parsed(saved: StageOutputFile | None) -> BaseModel | None:
    """A saved output parsed into its step's model; None for a step this
    version has no model for, whose output stays a plain mapping."""
    if saved is None or saved.stage not in OUTPUT_MODELS:
        return None
    return saved.parsed()


def _reused(parsed: BaseModel | None) -> list[ReusedItem]:
    """The items in a step's output that it took from an earlier review."""
    if parsed is None:
        return []
    items: list[ReusedItem] = []
    for defect_set in getattr(parsed, "defect_sets", None) or []:
        if defect_set.carried_from:
            items.append(
                ReusedItem(
                    kind="defect set",
                    id=defect_set.obligation_id,
                    carried_from=defect_set.carried_from,
                )
            )
    for verdict in getattr(parsed, "verdicts", None) or []:
        if verdict.carried_from:
            items.append(
                ReusedItem(
                    kind="pair verdict",
                    id=f"{verdict.defect_id} / {verdict.test_id}",
                    carried_from=verdict.carried_from,
                )
            )
    for obligation in getattr(parsed, "obligations", None) or []:
        if isinstance(obligation, Obligation) and obligation.carried_forward_from:
            items.append(
                ReusedItem(
                    kind="obligation",
                    id=obligation.id,
                    carried_from=obligation.carried_forward_from,
                )
            )
    if isinstance(parsed, RecommendationOutput):
        items += [
            ReusedItem(kind="recommendation", id=r.defect_id, carried_from=None)
            for r in parsed.carried
        ]
    return items


def _cited_claims(directory: Path, parsed: BaseModel | None) -> list[Claim]:
    """The run's claims, when the step's output holds obligations that cite them."""
    obligations = getattr(parsed, "obligations", None) or []
    if not any(isinstance(o, Obligation) and o.claims for o in obligations):
        return []
    claim_set = read_stage_output(directory, "unit classification")
    return list(claim_set.claims) if isinstance(claim_set, ClaimSet) else []


def _instant(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value).timestamp()
    except ValueError:
        return None


def _max_concurrent(calls: list[CallRecord]) -> int | None:
    """The most calls in flight at one moment, from their recorded times."""
    events: list[tuple[float, int]] = []
    for call in calls:
        start, end = _instant(call.started_at), _instant(call.ended_at)
        if start is not None and end is not None:
            # An end sorts before a start at the same instant: touching is not overlapping.
            events += [(start, 1), (end, -1)]
    if not events:
        return None
    peak = current = 0
    for _, step in sorted(events):
        current += step
        peak = max(peak, current)
    return peak


def _distinct(values: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: list[dict[str, Any]] = []
    for value in values:
        if value not in seen:
            seen.append(value)
    return seen


# --- one call (#460) ------------------------------------------------------------


def _is_number(ref: str) -> bool:
    """A call number rather than a recording key: a recording key is 64 hex
    digits, a call number a handful of decimal ones."""
    return ref.isdigit() and len(ref) < 12


def _link(call: CallRecord) -> CallLink:
    return CallLink(
        number=call.index + 1, key=call.key, step=call.step or call.stage, subjects=call.subjects
    )


_PLURALS = {
    SubjectKind.OBLIGATION: "obligations",
    SubjectKind.DEFECT: "defects",
    SubjectKind.TEST: "tests",
    SubjectKind.CLAIM: "claims",
    SubjectKind.OPEN_QUESTION: "open questions",
    SubjectKind.HUNK: "changed hunks",
}


def subjects_phrase(subjects: CallSubjects | None) -> str:
    """What a call was asked about, as a phrase for its question: one item by
    kind and id (the id in backticks), several by count, a whole input by name.
    """
    if subjects is None:
        return "what it was given"
    groups: dict[SubjectKind, list[str]] = {}
    for item in subjects.items:
        groups.setdefault(item.kind, []).append(item.id)
    parts = [
        f"{kind.value} `{ids[0]}`" if len(ids) == 1 else f"{len(ids):,} {_PLURALS[kind]}"
        for kind, ids in groups.items()
    ]
    if not parts:
        return f"the whole {subjects.whole.value}" if subjects.whole is not None else "nothing"
    phrase = parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"
    if subjects.whole is not None and len(parts) == 1 and len(subjects.items) > 1:
        return f"the {subjects.whole.value}'s {phrase}"
    return phrase


def _question(call: CallRecord) -> str | None:
    template = QUESTIONS.get(call.stage) if call.completion else EMBEDDING_QUESTION
    if template is None:
        return None
    return template.format(about=subjects_phrase(call.subjects))


def _is_embedding(recording: Recording) -> bool:
    return recording.request.get("kind") == "embedding" or "input" in recording.request


def _answer(call: CallRecord, recording: Recording | None) -> tuple[Any, str | None]:
    """The response parsed from the JSON string a completion's recording
    stores. An embedding's response is its vectors, which are not an answer
    to show as fields."""
    if recording is None or _is_embedding(recording):
        return None, None
    response = recording.response
    if not isinstance(response, str):
        return response, None
    try:
        return json.loads(response), None
    except ValueError as error:
        return None, f"the stored response is not JSON: {error}"


def message_texts(request: dict[str, Any]) -> list[str]:
    """Each message of a recorded request as sent: a completion's `messages`,
    or an embedding's `input`."""
    if "messages" in request:
        return [
            m.get("content") if isinstance(m.get("content"), str) else json.dumps(m.get("content"))
            for m in request.get("messages") or []
        ]
    return [i if isinstance(i, str) else json.dumps(i) for i in request.get("input") or []]


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@lru_cache(maxsize=32)
def _recorded_digests(
    root: str, keys: tuple[str, ...], _stamp: int
) -> dict[str, tuple[str, ...] | None]:
    """Each recording's message digests, by key; None for a missing one.

    Kept between requests: comparing a step of 1,637 calls reads 1,637
    recordings, and the call screens of that step all ask the same question.
    `_stamp` is the store's modification time, so a recording written or
    deleted since is seen.
    """
    store = TranscriptStore(root)
    found: dict[str, tuple[str, ...] | None] = {}
    for key in keys:
        raw = store.read(key) if _SAFE_ID.match(key) else None
        found[key] = (
            None
            if raw is None
            else tuple(_digest(t) for t in message_texts(raw.get("request") or {}))
        )
    return found


def _message_sharing(
    store: TranscriptStore,
    call: CallRecord,
    calls: list[CallRecord],
    recording: Recording | None,
) -> list[MessageSharing]:
    """For each message of the call's request, whether every call under the
    same label in the run sent that exact message at that position."""
    if recording is None:
        return []
    same = [c for c in calls if c.stage == call.stage and c.completion == call.completion]
    keys = tuple(dict.fromkeys(c.key for c in same))
    try:
        stamp = store.root.stat().st_mtime_ns
    except OSError:
        stamp = 0
    digests = _recorded_digests(str(store.root), keys, stamp)
    present = [digests[c.key] for c in same if digests.get(c.key) is not None]
    sharing = []
    for index, text in enumerate(message_texts(recording.request)):
        mine = _digest(text)
        sharing.append(
            MessageSharing(
                index=index,
                calls=len(same),
                compared=len(present),
                same_in_every_call=None
                if len(present) <= 1
                else all(len(d) > index and d[index] == mine for d in present if d is not None),
            )
        )
    return sharing


class _SavedOutputs:
    """A run's saved step outputs as stored (plain JSON), read on demand, in
    the order the run's steps ran."""

    def __init__(self, directory: Path, order: list[str]) -> None:
        self.directory = directory
        self.order = order
        self._read: dict[str, dict[str, Any] | None] = {}

    def raw(self, step: str) -> dict[str, Any] | None:
        if step not in self._read:
            try:
                saved = read_stage_output_file(self.directory, step)
            except (ValueError, ValidationError):
                saved = None
            self._read[step] = saved.output if saved is not None else None
        return self._read[step]

    def before(self, step: str) -> list[str]:
        """The steps that ran before `step`, latest first. All of the run's
        steps for a step the order does not hold."""
        earlier = self.order[: self.order.index(step)] if step in self.order else self.order
        return list(reversed(earlier))

    def obligations(self) -> list[dict[str, Any]]:
        """The obligations as the latest step that saved a list of them holds them."""
        for step in reversed(self.order):
            found = (self.raw(step) or {}).get("obligations")
            if found:
                return list(found)
        return []

    def defect_sets(self) -> list[dict[str, Any]]:
        return list((self.raw("defect enumeration") or {}).get("defect_sets") or [])


def _found(
    kind: str, item_id: str, step: str, record: Any, positions: dict[str, int]
) -> SavedRecord:
    return SavedRecord(
        kind=kind, id=item_id, stage=step, position=positions.get(step), record=record
    )


def _find_saved(
    kind: SubjectKind, item_id: str, outputs: _SavedOutputs, earlier: list[str], positions: dict
) -> SavedRecord:
    """One subject, as the latest earlier step that saved it holds it."""

    def where(step: str) -> dict[str, Any] | None:
        return outputs.raw(step) if step in earlier else None

    if kind in (SubjectKind.OBLIGATION, SubjectKind.OPEN_QUESTION):
        field = "obligations" if kind is SubjectKind.OBLIGATION else "open_questions"
        for step in earlier:
            for item in (outputs.raw(step) or {}).get(field) or []:
                if item.get("id") == item_id:
                    return _found(kind.value, item_id, step, item, positions)
    elif kind is SubjectKind.CLAIM:
        step = "unit classification"
        for item in (where(step) or {}).get("claims") or []:
            if item.get("id") == item_id:
                return _found(kind.value, item_id, step, item, positions)
    elif kind is SubjectKind.DEFECT:
        step = "defect enumeration"
        for defect_set in (where(step) or {}).get("defect_sets") or []:
            for item in defect_set.get("defects") or []:
                if item.get("id") == item_id:
                    return _found(kind.value, item_id, step, item, positions)
    elif kind is SubjectKind.TEST:
        step = "test discovery"
        for item in (where(step) or {}).get("tests") or []:
            if item.get("test_id") == item_id:
                return _found(kind.value, item_id, step, item, positions)
    elif kind is SubjectKind.HUNK:
        step = "diff resolution"
        change = (where(step) or {}).get("change_set") or {}
        for changed in change.get("files") or []:
            for hunk in changed.get("hunks") or []:
                if f"{changed.get('path')}#{hunk.get('header')}" == item_id:
                    record = {k: v for k, v in changed.items() if k != "hunks"} | {"hunk": hunk}
                    return _found(kind.value, item_id, step, record, positions)
    return SavedRecord(kind=kind.value, id=item_id)


# The step whose saved output holds each whole input, and the part of it that is the input.
_WHOLE = {"mandate": ("input reading", None), "change": ("diff resolution", "change_set")}


def _fields(
    call: CallRecord, outputs: _SavedOutputs, step: str, positions: dict[str, int]
) -> list[SavedRecord]:
    """The items a call was asked about, each as the run saved it before the
    call's step ran; an obligation followed by the claims it cites."""
    subjects = call.subjects
    if subjects is None:
        return []
    earlier = outputs.before(step)
    records: list[SavedRecord] = []
    if subjects.whole is not None:
        name = subjects.whole.value
        source, part = _WHOLE.get(name, (None, None))
        saved = outputs.raw(source) if source in earlier else None
        record = saved.get(part) if saved is not None and part else saved
        records.append(
            SavedRecord(
                kind="whole",
                id=name,
                stage=source if record is not None else None,
                position=positions.get(source) if record is not None else None,
                record=record,
            )
        )
    asked = {item.id for item in subjects.items}
    for item in subjects.items:
        found = _find_saved(item.kind, item.id, outputs, earlier, positions)
        records.append(found)
        if item.kind is SubjectKind.OBLIGATION and isinstance(found.record, dict):
            for ref in found.record.get("claims") or []:
                cited = ref.get("id")
                if cited and cited not in asked:
                    claim = _find_saved(SubjectKind.CLAIM, cited, outputs, earlier, positions)
                    records.append(claim.model_copy(update={"cited_by": item.id}))
    return records


# Fields by which a saved record names the item it belongs to.
_OWNER_KEYS = ("obligation_id", "unit_id", "defect_id")


def _dicts(value: Any) -> Iterable[dict[str, Any]]:
    if isinstance(value, dict):
        yield value
        for item in value.values():
            yield from _dicts(item)
    elif isinstance(value, list):
        for item in value:
            yield from _dicts(item)


def _produced(
    call: CallRecord, answer: Any, step_output: dict[str, Any] | None, sole: bool
) -> list[str]:
    """The ids of what a call produced: the items its answer gives an `id`,
    and the records its step saved that belong to an item the call was asked
    about or that its answer names (the defects of the obligation a defect
    enumeration call was about; the claims built from the units a unit
    classification call decided). When the call is its step's only call,
    every item its step saved is its product, which holds even when the
    recording, and so the answer, is gone."""
    produced: list[str] = []

    def add(value: Any) -> None:
        if isinstance(value, str) and value and value not in produced:
            produced.append(value)

    if sole:
        for items in (step_output or {}).values():
            for item in items if isinstance(items, list) else []:
                if isinstance(item, dict):
                    add(item.get("id"))

    owners = {item.id for item in call.subjects.items} if call.subjects is not None else set()
    for found in _dicts(answer):
        add(found.get("id"))
        owners.update(v for k in _OWNER_KEYS if isinstance(v := found.get(k), str))
    for found in _dicts(step_output):
        if isinstance(found.get("id"), str) and any(found.get(k) in owners for k in _OWNER_KEYS):
            add(found["id"])
    return produced


def _used_by(
    call: CallRecord,
    produced: list[str],
    calls: list[CallRecord],
    views: list[StageView],
    order: list[str],
) -> list[UsedBy]:
    """The later steps that used what the call produced: those whose calls
    name it among their subjects, and those that read the call's step's output."""
    step = call.step or call.stage
    later = order[order.index(step) + 1 :] if step in order else []
    positions = {v.line.name: i + 1 for i, v in enumerate(views)}
    wanted = set(produced)
    entries: dict[str, UsedBy] = {}

    def entry(name: str) -> UsedBy:
        return entries.setdefault(name, UsedBy(stage=name, position=positions.get(name)))

    for other in calls:
        name = other.step or other.stage
        if name not in later or other.subjects is None:
            continue
        named = [item.id for item in other.subjects.items if item.id in wanted]
        if named:
            used = entry(name)
            used.calls.append(_link(other))
            used.named += [n for n in named if n not in used.named]
    for view in views:
        if view.line.name in later and step in view.line.reads:
            entry(view.line.name).reads_output = True
    return sorted(entries.values(), key=lambda u: later.index(u.stage))


def _followed_obligations(
    call: CallRecord, produced: list[str], outputs: _SavedOutputs
) -> list[str]:
    """The obligations a call bears on: those it was asked about or produced,
    the owners of the defects it was asked about or produced, and the
    obligations that cite the claims it produced."""
    obligations = outputs.obligations()
    known = {o.get("id") for o in obligations}
    owner = {
        d.get("id"): s.get("obligation_id")
        for s in outputs.defect_sets()
        for d in s.get("defects") or []
    }
    known.update(s.get("obligation_id") for s in outputs.defect_sets())
    citers: dict[str, list[str]] = {}
    for o in obligations:
        for ref in o.get("claims") or []:
            citers.setdefault(ref.get("id"), []).append(o.get("id"))
    asked = [item.id for item in call.subjects.items] if call.subjects is not None else []
    found: list[str] = []
    for item_id in [*asked, *produced]:
        for candidate in [item_id if item_id in known else None, owner.get(item_id)]:
            if candidate and candidate not in found:
                found.append(candidate)
    for item_id in produced:
        for candidate in citers.get(item_id, []):
            if candidate and candidate not in found:
                found.append(candidate)
    return found


# --- one obligation's chain (#461) -------------------------------------------

# The six steps of the Obligation screen, by number.
STEP_TITLES = {
    1: "Where it comes from in the task",
    2: "How it was stated as an obligation",
    3: "The ways it could be broken, and whether a test notices",
    4: "The rating",
    5: "Is the behaviour implemented",
    6: "What is still needed",
}

DECOMPOSE_NOTE = (
    "A decompose run ends once the obligations are stated and linked. It lists no ways "
    "the change could break them, rates nothing, reads no code and recommends no test; "
    "a check run does those."
)
NO_TEST_NOTE = (
    "No test is owed for this obligation, so no ways it could break are listed for tests "
    "to catch, it is not rated, and no test is recommended."
)

# The rule `defects/support.py::_class_for` applies, line by line, in the order
# it tests them. `test_the_rules_are_the_rule_support_derivation_applies` pins
# each line to that function.
SUPPORT_RULES: tuple[tuple[str, str], ...] = (
    ("every listed defect killed", "strongly_supported"),
    ("some killed, the rest not", "partially_supported"),
    ("none killed, and at least one unknown", "indeterminate"),
    ("none killed, and none unknown", "unsupported"),
)


def _stage_kind(stage: str) -> str | None:
    spec = STAGE_BY_NAME.get(stage)
    return spec.kind.value if spec is not None else None


def _naming(
    calls: list[CallRecord], stage: str, ids: Iterable[str], *, whole: bool = False
) -> list[CallRecord]:
    """The calls of step `stage` whose subjects name one of `ids`; with
    `whole`, also those asked about a whole input and no item in particular
    (one call about the whole mandate produces every claim)."""
    wanted = set(ids)
    found = []
    for call in calls:
        if (call.step or call.stage) != stage or call.subjects is None:
            continue
        named = {item.id for item in call.subjects.items}
        if wanted & named or (whole and not named and call.subjects.whole is not None):
            found.append(call)
    return found


def _held_back(output: BaseModel | None, obligation_id: str) -> str | None:
    for item in getattr(output, "held_back", None) or []:
        if isinstance(item, HeldBack) and item.obligation_id == obligation_id:
            return item.reason
    return None


def _derived_support(directory: Path) -> list[DerivedSupport]:
    saved = read_stage_output(directory, "support derivation")
    return list(getattr(saved, "support", None) or [])


def _all_obligations(directory: Path) -> tuple[list[Obligation], str | None]:
    """Every obligation the run holds, in its order, and where it was read
    from: the saved review, or else the latest step output listing them all.
    Open-question judgment lists only the obligations it derived, so it is not
    a source of the whole list."""
    review = read_review(directory)
    if review is not None and review.obligation_map:
        return list(review.obligation_map), REVIEW_FILE
    for stage in reversed(STAGES):
        if stage.name == "open-question judgment":
            continue
        saved = read_stage_output(directory, stage.name)
        found = [o for o in getattr(saved, "obligations", None) or [] if isinstance(o, Obligation)]
        if found:
            return found, stage.name
    return [], None


def _unanswered(trace: DefectTrace) -> list[UnjudgedPair]:
    """The defect's unjudged pairs the rating counts as unknown."""
    return [
        u
        for u in trace.unjudged
        if u.cause not in (UnjudgedCause.PREFILTERED, UnjudgedCause.DEFECT_ALREADY_COVERED)
    ]


def defect_state(trace: DefectTrace) -> DefectState:
    """What the run concluded about one defect, from its stored verdicts and
    unjudged pairs, in `defects/support.py`'s terms (`DefectState`)."""
    if any(v.kills for v in trace.verdicts):
        return DefectState.KILLED
    if any(a.outcome is MutationOutcomeKind.ALREADY_PRESENT for a in trace.attempts):
        return DefectState.IN_CODE
    return DefectState.UNKNOWN if _unanswered(trace) else DefectState.SURVIVED


def _conclusion(
    trace: DefectTrace, calls: list[CallRecord], positions: dict[str, int]
) -> DefectConclusion:
    """What the run concluded about one defect, from its stored verdicts."""
    kills = [v for v in trace.verdicts if v.kills]
    unanswered = _unanswered(trace)
    state = defect_state(trace)
    if kills:
        tier = max(v.tier for v in kills)
    else:
        tier = min((v.tier for v in trace.verdicts), default=None)
    by_stage = []
    for stage in ("execution tier", "defect-to-test pair mapping", "test recommendation"):
        found = _naming(calls, stage, [trace.defect.id])
        if found:
            by_stage.append(
                ChainCalls(
                    stage=stage, position=positions.get(stage), calls=[_link(c) for c in found]
                )
            )
    return DefectConclusion(
        defect_id=trace.defect.id,
        state=state,
        tier=tier_name(tier),
        caught_by=list(dict.fromkeys(v.test_id for v in kills)),
        edit_run=any(a.outcome in SETTLING_KINDS for a in trace.attempts),
        read=any(v.tier == EvidenceTier.STATIC for v in trace.verdicts),
        unanswered=len(unanswered),
        calls=by_stage,
    )


def _rules(support: DerivedSupport | None) -> list[RatingRule]:
    """The rating rule, with the line `support` was derived by marked. No line
    is marked for a class the counts do not decide (no defect listed, or none
    plausible)."""
    counted = support is not None and support.enumerated > 0
    return [
        RatingRule(
            when=when,
            gives=gives,
            applies=counted and support is not None and support.evidence_class == gives,
        )
        for when, gives in SUPPORT_RULES
    ]


def _open_questions(directory: Path) -> list[OpenQuestion]:
    review = read_review(directory)
    if review is not None:
        return list(review.open_questions)
    saved = read_stage_output(directory, "open-question judgment")
    return list(getattr(saved, "open_questions", None) or [])


def _questions_about(
    directory: Path, obligation: Obligation | None, claims: list[Claim]
) -> list[OpenQuestion]:
    """The run's open questions whose task text overlaps text this obligation
    rests on: a claim it cites, or a source span of its own."""
    spans = [(c.span.start, c.span.end) for c in claims]
    if obligation is not None:
        spans += [(s.start, s.end) for s in obligation.source_spans]
    return [
        q
        for q in _open_questions(directory)
        if any(s.start < end and start < s.end for s in q.source_spans for start, end in spans)
    ]


def _find_obligation(directory: Path, obligation_id: str) -> tuple[Obligation | None, str | None]:
    review = read_review(directory)
    if review is not None:
        for obligation in review.obligation_map:
            if obligation.id == obligation_id:
                return obligation, REVIEW_FILE
    for stage in reversed(STAGES):
        saved = read_stage_output(directory, stage.name)
        for obligation in getattr(saved, "obligations", None) or []:
            if isinstance(obligation, Obligation) and obligation.id == obligation_id:
                return obligation, stage.name
    return None, None


__all__ = [
    "CallDetail",
    "CallLink",
    "CallRecord",
    "ChainCalls",
    "ChainState",
    "ChainStep",
    "DefectConclusion",
    "DefectState",
    "GivenInput",
    "MessageSharing",
    "ObligationLine",
    "ObligationList",
    "ObligationView",
    "PriorRating",
    "Rating",
    "RatingRule",
    "RecommendationStep",
    "Recording",
    "ReusedItem",
    "RunError",
    "RunFormatError",
    "RunList",
    "RunListEntry",
    "RunNotFound",
    "RunParts",
    "RunProgress",
    "RunSummary",
    "RunView",
    "Runs",
    "SavedRecord",
    "SharedClaim",
    "StageCalls",
    "StageDetail",
    "StageFigures",
    "StageLine",
    "StageView",
    "StepInProgress",
    "UnreadableRun",
    "UsedBy",
    "calls_about",
    "defect_state",
    "message_texts",
    "obligation_trace",
    "process_alive",
    "read_calls",
    "read_defect_sets",
    "read_review",
    "read_run",
    "read_stage_output",
    "read_stage_output_file",
    "read_stages",
    "render_footer",
    "run_status",
    "subjects_phrase",
    "tier_name",
]
