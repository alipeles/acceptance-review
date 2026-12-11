"""Run directories for the viewer's screens (#457, #458).

The committed fixtures under `tests/fixtures/run-records/runs/` hold a
completed check and an older-layout failed run with calls but no
`stages.jsonl`. The mockups also ask for a completed check at real scale, a
completed decompose, a failed run that stopped inside a step, and a fully
replayed run with a bounded positive verdict. These are written here:

- `run.json` through `RunRecord` itself, with `totals` summed from the calls
  below by `usage.summarize`, the function the run's own writer uses;
- each line of `stages.jsonl` through `StageLine`, the read layer's model of
  one, with the step's kind and nouns taken from `stages.STAGES`;
- `calls.jsonl` with the fields `ModelClient` observes for each call.

So they are run records the read layer accepts, not hand-shaped JSON, and
their figures agree with each other the way a real run's do.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from acceptance.coverage.classify import CoverageStatus, ImplementationCoverage
from acceptance.coverage.prompt import DiffRef
from acceptance.defects.pair_mapping import PairMappingResult
from acceptance.defects.support import DerivedSupport
from acceptance.evidence.discovery import DiscoveredTest, DiscoveryReason
from acceptance.evidence_tier import EvidenceTier
from acceptance.execution.outcome import TestOutcomeKind
from acceptance.llm import SERVED_FROM_PROVIDER, SERVED_FROM_RECORDING
from acceptance.mutation.attempt import MutationAttempt, MutationOutcomeKind
from acceptance.mutation.baseline import SetAsideTest
from acceptance.requirement.declaration import declaration_absent_finding
from acceptance.requirement.ledger import MergeDecision
from acceptance.requirement.task_file import parse_task_file
from acceptance.review_state import (
    Claim,
    ClaimSet,
    Defect,
    DefectSet,
    DefectType,
    MandateUnit,
    Obligation,
    ObligationChange,
    ObligationType,
    OpenQuestion,
    PairJudge,
    PairVerdict,
    Reference,
    RequiredEvidence,
    Review,
    ReviewDelta,
    TestRecommendation,
    TextSpan,
    UnitDecision,
    UnjudgedCause,
    UnjudgedPair,
    UnobtainedRecommendation,
)
from acceptance.run_record import RunError, RunRecord
from acceptance.runs import StageLine
from acceptance.stage_outputs import (
    OUTPUT_MODELS,
    DefectEnumerationOutput,
    HeldBack,
    InputReadingOutput,
    LinkingOutput,
    PriorRunLookupOutput,
    ResultStorageOutput,
    StageOutputFile,
    SynthesisOutput,
    VerdictOutput,
)
from acceptance.stages import STAGE_BY_NAME, output_file, stage_for_call
from acceptance.usage import summarize
from acceptance.verdict import derive_verdict

FIXTURE_RUNS = Path(__file__).resolve().parent / "fixtures" / "run-records" / "runs"

_CONFIG = {"mode": "record", "model": "anthropic/claude-sonnet-5-5"}
_SONNET = "anthropic/claude-sonnet-5-5"
_EMBEDDING = "voyage/voyage-3.5-lite"
_JEV = "jev/jev-1"


@dataclass
class Calls:
    """`n` calls under one label, with their figures summed over all `n`."""

    n: int
    live: bool
    label: str | None = None
    model: str = _SONNET
    provider: str = "anthropic"
    prompt: int = 0
    completion: int = 0
    cost: float = 0.0
    # Provider time this run (live calls) and what they took when recorded.
    seconds: float = 0.0
    recorded: float | None = None
    embedding: bool = False
    # What call `i` was asked about (`CallSubjects`, dumped); None for no subjects.
    about: Callable[[int], dict[str, Any]] | None = None
    # How many live calls were in flight at once. Live calls get start and end
    # times from it, laid out in waves from the step's start.
    parallel: int = 1


@dataclass
class Step:
    name: str
    start: float
    end: float
    given: int | None = None
    produced: int | None = None
    calls: list[Calls] = field(default_factory=list)
    skipped: str | None = None
    status: str = "completed"
    # What the step handed over, written to `outputs/<step>.json`.
    output: BaseModel | None = None


def _split(total: float, n: int, index: int) -> float | int:
    if isinstance(total, int):
        share, rest = divmod(total, n)
        return share + (rest if index == 0 else 0)
    return total / n


def _call_lines(step: Step, started: datetime | None = None) -> list[dict[str, Any]]:
    lines = []
    for group in step.calls:
        label = group.label or STAGE_BY_NAME[step.name].calls[0]
        recorded = group.recorded if group.recorded is not None else group.seconds
        each = group.seconds / group.n
        for i in range(group.n):
            usage: dict[str, Any] = {"cost_usd": _split(group.cost, group.n, i)}
            if group.prompt:
                usage["prompt_tokens"] = _split(group.prompt, group.n, i)
            if not group.embedding:
                usage["completion_tokens"] = _split(group.completion, group.n, i)
            line: dict[str, Any] = {
                "key": hashlib.sha256(f"{step.name}|{label}|{i}".encode()).hexdigest(),
                "stage": label,
                "served_from": SERVED_FROM_PROVIDER if group.live else SERVED_FROM_RECORDING,
                "model": group.model,
                "provider": group.provider,
                "seconds": _split(group.seconds, group.n, i) if group.live else None,
                "recorded_seconds": _split(recorded, group.n, i),
                "usage": usage,
            }
            if not group.embedding:
                line["controls"] = {"temperature": 0.0}
            if group.live and started is not None:
                begin = started + timedelta(seconds=step.start + (i // group.parallel) * each)
                line["started_at"] = begin.isoformat()
                line["ended_at"] = (begin + timedelta(seconds=each)).isoformat()
            if group.about is not None:
                line["subjects"] = group.about(i)
            lines.append(line)
    return lines


def _stage_line(
    step: Step,
    started: datetime,
    calls: list[dict[str, Any]],
    with_output: list[str] | None = None,
) -> StageLine:
    """`with_output` names the earlier steps that saved an output, for `reads`."""
    spec = STAGE_BY_NAME[step.name]
    live = [c["seconds"] for c in calls if c["seconds"] is not None]
    recorded = [c["recorded_seconds"] for c in calls if c["recorded_seconds"] is not None]

    def counted(count: int | None, noun: str | None) -> dict[str, Any] | None:
        return None if count is None or noun is None else {"count": count, "noun": noun}

    return StageLine.model_validate(
        {
            "name": step.name,
            "kind": spec.kind.value,
            "status": step.status,
            "started_at": (started + timedelta(seconds=step.start)).isoformat(),
            "ended_at": (started + timedelta(seconds=step.end)).isoformat(),
            "seconds": step.end - step.start,
            "calls": len(calls),
            "call_seconds": sum(live) if live else None,
            "recorded_call_seconds": sum(recorded) if recorded else None,
            "given": counted(step.given, spec.given),
            "produced": counted(step.produced, spec.produces),
            "skipped_because": step.skipped,
            "output": output_file(step.name) if step.output is not None else None,
            "reads": [r for r in spec.reads if r in (with_output or [])],
        }
    )


@dataclass
class ScreenRun:
    record: RunRecord
    steps: list[Step]
    # The verdict's reason, saved as the verdict step's output when given.
    rationale: str | None = None


def _write(root: Path, run: ScreenRun) -> None:
    record = run.record
    directory = root / record.run_id
    directory.mkdir(parents=True)
    started = datetime.fromisoformat(record.started_at)
    calls: list[dict[str, Any]] = []
    lines: list[str] = []
    with_output: list[str] = []
    for step in run.steps:
        step_calls = _call_lines(step, started)
        calls += step_calls
        lines.append(_stage_line(step, started, step_calls, with_output).model_dump_json())
        if step.output is not None:
            _write_output(directory, step.name, step.output)
            with_output.append(step.name)
    record = record.model_copy(update={"totals": summarize(calls).totals()})
    (directory / "run.json").write_text(record.model_dump_json(indent=2) + "\n")
    (directory / "calls.jsonl").write_text("".join(json.dumps(c) + "\n" for c in calls))
    (directory / "stages.jsonl").write_text("".join(line + "\n" for line in lines))
    if run.rationale is not None:
        _write_verdict(directory, record.outcome["verdict"], run.rationale)


def _write_output(directory: Path, name: str, model: BaseModel) -> None:
    """A step's output in its envelope, checked to parse back into its model."""
    saved = StageOutputFile(stage=name, output=model.model_dump(mode="json"))
    if name in OUTPUT_MODELS:
        saved.parsed()
    path = directory / output_file(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(saved.model_dump_json() + "\n")


def _write_verdict(directory: Path, verdict: str, rationale: str) -> None:
    """The verdict step's output, from the committed check's, with this verdict."""
    source = FIXTURE_RUNS / "20261209-fixture-check" / output_file("verdict")
    saved = json.loads(source.read_text())
    saved["output"]["completion"].update(verdict=verdict, rationale=rationale)
    StageOutputFile.model_validate(saved).parsed()  # still a valid verdict output
    path = directory / output_file("verdict")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(saved) + "\n")


# --- step outputs for the Stage screen (#459) ----------------------------------

# The mockup's obligations owed a test, and the one held back from enumeration.
_SCALE_OBLIGATIONS = (
    "usage-table-covers-every-measurement-call",
    "instability-measurement-prints-usage-table",
    "live-and-replayed-calls-reported-separately",
    "table-printed-after-measurement-finishes",
    "anthropic-credits-reported-separately",
    "usage-table-same-format-as-check",
    "provider-routing-by-recorded-provider",
    "no-usage-in-review-state",
)
_SCALE_HELD_BACK = "no-change-to-check-or-decompose-output"
_FIRST_DEFECTS = (
    "The table is built from the last repeat only, so calls made by earlier repeats are missing.",
    "Replayed calls are dropped before the table is built.",
    "The table counts embedding calls under the wrong stage.",
    "The table is printed before the last repeat's calls are recorded.",
    "Calls to a provider other than Anthropic are left out of the table.",
    "A call that failed once and was retried is counted twice.",
)
_DEFECT_TYPES = (
    DefectType.SCOPE_TOO_NARROW,
    DefectType.MISSING_CASE,
    DefectType.NOT_WIRED,
    DefectType.CONDITION_INVERTED,
    DefectType.QUALIFIER_IGNORED,
)
_SCALE_TESTS = tuple(f"tests/test_usage.py::test_case_{n:03d}" for n in range(137))


