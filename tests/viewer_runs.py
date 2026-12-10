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
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from acceptance.llm import SERVED_FROM_PROVIDER, SERVED_FROM_RECORDING
from acceptance.run_record import RunError, RunRecord
from acceptance.runs import StageLine
from acceptance.stage_outputs import StageOutputFile
from acceptance.stages import STAGE_BY_NAME, output_file
from acceptance.usage import summarize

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


def _split(total: float, n: int, index: int) -> float | int:
    if isinstance(total, int):
        share, rest = divmod(total, n)
        return share + (rest if index == 0 else 0)
    return total / n


def _call_lines(step: Step) -> list[dict[str, Any]]:
    lines = []
    for group in step.calls:
        label = group.label or STAGE_BY_NAME[step.name].calls[0]
        recorded = group.recorded if group.recorded is not None else group.seconds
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
            lines.append(line)
    return lines


def _stage_line(step: Step, started: datetime, calls: list[dict[str, Any]]) -> StageLine:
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
            "output": None,
            "reads": [],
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
    for step in run.steps:
        step_calls = _call_lines(step)
        calls += step_calls
        lines.append(_stage_line(step, started, step_calls).model_dump_json())
    record = record.model_copy(update={"totals": summarize(calls).totals()})
    (directory / "run.json").write_text(record.model_dump_json(indent=2) + "\n")
    (directory / "calls.jsonl").write_text("".join(json.dumps(c) + "\n" for c in calls))
    (directory / "stages.jsonl").write_text("".join(line + "\n" for line in lines))
    if run.rationale is not None:
        _write_verdict(directory, record.outcome["verdict"], run.rationale)


def _write_verdict(directory: Path, verdict: str, rationale: str) -> None:
    """The verdict step's output, from the committed check's, with this verdict."""
    source = FIXTURE_RUNS / "20261209-fixture-check" / output_file("verdict")
    saved = json.loads(source.read_text())
    saved["output"]["completion"].update(verdict=verdict, rationale=rationale)
    StageOutputFile.model_validate(saved).parsed()  # still a valid verdict output
    path = directory / output_file("verdict")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(saved) + "\n")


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
            Step("prior run lookup", 0.45, 0.47, produced=1),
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
                calls=[Calls(8, True, prompt=64159, completion=14446, cost=0.285, seconds=218.0)],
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
                    ),
                    Calls(35, True, prompt=216621, completion=10885, cost=0.4499, seconds=159.0),
                ],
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


if __name__ == "__main__":
    import sys

    write_screen_states(Path(sys.argv[1]))
