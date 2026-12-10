"""The one read layer over run records (#456).

`acceptance.run_record` writes `.acceptance/runs/<run id>/` as a run goes. This
module is the only code that reads those directories back, and the only code
outside `llm.py` that looks a recording up by its key. Every surface goes
through it: the `acceptance runs` and `acceptance run` commands, the viewer's
HTTP API, and the later MCP server. Anything one of them shows is reachable from
the CLI, and each command's `--json` is one of the models below, dumped.

`Runs` answers six questions, each with a typed model:

- `list` — the runs, newest first, filterable by command, outcome and task.
  Reads each run's `run.json` and nothing else, so it stays cheap over a long
  history; the figures it shows are the totals a run wrote there when it ended.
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

import json
import os
import re
import socket
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from acceptance.call_subjects import CallSubjects, SubjectKind, calls_about_obligation
from acceptance.coverage.classify import ImplementationCoverage
from acceptance.llm import DEFAULT_TRANSCRIPT_ROOT, SERVED_FROM_PROVIDER, TranscriptStore
from acceptance.mutation.agent import AGENT_STAGE
from acceptance.mutation.descriptor import STAGE as DESCRIPTOR_STAGE
from acceptance.review_state import Claim, ClaimSet, DefectSet, Obligation, Review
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
from acceptance.stage_outputs import (
    OUTPUT_MODELS,
    CoverageOutput,
    DefectEnumerationOutput,
    DefectTrace,
    ExecutionTierOutput,
    HeldBack,
    ObligationTrace,
    RecommendationOutput,
    StageOutputFile,
    VerdictOutput,
)
from acceptance.stages import (
    OUTPUTS_DIRECTORY,
    PURPOSES,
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


class UnreadableRun(BaseModel):
    run_id: str
    reason: str


class RunList(BaseModel):
    runs: list[RunListEntry] = Field(default_factory=list)
    # Directories under the runs root with no readable `run.json`.
    unreadable: list[UnreadableRun] = Field(default_factory=list)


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


class CallDetail(BaseModel):
    """`acceptance run <id> --call <key>`: the call, joined to its recording.

    A run can issue one request twice; `occurrences` lists every position in
    `calls.jsonl` the key holds, and `call` is the first.
    """

    run_id: str
    call: CallRecord
    occurrences: list[int] = Field(default_factory=list)
    recording_path: str
    # True when the recording has been deleted since the run: the call is
    # still returned, with the usage `calls.jsonl` holds for it.
    recording_missing: bool
    recording: Recording | None = None


class Rating(BaseModel):
    """An obligation's evidence rating, with the denominator it rests on."""

    evidence_class: str | None = None
    enumerated_defects: int = 0
    covered_defects: int = 0
    achieved_evidence_tier: str | None = None


class StageCalls(BaseModel):
    stage: str
    calls: list[CallRecord] = Field(default_factory=list)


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


# ---------------------------------------------------------------------------
# The read layer.
# ---------------------------------------------------------------------------

_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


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
) -> bool:
    if command is not None and record.command != command:
        return False
    if outcome is not None and outcome not in {
        status or record.status,
        _result(record, status),
        str((record.outcome or {}).get("verdict")),
    }:
        return False
    return not (
        task is not None and task != record.task_digest and task not in (record.task_path or "")
    )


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
        or its result as listed. `task` matches the task file's digest, or any
        part of its path.
        """
        listing = RunList()
        if not self.root.is_dir():
            return listing
        for child in sorted(self.root.iterdir()):
            if not child.is_dir():
                continue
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
            if not _matches(record, command, outcome, task, status):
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

    def call(self, run_id: str, key: str) -> CallDetail:
        directory, record = self._open(run_id)
        matching = [c for c in self._calls(directory) if c.key == key]
        if not matching:
            raise RunNotFound(f"run {run_id} made no call with recording key {key}")
        store = self._store(record)
        path = store.path_for(key)
        raw = store.read(key) if _SAFE_ID.match(key) else None
        return CallDetail(
            run_id=run_id,
            call=matching[0],
            occurrences=[c.index for c in matching],
            recording_path=str(path),
            recording_missing=raw is None,
            recording=_recording(raw) if raw is not None else None,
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
                achieved_evidence_tier=_value(obligation.achieved_evidence_tier),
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
        return ObligationView(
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
    "CallRecord",
    "GivenInput",
    "ObligationView",
    "Rating",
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
    "StageCalls",
    "StageDetail",
    "StageFigures",
    "StageLine",
    "StageView",
    "StepInProgress",
    "UnreadableRun",
    "calls_about",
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
]