def _scale_defects() -> list[DefectSet]:
    sets = []
    for k, obligation in enumerate(_SCALE_OBLIGATIONS):
        texts = (
            _FIRST_DEFECTS
            if k == 0
            else tuple(
                f"The behaviour {obligation} names is wrong in case {j + 1}." for j in range(5)
            )
        )
        sets.append(
            DefectSet(
                obligation_id=obligation,
                defects=[
                    Defect(
                        id=f"{obligation}/d{j + 1}",
                        obligation_id=obligation,
                        type=_DEFECT_TYPES[j % len(_DEFECT_TYPES)],
                        description=text,
                    )
                    for j, text in enumerate(texts)
                ],
            )
        )
    return sets


def _scale_enumeration() -> DefectEnumerationOutput:
    return DefectEnumerationOutput(
        defect_sets=_scale_defects(),
        held_back=[HeldBack(obligation_id=_SCALE_HELD_BACK, reason="requires no test evidence")],
    )


def _scale_defect_ids() -> list[str]:
    return [d.id for s in _scale_defects() for d in s.defects]


def _scale_pairs() -> PairMappingResult:
    """35 verdicts: every obligation's last defect survives, the rest are killed;
    and the remaining defects' pairs left unjudged, as the prefilter left them."""
    ids = _scale_defect_ids()
    verdicts = []
    for n, defect_id in enumerate(ids[:35]):
        last = defect_id.endswith(("/d5", "/d6"))
        verdicts.append(
            PairVerdict(
                defect_id=defect_id,
                test_id=_SCALE_TESTS[n],
                kills=not last,
                reason="" if not last else "the test never builds a table from a replayed call",
                judged_by=PairJudge.MODEL if n % 3 else PairJudge.JEV,
            )
        )
    unjudged = [
        UnjudgedPair(
            defect_id=defect_id,
            test_id=_SCALE_TESTS[40 + n],
            cause=UnjudgedCause.PREFILTERED,
            reason="no path from the test to the defect's region",
        )
        for n, defect_id in enumerate(ids[35:])
    ]
    return PairMappingResult(verdicts=verdicts, unjudged=unjudged)


def _about_obligation(i: int) -> dict[str, Any]:
    return {"whole": None, "items": [{"kind": "obligation", "id": _SCALE_OBLIGATIONS[i % 8]}]}


def _about_pair(i: int) -> dict[str, Any]:
    ids = _scale_defect_ids()
    return {
        "whole": None,
        "items": [
            {"kind": "defect", "id": ids[i % len(ids)]},
            {"kind": "test", "id": _SCALE_TESTS[i % len(_SCALE_TESTS)]},
        ],
    }


def _check_at_scale() -> ScreenRun:
    """A completed `check` at the scale the mockup draws: 7m 38s, 1,727 calls."""
    return ScreenRun(
        record=RunRecord(
            run_id="a41c09e77d2b5f10",
            command="check",
            task_path="current-task.md",
            base="9527671aa1",
            head="48220c4bb2",
            mode="record",
            run_config=_CONFIG,
            started_at="2026-12-09T14:02:11+00:00",
            ended_at="2026-12-09T14:09:49+00:00",
            continues="27526bbc2830607e",
            status="completed",
            outcome={"verdict": "incomplete"},
        ),
        rationale="4 obligation(s) with non-discriminating test evidence "
        "(equal-payments, one-per-month, final-payment-adjusts, rate-is-annual).",
        steps=[
            Step("input reading", 0.0, 0.05, produced=2),
            Step("diff resolution", 0.05, 0.45, produced=6),
            Step(
                "prior run lookup",
                0.45,
                0.47,
                produced=1,
                output=PriorRunLookupOutput(continued_run_id="27526bbc2830607e"),
            ),
            Step("task file parsing", 0.47, 0.52, produced=21),
            Step(
                "unit classification",
                0.52,
                0.6,
                given=21,
                produced=18,
                calls=[Calls(1, False, prompt=2305, completion=1045, cost=0.0151, recorded=12.4)],
            ),
            Step(
                "synthesis",
                0.6,
                0.68,
                given=18,
                produced=9,
                calls=[Calls(1, False, prompt=3717, completion=3430, cost=0.043, recorded=25.2)],
            ),
            Step(
                "obligation linking",
                0.68,
                0.75,
                given=9,
                produced=9,
                calls=[
                    Calls(
                        1,
                        False,
                        model=_EMBEDDING,
                        provider="voyage",
                        prompt=822,
                        recorded=9.2,
                        embedding=True,
                    )
                ],
            ),
            Step(
                "open-question judgment",
                0.75,
                0.76,
                given=0,
                produced=0,
                skipped="no open questions were raised",
            ),
            Step(
                "defect enumeration",
                0.76,
                61.7,
                given=9,
                produced=41,
                calls=[
                    Calls(
                        8,
                        True,
                        prompt=64159,
                        completion=14446,
                        cost=0.285,
                        seconds=218.0,
                        about=_about_obligation,
                        parallel=8,
                    )
                ],
                output=_scale_enumeration(),
            ),
            Step("test discovery", 61.7, 62.5, given=6, produced=137),
            Step(
                "execution tier",
                62.5,
                233.0,
                given=41,
                produced=38,
                calls=[
                    Calls(41, True, prompt=195255, completion=23134, cost=0.5687, seconds=257.0)
                ],
            ),
            Step(
                "defect-to-test pair mapping",
                233.0,
                400.0,
                given=41,
                produced=35,
                calls=[
                    Calls(
                        1637,
                        True,
                        label="defect-to-test pair judgement (Jev)",
                        model=_JEV,
                        provider="jev",
                        prompt=6827104,
                        completion=32740,
                        cost=0.2867,
                        seconds=530.0,
                        about=_about_pair,
                        parallel=4,
                    ),
                    Calls(
                        35,
                        True,
                        prompt=216621,
                        completion=10885,
                        cost=0.4499,
                        seconds=159.0,
                        about=_about_pair,
                        parallel=8,
                    ),
                ],
                output=_scale_pairs(),
            ),
            Step("support derivation", 400.0, 400.3, given=9, produced=9),
            Step("test evidence extraction", 400.3, 400.9, given=137, produced=31),
            Step(
                "coverage classification",
                400.9,
                411.6,
                given=9,
                produced=9,
                calls=[Calls(1, True, prompt=20781, completion=1560, cost=0.0676, seconds=10.7)],
            ),
            Step(
                "unrequested-change detection",
                411.6,
                422.0,
                given=9,
                produced=0,
                calls=[Calls(1, True, prompt=19679, completion=1338, cost=0.0626, seconds=10.4)],
            ),
            Step(
                "disposition judgment",
                422.0,
                422.01,
                given=0,
                produced=0,
                skipped="no unrequested changes to judge",
            ),
            Step(
                "test recommendation",
                422.01,
                455.81,
                given=9,
                produced=4,
                calls=[Calls(1, True, prompt=18888, completion=3657, cost=0.0833, seconds=33.8)],
            ),
            Step(
                "declaration comparison",
                455.81,
                455.82,
                given=9,
                produced=0,
                skipped="no builder declaration was supplied",
            ),
            Step("verdict", 455.82, 455.9, given=1, produced=1),
            Step("result storage", 455.9, 456.5, produced=1),
        ],
    )


def _decompose() -> ScreenRun:
    return ScreenRun(
        record=RunRecord(
            run_id="71b7cce4f5e19e64",
            command="decompose",
            task_path="current-task.md",
            mode="record",
            run_config=_CONFIG,
            started_at="2026-12-09T11:48:00+00:00",
            ended_at="2026-12-09T11:48:34.600000+00:00",
            status="completed",
            outcome={"obligation_count": 18},
        ),
        steps=[
            Step("input reading", 0.0, 0.02, produced=1),
            Step(
                "prior run lookup",
                0.02,
                0.03,
                produced=0,
                skipped="no continued run was named",
            ),
            Step("task file parsing", 0.03, 0.08, produced=21),
            Step(
                "unit classification",
                0.08,
                0.15,
                given=21,
                produced=18,
                calls=[Calls(1, False, prompt=2305, completion=1045, cost=0.0151, recorded=12.4)],
            ),
            Step(
                "synthesis",
                0.15,
                25.4,
                given=18,
                produced=18,
                calls=[Calls(1, True, prompt=3717, completion=3430, cost=0.043, seconds=25.2)],
            ),
            Step(
                "obligation linking",
                25.4,
                34.4,
                given=18,
                produced=18,
                calls=[
                    Calls(
                        1,
                        True,
                        model=_EMBEDDING,
                        provider="voyage",
                        prompt=822,
                        seconds=9.0,
                        embedding=True,
                    )
                ],
            ),
            Step("result storage", 34.4, 34.5, produced=1),
        ],
    )


def _failed() -> ScreenRun:
    return ScreenRun(
        record=RunRecord(
            run_id="0d5e81c3a7f92b46",
            command="check",
            task_path="current-task.md",
            base="feb089a111",
            head="6e234f8222",
            mode="record",
            run_config=_CONFIG,
            started_at="2026-12-08T17:30:00+00:00",
            ended_at="2026-12-08T17:31:03+00:00",
            status="failed",
            error=RunError(type="LLMError", message="rate limit", stage="defect enumeration"),
        ),
        steps=[
            Step("input reading", 0.0, 0.02, produced=2),
            Step("diff resolution", 0.02, 0.4, produced=3),
            Step(
                "prior run lookup",
                0.4,
                0.41,
                produced=0,
                skipped="no prior review and no continued run were found",
            ),
            Step("task file parsing", 0.41, 0.45, produced=9),
            Step(
                "unit classification",
                0.45,
                0.5,
                given=9,
                produced=9,
                calls=[Calls(1, False, prompt=1200, completion=600, cost=0.0121, recorded=10.1)],
            ),
            Step(
                "synthesis",
                0.5,
                0.55,
                given=9,
                produced=9,
                calls=[Calls(1, False, prompt=1800, completion=900, cost=0.0145, recorded=18.3)],
            ),
            Step(
                "obligation linking",
                0.55,
                0.62,
                given=9,
                produced=9,
                calls=[
                    Calls(
                        1,
                        False,
                        model=_EMBEDDING,
                        provider="voyage",
                        prompt=500,
                        recorded=4.0,
                        embedding=True,
                    ),
                    Calls(2, False, prompt=900, completion=80, cost=0.0032, recorded=6.4),
                ],
            ),
            Step(
                "open-question judgment",
                0.62,
                0.63,
                given=0,
                produced=0,
                skipped="no open questions were raised",
            ),
            Step(
                "defect enumeration",
                0.63,
                63.0,
                given=9,
                status="failed",
                calls=[Calls(12, True, prompt=48000, completion=9800, cost=0.0912, seconds=140.0)],
            ),
        ],
    )


def _replayed() -> ScreenRun:
    def replayed(n: int, cost: float, recorded: float) -> list[Calls]:
        return [Calls(n, False, prompt=1500 * n, completion=300 * n, cost=cost, recorded=recorded)]

    return ScreenRun(
        record=RunRecord(
            run_id="6e234f89dd0be6a8",
            command="check",
            task_path="current-task.md",
            base="feb089a111",
            head="6e234f8222",
            mode="replay",
            run_config=_CONFIG,
            started_at="2026-12-08T16:12:00+00:00",
            ended_at="2026-12-08T16:12:02.100000+00:00",
            status="completed",
            outcome={"verdict": "no_material_gaps"},
        ),
        rationale="Every obligation is addressed and its tests would catch each enumerated defect.",
        steps=[
            Step("input reading", 0.0, 0.01, produced=1),
            Step("diff resolution", 0.01, 0.09, produced=3),
            Step("prior run lookup", 0.09, 0.1, produced=1),
            Step("task file parsing", 0.1, 0.11, produced=9),
            Step(
                "unit classification",
                0.11,
                0.13,
                given=9,
                produced=9,
                calls=replayed(1, 0.0149, 11.8),
            ),
            Step("synthesis", 0.13, 0.15, given=9, produced=6, calls=replayed(1, 0.042, 24.0)),
            Step(
                "obligation linking",
                0.15,
                0.17,
                given=6,
                produced=6,
                calls=replayed(2, 0.0021, 8.0),
            ),
            Step(
                "open-question judgment",
                0.17,
                0.18,
                given=0,
                produced=0,
                skipped="no open questions were raised",
            ),
            Step(
                "defect enumeration",
                0.18,
                0.26,
                given=6,
                produced=22,
                calls=replayed(8, 0.165, 190.0),
            ),
            Step("test discovery", 0.26, 0.3, given=3, produced=12),
            Step("execution tier", 0.3, 1.8, given=22, produced=20, calls=replayed(10, 0.04, 60.0)),
            Step(
                "defect-to-test pair mapping",
                1.8,
                1.95,
                given=22,
                produced=22,
                calls=replayed(41, 0.0778, 80.0),
            ),
            Step("support derivation", 1.95, 1.96, given=6, produced=6),
            Step("test evidence extraction", 1.96, 1.98, given=12, produced=12),
            Step(
                "coverage classification",
                1.98,
                2.0,
                given=6,
                produced=6,
                calls=replayed(1, 0.015, 9.6),
            ),
            Step(
                "unrequested-change detection",
                2.0,
                2.02,
                given=6,
                produced=0,
                calls=replayed(1, 0.014, 8.9),
            ),
            Step(
                "disposition judgment",
                2.02,
                2.03,
                given=0,
                produced=0,
                skipped="no unrequested changes to judge",
            ),
            Step(
                "test recommendation",
                2.03,
                2.06,
                given=6,
                produced=0,
                calls=replayed(1, 0.021, 14.2),
            ),
            Step(
                "declaration comparison",
                2.06,
                2.07,
                given=6,
                produced=0,
                skipped="no builder declaration was supplied",
            ),
            Step("verdict", 2.07, 2.08, given=0, produced=1),
            Step("result storage", 2.08, 2.09, produced=1),
        ],
    )


def screen_runs() -> list[ScreenRun]:
    return [_check_at_scale(), _decompose(), _failed(), _replayed()]


def screen_states() -> list[RunRecord]:
    return [run.record for run in screen_runs()]


def write_screen_states(root: Path, *, with_fixtures: bool = True) -> Path:
    """Every state the viewer's screens draw, under `root`. Returns `root`."""
    root.mkdir(parents=True, exist_ok=True)
    for run in screen_runs():
        _write(root, run)
    if with_fixtures:
        for child in FIXTURE_RUNS.iterdir():
            shutil.copytree(child, root / child.name)
    return root


# --- runs only the Stage screen's tests use (#459) -----------------------------

MANDATE_466 = Path(__file__).resolve().parents[1] / "dogfood-logs" / "466-decompose-run1"

# The 13 units of #466's mandate, as the owner's decompose run split them, with
# a decision and a reason written for this fixture. One unit is `unsure` and
# one undecided here, where the real run decided all 13, so both of those
# groups are drawn.
_UNITS_466 = (
    ("Child of #435 (decomposition redesign).", "background", "Says where the issue sits."),
    (
        (
            "Follows #449 (switch the pipeline over\nto synthesized obligations), which moved every "
            "caller onto synthesis and left\nthe old per-requirement code in place but uncalled."
        ),
        "background",
        "Describes how the code stands today.",
    ),
    (
        (
            "The owner split #449 in two\non 2026-11-03: #449 switches callers over, and this issue "
            "deletes what is left."
        ),
        "background",
        "History of how the work was split.",
    ),
    (
        (
            "Design doc `docs/decomposition-redesign.md` §5 step 3 and §6;\n"
            "`docs/DR-437-obligation-types.md` (four obligation types replace ten);\n"
            "`docs/DR-449-uncited-claims.md` (how claims that no obligation cites affect the\nverdict)."
        ),
        "background",
        "Reference documents for the reader.",
    ),
    (
        (
            "Remove the per-requirement derivation: `requirement/obligations.py::decompose`,\n"
            "the summary pass, and the requirement registry's role in decomposition."
        ),
        "feeds",
        "An instruction to remove code.",
    ),
    (
        "Remove\nthe `--continue` carry of obligations per requirement.",
        "feeds",
        "An instruction to remove the carry.",
    ),
    (
        "#443 rebuilds carry over\nclaims, and until it lands `--continue` carries nothing.",
        "unsure",
        "Partly about another issue, partly the interim behaviour this one must leave.",
    ),
    (
        (
            "Remove the ten old\nvalues from `ObligationType`, and every branch that reads them, "
            "including the\nper-type failure modes in `defects/taxonomy.py`."
        ),
        "feeds",
        "An instruction to remove the old types.",
    ),
    (
        (
            'Edit spec §7.3 (requirement interpretation) so its "as built" paragraph\ndescribes '
            "synthesis, and its type list is DR-437's four types with a pointer\nto DR-437."
        ),
        "feeds",
        "An instruction to edit the spec.",
    ),
    (
        (
            "- No code path produces obligations directly from requirements or lines; the\n"
            "  per-requirement functions and their tests are gone, not merely uncalled."
        ),
        "feeds",
        "An acceptance criterion.",
    ),
    (
        "`ObligationType` holds exactly the four types of DR-437.",
        "feeds",
        "An acceptance criterion.",
    ),
    (
        (
            "- `--continue` no longer carries obligations per requirement, and its help text\n"
            "  says what it carries until #443 lands."
        ),
        "feeds",
        "",
    ),
    (
        (
            '- Spec §7.3\'s "as built" paragraph describes synthesis, not per-requirement\n'
            "  derivation, and lists the four types."
        ),
        "feeds",
        "An acceptance criterion.",
    ),
)

# The six obligations of `dogfood-logs/466-decompose-run1/output.log`: id,
# description, what to look for, and the claims each cites.
_OBLIGATIONS_466 = (
    (
        "remove-per-requirement-derivation",
        (
            "The per-requirement obligation derivation (`requirement/obligations.py::decompose`, the "
            "summary pass, and the requirement registry's role in decomposition) is removed from the "
            "codebase together with its tests, so no code path produces obligations directly from "
            "requirements or lines."
        ),
        (
            "Diff deletes `decompose`, the summary pass, and the registry's decomposition role; their "
            "tests are deleted; no remaining code path generates obligations directly from "
            "requirements or lines."
        ),
        (5, 10),
    ),
    (
        "continue-no-per-requirement-carry",
        (
            "`--continue` no longer carries obligations per requirement and carries nothing until "
            "#443 lands."
        ),
        (
            "Running with `--continue` carries over no obligations from the prior run; the "
            "per-requirement carry code is gone."
        ),
        (6, 7, 12),
    ),
    (
        "continue-help-text",
        (
            "The `--continue` help text states what it carries until #443 lands, namely that it "
            "carries nothing."
        ),
        "`--help` output for `--continue` describes what is carried until #443 lands.",
        (7, 12),
    ),
    (
        "obligation-type-four-values",
        "`ObligationType` holds exactly the four types of DR-437, with the ten old values removed.",
        (
            "The `ObligationType` definition lists exactly four members matching DR-437; none of the "
            "ten old values remain."
        ),
        (8, 11),
    ),
    (
        "remove-old-type-branches",
        (
            "Every branch that reads the ten old obligation type values, including the per-type "
            "failure modes in `defects/taxonomy.py`, is removed."
        ),
        (
            "No references to the old type values remain in the code; `defects/taxonomy.py` has no "
            "per-type failure modes keyed on them."
        ),
        (8,),
    ),
    (
        "spec-7-3-updated",
        (
            'Spec §7.3 (requirement interpretation) has its "as built" paragraph describing '
            "synthesis rather than per-requirement derivation, and its type list is DR-437's four "
            "types with a pointer to DR-437."
        ),
        (
            "Spec §7.3 text: the as-built paragraph describes synthesis, lists the four DR-437 "
            "types, and references DR-437."
        ),
        (9, 13),
    ),
)


def claim_set_466() -> ClaimSet:
    """#466's mandate split into units, each with a decision, and the claims."""
    source = (MANDATE_466 / "mandate.md").read_text(encoding="utf-8")
    units, claims = [], []
    heading = "Remove the per-requirement obligation path and the ten old obligation types"
    for n, (text, decision, reason) in enumerate(_UNITS_466, start=1):
        start = source.index(text)
        span = TextSpan(start=start, end=start + len(text), text=text)
        line = source.count("\n", 0, start) + 1
        if text.startswith(("- ", "`ObligationType` holds")):
            heading = "Acceptance"
        unit = MandateUnit(
            id=f"unit-{n:02d}",
            heading=heading,
            line=line,
            span=span,
            decision=UnitDecision(decision),
            reason=reason,
            decided=bool(reason),
        )
        units.append(unit)
        if unit.feeds:
            claims.append(Claim(id=f"claim-{n:02d}", unit_id=unit.id, line=line, span=span))
    return ClaimSet(units=units, claims=claims)


def synthesis_466() -> SynthesisOutput:
    by_id = {c.id: c for c in claim_set_466().claims}
    obligations = []
    for oid, description, look_for, cited in _OBLIGATIONS_466:
        refs = [f"claim-{n:02d}" for n in cited]
        obligations.append(
            Obligation(
                id=oid,
                description=description,
                type=ObligationType.REQUESTED_BEHAVIOR,
                importance="critical",
                explicit=True,
                observable_behavior=look_for,
                claims=[Reference(kind="claim", id=r) for r in refs],
                source_spans=[by_id[r].span for r in refs],
            )
        )
    return SynthesisOutput(obligations=obligations)


def _decompose_466() -> ScreenRun:
    """A decompose run shaped on the owner's run over #466's mandate
    (`dogfood-logs/466-decompose-run1/`): its steps, call figures and outputs."""
    claims = claim_set_466().claims
    obligations = [o[0] for o in _OBLIGATIONS_466]
    return ScreenRun(
        record=RunRecord(
            run_id="24b336104d36c466",
            command="decompose",
            task_path="dogfood-logs/466-decompose-run1/mandate.md",
            mode="record",
            run_config=_CONFIG,
            started_at="2026-12-10T15:32:50.557837+00:00",
            ended_at="2026-12-10T15:33:11.865067+00:00",
            status="completed",
            outcome={"obligation_count": 6},
        ),
        steps=[
            Step(
                "input reading",
                0.0,
                0.002,
                produced=1,
                output=InputReadingOutput(task_text="(the mandate)"),
            ),
            Step(
                "prior run lookup",
                0.006,
                0.007,
                produced=0,
                skipped="no continued run was found",
                output=PriorRunLookupOutput(),
            ),
            Step(
                "task file parsing",
                0.008,
                0.013,
                produced=7,
                output=parse_task_file((MANDATE_466 / "mandate.md").read_text(encoding="utf-8")),
            ),
            Step(
                "unit classification",
                0.015,
                10.82,
                given=13,
                produced=len(claims),
                calls=[
                    Calls(
                        1,
                        True,
                        prompt=1853,
                        completion=778,
                        cost=0.011486,
                        seconds=10.79,
                        about=lambda _: {"whole": "mandate", "items": []},
                    )
                ],
                output=claim_set_466(),
            ),
            Step(
                "synthesis",
                10.82,
                20.58,
                given=len(claims),
                produced=6,
                calls=[
                    Calls(
                        1,
                        True,
                        prompt=3031,
                        completion=1351,
                        cost=0.0207735,
                        seconds=9.75,
                        about=lambda _: {
                            "whole": "mandate",
                            "items": [{"kind": "claim", "id": c.id} for c in claims],
                        },
                    )
                ],
                output=synthesis_466(),
            ),
            Step(
                "obligation linking",
                20.59,
                21.3,
                given=6,
                produced=6,
                calls=[
                    Calls(
                        1,
                        True,
                        model=_EMBEDDING,
                        provider="voyage",
                        prompt=374,
                        cost=7.48e-06,
                        seconds=0.71,
                        embedding=True,
                        about=lambda _: {
                            "whole": None,
                            "items": [{"kind": "obligation", "id": o} for o in obligations],
                        },
                    )
                ],
                output=LinkingOutput(obligations=synthesis_466().obligations),
            ),
            Step(
                "result storage",
                21.303,
                21.306,
                produced=1,
                output=ResultStorageOutput(),
            ),
        ],
    )


MADE_UP_STAGE = "frobnication"
MADE_UP_RUN = "f00dfacef00d0459"


def _made_up_output() -> dict[str, Any]:
    """A made-up step's output: every shape the generic viewer has to draw."""
    return {
        "summary": "Two widgets were frobnicated.\nOne was set aside.",
        "threshold": 0.25,
        "strict": True,
        "note": None,
        "tags": ["alpha", "beta"],
        "widgets": [
            {"id": "widget-1", "state": "frobnicated", "parts": [{"name": "gear", "count": 3}]},
            {"id": "widget-2", "state": "set aside", "reason": "no gear to turn"},
        ],
        "empty_list": [],
    }


def write_made_up_stage(directory: Path) -> None:
    """Add a step no `stages.STAGES` names to a run directory, as a later
    version of the tool would record it: a line in `stages.jsonl`, an output
    file in its envelope, and two calls under its own label."""
    started = datetime.fromisoformat(read_run_json(directory)["started_at"])
    line = StageLine.model_validate(
        {
            "name": MADE_UP_STAGE,
            "kind": "model",
            "status": "completed",
            "started_at": (started + timedelta(seconds=1)).isoformat(),
            "ended_at": (started + timedelta(seconds=3)).isoformat(),
            "seconds": 2.0,
            "calls": 2,
            "call_seconds": 3.0,
            "recorded_call_seconds": 3.0,
            "given": {"count": 2, "noun": "widgets"},
            "produced": {"count": 1, "noun": "frobnications"},
            "output": output_file(MADE_UP_STAGE),
            "reads": ["task file parsing"],
        }
    )
    with (directory / "stages.jsonl").open("a") as stages:
        stages.write(line.model_dump_json() + "\n")
    saved = StageOutputFile(stage=MADE_UP_STAGE, output=_made_up_output())
    path = directory / output_file(MADE_UP_STAGE)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(saved.model_dump_json() + "\n")
    with (directory / "calls.jsonl").open("a") as calls:
        for i in range(2):
            calls.write(
                json.dumps(
                    {
                        "key": hashlib.sha256(f"{MADE_UP_STAGE}|{i}".encode()).hexdigest(),
                        "stage": MADE_UP_STAGE,
                        "served_from": SERVED_FROM_PROVIDER,
                        "model": _SONNET,
                        "provider": "anthropic",
                        "seconds": 1.5,
                        "recorded_seconds": 1.5,
                        "usage": {"prompt_tokens": 100, "completion_tokens": 20, "cost_usd": 0.001},
                        "controls": {"temperature": 0.0},
                        "subjects": {"whole": None, "items": [{"kind": "test", "id": f"w-{i}"}]},
                    }
                )
                + "\n"
            )


def read_run_json(directory: Path) -> dict[str, Any]:
    return json.loads((directory / "run.json").read_text())


def _made_up_run() -> ScreenRun:
    return ScreenRun(
        record=RunRecord(
            run_id=MADE_UP_RUN,
            command="decompose",
            task_path="current-task.md",
            mode="record",
            run_config=_CONFIG,
            started_at="2026-12-10T09:00:00+00:00",
            ended_at="2026-12-10T09:00:04+00:00",
            status="completed",
            outcome={"obligation_count": 0},
        ),
        steps=[
            Step("input reading", 0.0, 0.01, produced=1),
            Step("task file parsing", 0.01, 0.02, produced=2),
        ],
    )


def stage_runs() -> list[ScreenRun]:
    return [_decompose_466(), _made_up_run()]


def write_stage_states(root: Path) -> Path:
    """Every state the Stage screen draws, under `root`: the screens' runs and
    fixtures, a decompose run shaped on #466's, and a run with a made-up step."""
    write_screen_states(root)
    for run in stage_runs():
        _write(root, run)
    write_made_up_stage(root / MADE_UP_RUN)
    return root


# --- recordings for the Call screen's tests (#460) ------------------------------
#
# Small fake recordings, in the shape `ModelClient._live_call` writes, for calls
# of the runs above. None is committed: they are written into a temporary store
# by `write_call_states`, beside the runs. Which calls get one:
#
# - the #466-shaped decompose: synthesis (a completion) and obligation linking
#   (an embedding). Its unit classification call has none: a deleted recording.
# - the check at scale: all eight defect enumeration calls. They share a system
#   line and instructions; each sends its own obligation and diff. The first
#   sends a diff of about 20,000 tokens. Seven ask for temperature 0.0 and seed 0
#   and record neither as applied, as the Anthropic adapter does; the eighth
#   records both as applied, so requested and applied agree.

CHECK_RUN = "a41c09e77d2b5f10"
D466_RUN = "24b336104d36c466"
SYSTEM_LINE = (
    "You are an acceptance reviewer. Answer only in the requested schema, and answer only "
    "the question the instructions ask."
)
_SYNTHESIS_INSTRUCTIONS = (
    "You are given a change mandate as a list of claims, each with an id, the line it starts "
    "on and the heading it sits under.\n\nProduce the obligations the delivered change must "
    "meet. Every obligation cites the claims that support it, by id. A claim that supports no "
    "obligation is listed under `uncited` with a one-sentence reason."
)
_ENUMERATION_INSTRUCTIONS = (
    "You are given ONE acceptance criterion and the changed production code.\n\n"
    "List the concrete ways that code could plausibly fail that criterion. For each, say what "
    "the correct code does, what the defective code does instead, and which region of the "
    "change it would live in. Consider missing cases, inverted conditions, narrowed scope and "
    "code that is never wired in.\n" + "Keep each defect to one sentence. " * 30
)
# About 20,000 tokens of diff, at four characters a token.
LONG_DIFF_CHARACTERS = 80_000


def call_key(step: str, i: int = 0, label: str | None = None) -> str:
    """The recording key `_call_lines` gives call `i` of `step` under `label`."""
    label = label or STAGE_BY_NAME[step].calls[0]
    return hashlib.sha256(f"{step}|{label}|{i}".encode()).hexdigest()


def _schema(name: str, properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": name,
        "schema": {
            "type": "object",
            "additionalProperties": False,
            "properties": properties,
            "required": list(properties),
        },
    }


def _synthesis_recording() -> dict[str, Any]:
    claims = claim_set_466().claims
    data = "The mandate's claims, in order:\n\n" + "\n".join(
        f"[{c.id}] line {c.line}\n    {' '.join(c.span.text.split())}" for c in claims
    )
    obligations = synthesis_466().obligations
    answer = {
        "obligations": [
            {
                "id": o.id,
                "claim_id": o.claims[0].id,
                "more_claim_ids": [r.id for r in o.claims[1:]],
                "type": o.type.value,
                "description": o.description,
                "observable_behavior": o.observable_behavior,
                "explicit": True,
                "importance": "critical",
            }
            for o in obligations
        ],
        "uncited": [],
    }
    item = {
        "type": "object",
        "properties": {
            "id": {"type": "string"},
            "claim_id": {"type": "string", "enum": [c.id for c in claims]},
            "more_claim_ids": {"type": "array", "items": {"type": "string"}},
            "type": {"type": "string", "enum": ["requested_behavior", "constraint"]},
            "description": {"type": "string"},
            "observable_behavior": {"type": "string"},
            "explicit": {"type": "boolean"},
            "importance": {"type": "string", "enum": ["critical", "normal"]},
        },
        "required": ["id", "claim_id", "type", "description"],
    }
    return {
        "request": {
            "model": _SONNET,
            "messages": [
                {"role": "system", "content": SYSTEM_LINE},
                {"role": "user", "content": _SYNTHESIS_INSTRUCTIONS},
                {"role": "user", "content": data},
            ],
            "response_schema": _schema(
                "_Synthesis",
                {
                    "obligations": {"type": "array", "items": item},
                    "uncited": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "claim_id": {"type": "string"},
                                "reason": {"type": "string"},
                            },
                        },
                    },
                },
            ),
            "temperature": 0.0,
            "seed": 0,
        },
        "response": json.dumps(answer, separators=(",", ":")),
        "usage": {"prompt_tokens": 3031, "completion_tokens": 1351, "cost_usd": 0.0207735},
        "stop_reason": "end_turn",
        "controls_applied": {"temperature": None, "seed": None},
    }


def _embedding_recording() -> dict[str, Any]:
    texts = [f"{o.description} {o.observable_behavior}" for o in synthesis_466().obligations]
    return {
        "request": {"kind": "embedding", "model": _EMBEDDING, "input": texts},
        "response": [[round(0.01 * (n + 1) * (d + 1), 4) for d in range(8)] for n in range(6)],
        "usage": {"prompt_tokens": 374, "completion_tokens": 0, "cost_usd": 7.48e-06},
    }


def _diff(i: int) -> str:
    """The diff call `i` sends: a short one, or for call 0 about 20,000 tokens."""
    head = (
        "diff --git a/src/acceptance/benchmark/instability.py "
        "b/src/acceptance/benchmark/instability.py\n@@ -205,6 +212,16 @@\n"
    )
    body = (
        "+def report_usage(runs: list[MeasuredRun]) -> str:\n"
        "+    calls = []\n"
        "+    for run in runs:\n"
        "+        calls.extend(run.client.observed_calls)\n"
        "+    return render_usage(summarize_usage(calls))\n"
    )
    if i:
        return head + body
    filler = "".join(
        f"+    # line {n:05d}: measured usage is summed over every repeat of the case\n"
        for n in range(LONG_DIFF_CHARACTERS // 72)
    )
    return head + body + filler


def _enumeration_recording(i: int) -> dict[str, Any]:
    obligation = _SCALE_OBLIGATIONS[i % 8]
    defects = next(s for s in _scale_defects() if s.obligation_id == obligation).defects
    data = f"The criterion:\n[{obligation}]\n\nThe changed code:\n{_diff(i)}"
    applied = {"temperature": 0.0, "seed": 0} if i == 7 else {"temperature": None, "seed": None}
    answer = {
        "defects": [
            {
                "slug": d.id.split("/", 1)[1],
                "type": d.type.value,
                "description": d.description,
                "code_refs": ["region-1"],
            }
            for d in defects
        ],
        "reason": "",
    }
    return {
        "request": {
            "model": _SONNET,
            "messages": [
                {"role": "system", "content": SYSTEM_LINE},
                {"role": "user", "content": _ENUMERATION_INSTRUCTIONS},
                {"role": "user", "content": data},
            ],
            "response_schema": _schema(
                "_Enumeration",
                {
                    "defects": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "slug": {"type": "string"},
                                "type": {"type": "string"},
                                "description": {"type": "string"},
                                "code_refs": {"type": "array", "items": {"type": "string"}},
                            },
                        },
                    },
                    "reason": {"type": "string"},
                },
            ),
            "temperature": 0.0,
            "seed": 0,
        },
        "response": json.dumps(answer, separators=(",", ":")),
        "usage": {"prompt_tokens": 8019, "completion_tokens": 1805, "cost_usd": 0.0356},
        "stop_reason": "end_turn",
        "controls_applied": applied,
    }


def call_recordings() -> dict[str, dict[str, Any]]:
    """Every fake recording, by its key."""
    recordings = {
        call_key("synthesis"): _synthesis_recording(),
        call_key("obligation linking"): _embedding_recording(),
    }
    for i in range(8):
        recordings[call_key("defect enumeration", i)] = _enumeration_recording(i)
    return recordings


def write_call_states(root: Path, transcripts: Path) -> Path:
    """Every state the Call screen draws: the Stage screen's runs under `root`,
    and the fake recordings in `transcripts`, which the two runs that have
    recordings name as their `transcript_root`. Returns `root`."""
    write_stage_states(root)
    transcripts.mkdir(parents=True, exist_ok=True)
    for key, recording in call_recordings().items():
        (transcripts / f"{key}.json").write_text(json.dumps(recording, sort_keys=True) + "\n")
    for run_id in (CHECK_RUN, D466_RUN):
        path = root / run_id / "run.json"
        record = json.loads(path.read_text())
        record["run_config"]["transcript_root"] = str(transcripts)
        path.write_text(json.dumps(record, indent=2) + "\n")
    return root


# --- a run for the Obligation screen's tests (#461) -----------------------------
#
# The committed fixture check (`20261209-fixture-check`) has two obligations,
# both partially supported. The screen also has to draw an obligation rated
# indeterminate, an unjudged pair, an open question, a scope exclusion owed no
# test, a claim two obligations share, and a rating that moved since the
# continued run. This run is the fixture check with those added, step output by
# step output, each parsed back into its model before it is written:
#
# - `final-payment-clears-balance`, cites claim-04 and claim-01 (which
#   `equal-payments` now cites too). Two defects: `rounding-left` has a pair
#   offered to the judge and never answered (unknown); `last-skipped` has a
#   verdict that the test passes with it, and no usable edit (survived). So it
#   is rated indeterminate: none killed, one unknown. A test is prescribed for
#   `last-skipped`; none was obtained for `rounding-left`.
# - `csv-export-unchanged`, a scope exclusion citing claim-05: held back from
#   defect enumeration, owed no test, and addressed with the scope examined.
# - an open question about claim-04's text, not resolved.
# - `one-per-month`'s second defect is now killed, so it is strongly supported
#   where the continued run (the fixture check) had it partially supported.

FIXTURE_CHECK = "20261209-fixture-check"
OBLIGATION_RUN = "461ab1e9a7e5c210"
FINAL = "final-payment-clears-balance"
EXCLUSION = "csv-export-unchanged"
_TASK_461 = (
    "# Task\nThe schedule pays the loan off in equal monthly payments.\n\n"
    "## Constraints\n- Every monthly payment is the same amount\n"
    "- The schedule has one payment per month\n- The last payment clears the balance\n\n"
    "## Scope exclusions\n- Do not change the CSV export\n"
)
_TEST = "test_loan.py::test_returns_a_payment_for_each_month"


def _span(text: str) -> TextSpan:
    start = _TASK_461.index(text)
    return TextSpan(text=text, start=start, end=start + len(text))


def _line(text: str) -> int:
    return _TASK_461.count("\n", 0, _TASK_461.index(text)) + 1


def _load(directory: Path, stage: str) -> Any:
    saved = StageOutputFile.model_validate_json((directory / output_file(stage)).read_text())
    return saved.parsed()


def _obligation_run_outputs(directory: Path) -> dict[str, BaseModel]:
    """Each changed step output, keyed by step name."""
    units = _load(directory, "unit classification")
    for n, (text, heading) in enumerate(
        [
            ("The last payment clears the balance", "Constraints"),
            ("Do not change the CSV export", "Scope exclusions"),
        ],
        start=4,
    ):
        span, line = _span(text), _line(text)
        units.units.append(
            MandateUnit(
                id=f"unit-{n:02d}",
                heading=heading,
                line=line,
                span=span,
                decision=UnitDecision.FEEDS,
                reason="test double",
            )
        )
        units.claims.append(
            Claim(id=f"claim-{n:02d}", unit_id=f"unit-{n:02d}", line=line, span=span)
        )
    claim = {c.id: c for c in units.claims}

    def cite(*ids: str) -> dict[str, Any]:
        return {
            "claims": [Reference(kind="claim", id=i) for i in ids],
            "source_spans": [claim[i].span for i in ids],
        }

    final = Obligation(
        id=FINAL,
        description="The last payment clears the balance",
        type=ObligationType.REQUESTED_BEHAVIOR,
        importance="critical",
        explicit=True,
        observable_behavior="After the last payment the outstanding balance is exactly zero",
        **cite("claim-04", "claim-01"),
    )
    exclusion = Obligation(
        id=EXCLUSION,
        description="The CSV export is not changed",
        type=ObligationType.SCOPE_EXCLUSION,
        importance="normal",
        explicit=True,
        observable_behavior="No change touches the CSV export",
        required_evidence=RequiredEvidence.CODE_ONLY,
        required_evidence_reason="A scope exclusion is satisfied by work not done; no test can "
        "show that something was left alone.",
        satisfied_by_absence=True,
        **cite("claim-05"),
    )
    synthesis = _load(directory, "synthesis")
    bare = []
    for o in synthesis.obligations:
        if o.id == "equal-payments":
            o = o.model_copy(update=cite("claim-02", "claim-01"))
        bare.append(o)
    bare += [final, exclusion]
    synthesis = synthesis.model_copy(update={"obligations": bare, "uncited": []})
    linking = _load(directory, "obligation linking").model_copy(update={"obligations": bare})

    d1 = Defect(
        id=f"{FINAL}/rounding-left",
        obligation_id=FINAL,
        type=DefectType.BOUNDARY_UNHANDLED,
        description="Rounding leaves a few cents owing after the last payment.",
        code_refs=["loan.py#0"],
    )
    d2 = Defect(
        id=f"{FINAL}/last-skipped",
        obligation_id=FINAL,
        type=DefectType.MISSING_CASE,
        description="The last payment is computed like every other one, so the remainder is "
        "never added to it.",
        code_refs=["loan.py#0"],
    )
    enumeration = _load(directory, "defect enumeration")
    enumeration.defect_sets.append(DefectSet(obligation_id=FINAL, defects=[d1, d2]))
    enumeration.held_back.append(
        HeldBack(obligation_id=EXCLUSION, reason="requires no test evidence")
    )

    executed = _load(directory, "execution tier")
    executed.attempts.append(
        MutationAttempt(
            defect_id=d2.id,
            outcome=MutationOutcomeKind.NOT_MUTABLE,
            reason="no single contiguous edit makes the last payment skip the remainder",
        )
    )

    pairs = _load(directory, "defect-to-test pair mapping")
    verdicts = []
    for v in pairs.verdicts:
        if v.defect_id == "one-per-month/wrong-amount":
            v = v.model_copy(update={"kills": True, "judged_by": PairJudge.JEV})
        verdicts.append(v)
    verdicts.append(
        PairVerdict(
            defect_id=d2.id,
            test_id=_TEST,
            kills=False,
            reason="",
            judged_by=PairJudge.MODEL,
            jev_probability=0.41,
        )
    )
    pairs = pairs.model_copy(
        update={
            "verdicts": verdicts,
            "unjudged": [
                UnjudgedPair(
                    defect_id=d1.id,
                    test_id=_TEST,
                    cause=UnjudgedCause.UNANSWERED,
                    reason="the judge's answer named no verdict for this pair",
                )
            ],
        }
    )

    supports = []
    for s in _load(directory, "support derivation").support:
        if s.obligation_id == "one-per-month":
            s = s.model_copy(
                update={
                    "evidence_class": "strongly_supported",
                    "covered": 2,
                    "explanation": "Some candidate test would fail on 2 of 2 enumerated ways "
                    "this change could fail the criterion (static prediction).",
                }
            )
        supports.append(s)
    supports.append(
        DerivedSupport(
            obligation_id=FINAL,
            evidence_class="indeterminate",
            explanation="Of 2 enumerated ways this change could fail the criterion, none is "
            "known to be caught and at least one was never judged, so the criterion's test "
            "evidence cannot be classified.",
            enumerated=2,
            covered=0,
            unknown=1,
            achieved_tier=EvidenceTier.STATIC,
        )
    )
    rated = {s.obligation_id: s for s in supports}
    hunk = DiffRef(file="loan.py", hunk_header="@@ -1,2 +1,3 @@")

    def final_copy(o: Obligation) -> Obligation:
        s = rated.get(o.id)
        update: dict[str, Any] = {"coverage_status": "addressed"}
        if o.id == EXCLUSION:
            update["scope_examined"] = ["loan.py#@@ -1,2 +1,3 @@"]
        else:
            update["coverage_refs"] = ["loan.py#@@ -1,2 +1,3 @@"]
        if s is not None:
            update |= {
                "evidence_class": s.evidence_class,
                "enumerated_defects": s.enumerated,
                "covered_defects": s.covered,
                "achieved_evidence_tier": s.achieved_tier,
                "test_evidence": s.test_links,
            }
        return o.model_copy(update=update)

    finals = [final_copy(o) for o in bare]
    support = _load(directory, "support derivation").model_copy(
        update={"support": supports, "obligations": finals}
    )

    coverage = _load(directory, "coverage classification")
    coverage.coverages += [
        ImplementationCoverage(
            obligation_id=FINAL,
            status=CoverageStatus.ADDRESSED,
            rationale="amortize adds the remainder to the last payment.",
            diff_refs=[hunk],
        ),
        ImplementationCoverage(
            obligation_id=EXCLUSION,
            status=CoverageStatus.ADDRESSED,
            rationale="No change touches the CSV export.",
            scope_examined=[hunk],
        ),
    ]
    coverage = coverage.model_copy(update={"obligations": finals})

    recommendation = _load(directory, "test recommendation")
    prescribed = recommendation.prescribed
    kept = [r for r in prescribed.recommendations if r.obligation_id != "one-per-month"]
    kept.append(
        TestRecommendation(
            obligation_id=FINAL,
            defect_id=d2.id,
            criterion=final.observable_behavior,
            required_inputs="a principal that does not divide evenly by the month count",
            boundary_conditions="the last month",
            expected_output="a balance of exactly zero after the last payment",
            required_assertions=["the payments sum to the principal"],
            plausible_defect=d2.description,
            repo_conventions="pytest",
        )
    )
    prescribed = prescribed.model_copy(
        update={
            "recommendations": kept,
            "unobtained": [
                UnobtainedRecommendation(
                    obligation_id=FINAL,
                    defect_id=d1.id,
                    criterion=final.observable_behavior,
                    reason="the answer held no recommendation for this defect",
                )
            ],
        }
    )
    recommendation = recommendation.model_copy(
        update={"prescribed": prescribed, "obligations": finals}
    )

    question = OpenQuestion(
        id="oq-final-rounding",
        question="Should the last payment absorb the rounding, or should every payment be "
        "rounded up?",
        source_spans=[claim["claim-04"].span],
    )
    questions = _load(directory, "open-question judgment").model_copy(
        update={"open_questions": [question]}
    )
    reading = _load(directory, "input reading").model_copy(update={"task_text": _TASK_461})
    return {
        "input reading": reading,
        "unit classification": units,
        "synthesis": synthesis,
        "obligation linking": linking,
        "open-question judgment": questions,
        "defect enumeration": enumeration,
        "execution tier": executed,
        "defect-to-test pair mapping": pairs,
        "support derivation": support,
        "coverage classification": coverage,
        "test recommendation": recommendation,
    }


def _subjects(*items: tuple[str, str], whole: str | None = None) -> dict[str, Any]:
    return {"whole": whole, "items": [{"kind": k, "id": i} for k, i in items]}


def write_obligation_states(root: Path) -> Path:
    """The fixture check and the run built on it for the Obligation screen,
    under `root`. Returns `root`."""
    root.mkdir(parents=True, exist_ok=True)
    source = FIXTURE_RUNS / FIXTURE_CHECK
    if not (root / FIXTURE_CHECK).exists():
        shutil.copytree(source, root / FIXTURE_CHECK)
    directory = root / OBLIGATION_RUN
    shutil.copytree(source, directory)
    outputs = _obligation_run_outputs(directory)
    for name, model in outputs.items():
        _write_output(directory, name, model)

    review = Review.from_dict(json.loads((directory / "review.json").read_text()))
    review = review.model_copy(
        update={
            "obligation_map": outputs["support derivation"].obligations,
            "open_questions": outputs["open-question judgment"].open_questions,
        }
    )
    (directory / "review.json").write_text(json.dumps(review.to_dict()) + "\n")

    d1, d2 = (d.id for d in outputs["defect enumeration"].defect_sets[-1].defects)
    claims = [("claim", c.id) for c in outputs["unit classification"].claims]
    everyone = [("obligation", o.id) for o in outputs["synthesis"].obligations]
    calls = [json.loads(line) for line in (directory / "calls.jsonl").read_text().splitlines()]
    by_stage = {c["stage"]: c for c in calls}
    for call in calls:
        if call["stage"] == "synthesis":
            call["subjects"] = _subjects(*claims, whole="mandate")
        elif call["stage"] in ("coverage classification", "unrequested-change detection"):
            call["subjects"] = _subjects(*everyone, whole="change")
        elif call["stage"] == "test recommendation":
            # `one-per-month` is now covered, so only `equal-payments` is asked about.
            call["subjects"] = _subjects(("defect", "equal-payments/wrong-amount"))
    added = [
        ("defect enumeration", _subjects(("obligation", FINAL))),
        ("mutation descriptor", _subjects(("defect", d2))),
        ("defect-to-test pair mapping", _subjects(("defect", d1), ("defect", d2), ("test", _TEST))),
        ("defect-to-test pair judgement (Jev)", _subjects(("defect", d2), ("test", _TEST))),
        ("test recommendation", _subjects(("defect", d1), ("defect", d2))),
    ]
    for n, (label, subjects) in enumerate(added):
        call = dict(by_stage[label])
        call["key"] = hashlib.sha256(f"{OBLIGATION_RUN}|{label}|{n}".encode()).hexdigest()
        call["subjects"] = subjects
        calls.append(call)
    (directory / "calls.jsonl").write_text("".join(json.dumps(c) + "\n" for c in calls))

    record = RunRecord.model_validate_json((directory / "run.json").read_text())
    record = record.model_copy(
        update={
            "run_id": OBLIGATION_RUN,
            "continues": FIXTURE_CHECK,
            "started_at": "2026-12-10T09:30:00+00:00",
            "ended_at": "2026-12-10T09:30:02.500000+00:00",
            "totals": summarize(calls).totals(),
        }
    )
    (directory / "run.json").write_text(record.model_dump_json(indent=2) + "\n")
    return root


# --- check runs for the Report tab (#462) ---------------------------------------

REPORT_RUN = "462c4ec4a41c09e7"  # incomplete: findings, a recommendation, an open question
CLARIFY_RUN = "462c1a51f1ca7e00"  # needs_clarification: the open question left open
POSITIVE_RUN = "462b0a2d5e7f1c00"  # no_material_gaps, with its bound beside it


def _report_review(
    review: Review, prescribed: Any, *, positive: bool, question_open: bool
) -> Review:
    """The Obligation screen's run, changed into one of the Report tab's states.

    The completion is derived by `verdict.derive_verdict`, the function the
    pipeline derives it with, from the obligations, findings and questions
    below, so each run's verdict, rationale and limitations are what a real
    review over them would hold.
    """
    obligations = []
    for o in review.obligation_map:
        if positive and o.required_evidence.requires_tests:
            o = o.model_copy(
                update={
                    "evidence_class": "strongly_supported",
                    "covered_defects": o.enumerated_defects,
                    "test_evidence": o.test_evidence or [_TEST],
                    "achieved_evidence_tier": EvidenceTier.DEFECT_KILLED
                    if o.id == "one-per-month"
                    else EvidenceTier.STATIC,
                }
            )
        obligations.append(o)
    [question] = review.open_questions
    if not question_open:
        question = question.model_copy(
            update={
                "resolved": True,
                "resolution_rationale": "The diff adds the remainder to the last payment, so "
                "the last payment absorbs the rounding.",
            }
        )
    findings = [*review.findings, declaration_absent_finding()]
    update: dict[str, Any] = {
        "obligation_map": obligations,
        "open_questions": [question],
        "findings": findings,
        "completion": derive_verdict(
            obligations, findings, [question], review.claim_set, review.uncited_claims
        ),
    }
    if positive:
        update |= {"recommendations": [], "unobtained_recommendations": [], "delta": None}
    else:
        # What this run's recommendation step prescribed, as it saved it: one
        # for each obligation not strongly supported, and one asked for and
        # not obtained.
        update["recommendations"] = list(prescribed.recommendations)
        update["unobtained_recommendations"] = list(prescribed.unobtained)
        update["delta"] = ReviewDelta(
            prior_reviewed_revision="1c0e2aa4" + "0" * 32,
            previous_verdict="incomplete",
            verdict=update["completion"].verdict.value,
            obligation_changes=[
                ObligationChange(
                    obligation_id="one-per-month",
                    description="The schedule has one payment per month",
                    previous_coverage_status="addressed",
                    coverage_status="addressed",
                    previous_evidence_class="partially_supported",
                    evidence_class="strongly_supported",
                ),
                ObligationChange(
                    obligation_id=FINAL,
                    description="The last payment clears the balance",
                    previous_coverage_status="addressed",
                    coverage_status="addressed",
                    previous_evidence_class="partially_supported",
                    evidence_class="indeterminate",
                ),
            ],
        )
    return review.model_copy(update=update)


def write_report_states(root: Path) -> Path:
    """Three check runs for the Report tab under `root`, beside the Obligation
    screen's runs they are built from. Returns `root`."""
    write_obligation_states(root)
    source = root / OBLIGATION_RUN
    review = Review.from_dict(json.loads((source / "review.json").read_text()))
    prescribed = _load(source, "test recommendation").prescribed
    for n, (run_id, positive, question_open) in enumerate(
        [(REPORT_RUN, False, False), (CLARIFY_RUN, False, True), (POSITIVE_RUN, True, False)]
    ):
        directory = root / run_id
        shutil.copytree(source, directory)
        changed = _report_review(review, prescribed, positive=positive, question_open=question_open)
        (directory / "review.json").write_text(json.dumps(changed.to_dict()) + "\n")
        completion = changed.completion
        _write_output(
            directory,
            "verdict",
            VerdictOutput(findings=changed.findings, completion=completion, delta=changed.delta),
        )
        record = RunRecord.model_validate_json((directory / "run.json").read_text())
        record = record.model_copy(
            update={
                "run_id": run_id,
                "continues": OBLIGATION_RUN if not positive else None,
                "started_at": f"2026-12-10T1{n}:00:00+00:00",
                "ended_at": f"2026-12-10T1{n}:00:02.500000+00:00",
                "outcome": {**(record.outcome or {}), "verdict": completion.verdict.value},
            }
        )
        (directory / "run.json").write_text(record.model_dump_json(indent=2) + "\n")
    return root


# --- runs for the Compare screen (#464) -------------------------------------------
#
# Each is the fixture check copied and changed in one stated way, so the
# comparison's every difference is one the fixture made:
#
# - `COMPARE_RUN` continues the fixture check over the same inputs. Exactly two
#   things differ: `equal-payments` is reworded and renamed
#   `same-payment-each-month` (it cites the same claim), and `one-per-month`'s
#   rating moves from partially to strongly supported because pair mapping now
#   says a test kills `one-per-month/wrong-amount`. Its calls are replayed but
#   for pair mapping's, asked again, and its renamed obligation's defect set is
#   reused from an earlier review, so the enumeration call about it is not made.
# - `REPLAY_FIRST` and `REPLAY_SECOND` are the fixture check with every call
#   replayed, the second slower: identical results, only the time differs.
# - `OTHER_HEAD` is the fixture check at another head under another tool
#   version: the inputs differ, and the comparison says which.

COMPARE_RUN = "464c0de5a1b2c3d4"
REPLAY_FIRST = "464a11ce5eed0001"
REPLAY_SECOND = "464a11ce5eed0002"
OTHER_HEAD = "464d1ffe12e4ead0"
RENAMED = "same-payment-each-month"
REWORDED = "Each month's payment is the same amount"
MOVED = "one-per-month"
_OTHER_HEAD_SHA = "9c1e7d2b4a6f8e0d1c3b5a79e8f6d4c2b0a19283"


def _walk(value: Any, change: Callable[[Any], Any]) -> Any:
    """`value` with `change` applied to every dict and string inside it."""
    if isinstance(value, dict):
        return change({k: _walk(v, change) for k, v in value.items()})
    if isinstance(value, list):
        return [_walk(v, change) for v in value]
    return change(value)


def _rewrite(directory: Path, change: Callable[[Any], Any]) -> None:
    """Apply `change` through every saved output, the review and the calls."""
    for path in [*(directory / "outputs").glob("*.json"), directory / "review.json"]:
        path.write_text(json.dumps(_walk(json.loads(path.read_text()), change)) + "\n")
    calls = directory / "calls.jsonl"
    lines = [_walk(json.loads(line), change) for line in calls.read_text().splitlines()]
    calls.write_text("".join(json.dumps(c) + "\n" for c in lines))


def _copy_run(root: Path, run_id: str, **fields: Any) -> Path:
    directory = root / run_id
    shutil.copytree(FIXTURE_RUNS / FIXTURE_CHECK, directory)
    record = RunRecord.model_validate_json((directory / "run.json").read_text())
    (directory / "run.json").write_text(
        record.model_copy(update={"run_id": run_id, **fields}).model_dump_json(indent=2) + "\n"
    )
    return directory


def _retime(directory: Path, *, scale: float, live: Callable[[dict], bool]) -> None:
    """Every call replayed unless `live` says it was asked again; each step's
    wall time multiplied by `scale`; the run's totals summed again."""
    calls = [json.loads(line) for line in (directory / "calls.jsonl").read_text().splitlines()]
    for call in calls:
        if not live(call):
            call["served_from"] = SERVED_FROM_RECORDING
            call["seconds"] = None
        else:
            call["served_from"] = SERVED_FROM_PROVIDER
            call["seconds"] = call.get("recorded_seconds")
    (directory / "calls.jsonl").write_text("".join(json.dumps(c) + "\n" for c in calls))
    record = RunRecord.model_validate_json((directory / "run.json").read_text())
    started = datetime.fromisoformat(record.started_at)
    lines = []
    at = 0.0
    for raw in (directory / "stages.jsonl").read_text().splitlines():
        line = json.loads(raw)
        mine = [c for c in calls if (stage_for(c) == line["name"])]
        seconds = (line.get("seconds") or 0.0) * scale
        live_seconds = [c["seconds"] for c in mine if c["seconds"] is not None]
        line |= {
            "calls": len(mine),
            "seconds": seconds,
            "started_at": (started + timedelta(seconds=at)).isoformat(),
            "ended_at": (started + timedelta(seconds=at + seconds)).isoformat(),
            "call_seconds": sum(live_seconds) if live_seconds else None,
        }
        at += seconds
        lines.append(json.dumps(line))
    (directory / "stages.jsonl").write_text("".join(line + "\n" for line in lines))
    ended = started + timedelta(seconds=at + 0.05)
    (directory / "run.json").write_text(
        record.model_copy(
            update={"ended_at": ended.isoformat(), "totals": summarize(calls).totals()}
        ).model_dump_json(indent=2)
        + "\n"
    )


def stage_for(call: dict) -> str | None:
    """The step a recorded call belongs to, by its label."""
    step = stage_for_call(call.get("stage") or "")
    return step.name if step is not None else None


def _rename_and_reword(value: Any) -> Any:
    if isinstance(value, str):
        return value.replace("equal-payments", RENAMED)
    if isinstance(value, dict) and value.get("id") == RENAMED and "observable_behavior" in value:
        return value | {"description": REWORDED}
    return value


def _move_rating(value: Any) -> Any:
    if not isinstance(value, dict):
        return value
    if value.get("defect_id") == f"{MOVED}/wrong-amount" and "kills" in value:
        return value | {"kills": True, "judged_by": "jev", "jev_probability": 0.8}
    if value.get("obligation_id") == MOVED and "evidence_class" in value and "covered" in value:
        return value | {
            "evidence_class": "strongly_supported",
            "covered": 2,
            "explanation": "Some candidate test would fail on 2 of 2 enumerated ways this "
            "change could fail the criterion (static prediction).",
        }
    if value.get("id") == MOVED and value.get("evidence_class") is not None:
        return value | {"evidence_class": "strongly_supported", "covered_defects": 2}
    if isinstance(value.get("recommendations"), list):
        kept = [r for r in value["recommendations"] if r.get("obligation_id") != MOVED]
        value = value | {"recommendations": kept}
    if "rationale" in value and "verdict" in value:
        value = value | {
            "rationale": f"1 obligation(s) with non-discriminating test evidence ({RENAMED})."
        }
    return value


def _reuse_renamed_defects(directory: Path) -> None:
    """The renamed obligation's defect set reused from an earlier review: its
    enumeration call is not made."""
    path = directory / output_file("defect enumeration")
    saved = json.loads(path.read_text())
    for defect_set in saved["output"]["defect_sets"]:
        if defect_set["obligation_id"] == RENAMED:
            defect_set["carried_from"] = "25e64fad92163c239f36caaf059b22568697dd39"
    path.write_text(json.dumps(saved) + "\n")
    calls = [json.loads(line) for line in (directory / "calls.jsonl").read_text().splitlines()]
    kept = [
        c
        for c in calls
        if not (
            c["stage"] == "defect enumeration"
            and any(i["id"] == RENAMED for i in (c.get("subjects") or {}).get("items") or [])
        )
    ]
    (directory / "calls.jsonl").write_text("".join(json.dumps(c) + "\n" for c in kept))


def write_compare_states(root: Path) -> Path:
    """The fixture check and the four runs compared against it, under `root`."""
    root.mkdir(parents=True, exist_ok=True)
    if not (root / FIXTURE_CHECK).exists():
        shutil.copytree(FIXTURE_RUNS / FIXTURE_CHECK, root / FIXTURE_CHECK)

    directory = _copy_run(
        root,
        COMPARE_RUN,
        continues=FIXTURE_CHECK,
        arguments={"continue_from": FIXTURE_CHECK, "task": "task.md"},
        started_at="2026-12-10T10:15:00+00:00",
    )
    _rewrite(directory, _rename_and_reword)
    _rewrite(directory, _move_rating)
    _reuse_renamed_defects(directory)
    _retime(directory, scale=0.6, live=lambda c: c["stage"] == "defect-to-test pair mapping")

    for run_id, started, scale in (
        (REPLAY_FIRST, "2026-12-10T11:00:00+00:00", 1.0),
        (REPLAY_SECOND, "2026-12-10T11:05:00+00:00", 1.7),
    ):
        _retime(
            _copy_run(root, run_id, started_at=started, mode="replay"),
            scale=scale,
            live=lambda c: False,
        )

    record = RunRecord.model_validate_json((root / FIXTURE_CHECK / "run.json").read_text())
    _retime(
        _copy_run(
            root,
            OTHER_HEAD,
            head=_OTHER_HEAD_SHA,
            arguments=record.arguments | {"head": _OTHER_HEAD_SHA},
            tool_version="0.2.0",
            started_at="2026-12-10T12:00:00+00:00",
        ),
        scale=1.0,
        live=lambda c: c["served_from"] == SERVED_FROM_PROVIDER,
    )
    return root


# --- runs for the Graph tab's read layer (#486) ---------------------------------
#
# No saved run, committed or real, has linking merging two drafts, and none of
# the committed ones has a set-aside test. `GRAPH_RUN` is the Obligation
# screen's run (`OBLIGATION_RUN`) with these added, step output by step output:
#
# - synthesis wrote `equal-payments` citing claim-02 and `same-amount-each-month`
#   citing claim-01; linking merged the second into the first, which now cites
#   both, and recorded the decision;
# - `schedule-reads-clearly` requires evidence that is neither code nor tests;
# - the open question is about claim-03's text, so `one-per-month` is the
#   obligation with an open question and `final-payment-clears-balance` is
#   only indeterminate;
# - four more tests: one judged but catching nothing, one set aside whose
#   verdict catches nothing, one set aside that a verdict credits with a catch,
#   and one whose only pair was prefiltered.
#
# `GRAPH_NO_DEFECT_RUN` is the fixture check with no defect enumerated, the
# shape of five real sample-invoice check runs. `GRAPH_NO_PAIRS_RUN` is the
# fixture check with no execution tier or pair judgement output saved.

GRAPH_RUN = "486a9a9b1e0c0001"
GRAPH_NO_DEFECT_RUN = "486a9a9b1e0c0002"
GRAPH_NO_PAIRS_RUN = "486a9a9b1e0c0003"
ABSORBED = "same-amount-each-month"
NEITHER = "schedule-reads-clearly"
JUDGED_TEST = "test_loan.py::test_csv_export_has_a_header"
ASIDE_TEST = "test_loan.py::test_rates_are_fetched"
ASIDE_CATCHING_TEST = "test_loan.py::test_counts_months_against_the_server"
PREFILTERED_TEST = "test_loan.py::test_formats_currency"
ASIDE_REASON = "the test attempted to reach the network"


def _copy_fixture(root: Path, source: Path, run_id: str) -> Path:
    directory = root / run_id
    shutil.copytree(source, directory)
    record = RunRecord.model_validate_json((directory / "run.json").read_text())
    record = record.model_copy(update={"run_id": run_id, "continues": None})
    (directory / "run.json").write_text(record.model_dump_json(indent=2) + "\n")
    return directory


def _review_of(directory: Path) -> Review:
    return Review.from_dict(json.loads((directory / "review.json").read_text()))


def _write_review(directory: Path, review: Review) -> None:
    (directory / "review.json").write_text(json.dumps(review.to_dict()) + "\n")


def _graph_run(root: Path) -> None:
    directory = _copy_fixture(root, root / OBLIGATION_RUN, GRAPH_RUN)
    units = _load(directory, "unit classification")
    claim = {c.id: c for c in units.claims}

    def cite(*ids: str) -> dict[str, Any]:
        return {
            "claims": [Reference(kind="claim", id=i) for i in ids],
            "source_spans": [claim[i].span for i in ids],
        }

    neither = Obligation(
        id=NEITHER,
        description="A person finds the schedule easy to read",
        type=ObligationType.REQUESTED_BEHAVIOR,
        importance="normal",
        explicit=False,
        observable_behavior="A reader can follow the schedule without help",
        required_evidence=RequiredEvidence.NEITHER,
        required_evidence_reason="Whether a schedule reads clearly is a judgement only a "
        "person can make.",
        **cite("claim-01"),
    )
    synthesis = _load(directory, "synthesis")
    drafts = []
    for o in synthesis.obligations:
        if o.id == "equal-payments":
            survivor = o.model_copy(update=cite("claim-02"))
            absorbed = o.model_copy(
                update={
                    "id": ABSORBED,
                    "description": "Each month's payment is the same amount",
                    **cite("claim-01"),
                }
            )
            drafts += [survivor, absorbed]
        else:
            drafts.append(o)
    drafts.append(neither)
    _write_output(directory, "synthesis", synthesis.model_copy(update={"obligations": drafts}))

    linking = _load(directory, "obligation linking")
    linked = [*linking.obligations, neither]
    decisions = [*linking.merge_decisions, MergeDecision.between(survivor, absorbed, True)]
    _write_output(
        directory,
        "obligation linking",
        linking.model_copy(update={"obligations": linked, "merge_decisions": decisions}),
    )

    question = OpenQuestion(
        id="oq-month-boundaries",
        question="Does a payment on the first of the month count for that month or the last?",
        source_spans=[claim["claim-03"].span],
    )
    questions = _load(directory, "open-question judgment")
    _write_output(
        directory,
        "open-question judgment",
        questions.model_copy(update={"open_questions": [question]}),
    )

    discovery = _load(directory, "test discovery")
    discovery.tests += [
        DiscoveredTest(test_id=t, file="test_loan.py", reasons=[DiscoveryReason.ADDED_OR_MODIFIED])
        for t in (JUDGED_TEST, ASIDE_TEST, ASIDE_CATCHING_TEST, PREFILTERED_TEST)
    ]
    _write_output(directory, "test discovery", discovery)

    executed = _load(directory, "execution tier")
    executed.set_aside += [
        SetAsideTest(
            test_id=t,
            kind=TestOutcomeKind.NETWORK_BLOCKED,
            reason=ASIDE_REASON,
            error_type="SocketBlockedError",
        )
        for t in (ASIDE_TEST, ASIDE_CATCHING_TEST)
    ]
    _write_output(directory, "execution tier", executed)

    pairs = _load(directory, "defect-to-test pair mapping")
    pairs.verdicts += [
        PairVerdict(defect_id="equal-payments/wrong-count", test_id=JUDGED_TEST, kills=False),
        PairVerdict(defect_id="equal-payments/wrong-amount", test_id=ASIDE_TEST, kills=False),
        PairVerdict(defect_id="one-per-month/wrong-count", test_id=ASIDE_CATCHING_TEST, kills=True),
    ]
    pairs.unjudged.append(
        UnjudgedPair(
            defect_id="equal-payments/wrong-amount",
            test_id=PREFILTERED_TEST,
            cause=UnjudgedCause.PREFILTERED,
            reason="no path from the test to the changed region",
        )
    )
    _write_output(directory, "defect-to-test pair mapping", pairs)

    review = _review_of(directory)
    final_neither = neither.model_copy(update={"coverage_status": "requires_non_code_evidence"})
    _write_review(
        directory,
        review.model_copy(
            update={
                "obligation_map": [*review.obligation_map, final_neither],
                "open_questions": [question],
            }
        ),
    )


def _graph_no_defect_run(root: Path) -> None:
    directory = _copy_fixture(root, FIXTURE_RUNS / FIXTURE_CHECK, GRAPH_NO_DEFECT_RUN)
    enumeration = _load(directory, "defect enumeration")
    sets = [
        DefectSet(
            obligation_id=s.obligation_id,
            reason="The criterion holds by construction in the delivered code.",
        )
        for s in enumeration.defect_sets
    ]
    _write_output(
        directory, "defect enumeration", enumeration.model_copy(update={"defect_sets": sets})
    )
    executed = _load(directory, "execution tier")
    decision = executed.decision.model_copy(
        update={
            "run": False,
            "reason": "the project's tests were not run: no enumerated defect names a changed "
            "region that could be edited, so there was nothing to observe a test against",
        }
    )
    _write_output(
        directory,
        "execution tier",
        executed.model_copy(update={"decision": decision, "attempts": [], "verdicts": []}),
    )
    _write_output(directory, "defect-to-test pair mapping", PairMappingResult())
    review = _review_of(directory)
    rated = [
        o.model_copy(
            update={
                "evidence_class": "no_plausible_defect",
                "enumerated_defects": 0,
                "covered_defects": 0,
                "test_evidence": [],
            }
        )
        for o in review.obligation_map
    ]
    _write_review(directory, review.model_copy(update={"obligation_map": rated}))


def _graph_no_pairs_run(root: Path) -> None:
    directory = _copy_fixture(root, FIXTURE_RUNS / FIXTURE_CHECK, GRAPH_NO_PAIRS_RUN)
    for stage in ("execution tier", "defect-to-test pair mapping"):
        (directory / output_file(stage)).unlink()


# `GRAPH_ONE_SURVIVOR_RUN` (#487) is the fixture check with exactly one
# obligation short: the pair judgement credits the one test with catching
# `one-per-month/wrong-amount`, and the review rates `one-per-month` strongly
# supported, so `equal-payments` is the only obligation with weak evidence and
# `equal-payments/wrong-amount` the only defect that survives.

GRAPH_ONE_SURVIVOR_RUN = "487a9a9b1e0c0004"
SURVIVOR = "equal-payments/wrong-amount"


def _graph_one_survivor_run(root: Path) -> None:
    directory = _copy_fixture(root, FIXTURE_RUNS / FIXTURE_CHECK, GRAPH_ONE_SURVIVOR_RUN)
    pairs = _load(directory, "defect-to-test pair mapping")
    verdicts = [
        v.model_copy(update={"kills": True}) if v.defect_id == "one-per-month/wrong-amount" else v
        for v in pairs.verdicts
    ]
    _write_output(
        directory, "defect-to-test pair mapping", pairs.model_copy(update={"verdicts": verdicts})
    )
    review = _review_of(directory)
    rated = [
        o.model_copy(update={"evidence_class": "strongly_supported", "covered_defects": 2})
        if o.id == "one-per-month"
        else o
        for o in review.obligation_map
    ]
    _write_review(directory, review.model_copy(update={"obligation_map": rated}))


# `GRAPH_ADDED_RUN` (#488) is `GRAPH_RUN` with one more obligation, which
# open-question judgment added after linking: `first-of-month-counts`, citing
# claim-03. No saved run, committed or real, has one.

GRAPH_ADDED_RUN = "488a9a9b1e0c0005"
ADDED = "first-of-month-counts"


def _graph_added_run(root: Path) -> None:
    directory = _copy_fixture(root, root / GRAPH_RUN, GRAPH_ADDED_RUN)
    units = _load(directory, "unit classification")
    claim = {c.id: c for c in units.claims}
    added = Obligation(
        id=ADDED,
        description="A payment made on the first of a month counts for that month",
        type=ObligationType.REQUESTED_BEHAVIOR,
        importance="normal",
        explicit=False,
        observable_behavior="A payment dated the first is listed under that month",
        required_evidence=RequiredEvidence.CODE_AND_TESTS,
        claims=[Reference(kind="claim", id="claim-03")],
        source_spans=[claim["claim-03"].span],
    )
    questions = _load(directory, "open-question judgment")
    _write_output(
        directory,
        "open-question judgment",
        questions.model_copy(update={"obligations": [added]}),
    )
    review = _review_of(directory)
    final = added.model_copy(update={"coverage_status": "addressed"})
    _write_review(
        directory,
        review.model_copy(update={"obligation_map": [*review.obligation_map, final]}),
    )


def write_graph_states(root: Path) -> Path:
    """The Obligation screen's runs and the Graph tab's five runs under
    `root`. Returns `root`."""
    write_obligation_states(root)
    _graph_run(root)
    _graph_no_defect_run(root)
    _graph_no_pairs_run(root)
    _graph_one_survivor_run(root)
    _graph_added_run(root)
    return root


if __name__ == "__main__":
    import sys

    if sys.argv[2:] == ["--compare-states"]:
        write_stage_states(Path(sys.argv[1]))
        write_obligation_states(Path(sys.argv[1]))
        write_compare_states(Path(sys.argv[1]))
        sys.exit(0)

    if sys.argv[2:] == ["--report-states"]:
        write_call_states(Path(sys.argv[1]), Path(sys.argv[1]).parent / "transcripts")
        write_report_states(Path(sys.argv[1]))
    elif sys.argv[2:] == ["--stage-states"]:
        write_stage_states(Path(sys.argv[1]))
    elif sys.argv[2:3] == ["--call-states"]:
        write_call_states(Path(sys.argv[1]), Path(sys.argv[3]))
    elif sys.argv[2:] == ["--obligation-states"]:
        write_stage_states(Path(sys.argv[1]))
        write_obligation_states(Path(sys.argv[1]))
    else:
        write_screen_states(Path(sys.argv[1]))
