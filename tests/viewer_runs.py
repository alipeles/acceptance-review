"""Run directories for the Runs screen's states (#457).

The committed fixtures under `tests/fixtures/run-records/runs/` hold a
completed check and an older-layout failed run. The mockup also asks for a
completed decompose, a failed run that names its step, a fully replayed run
with a bounded positive verdict, and a run with no figures. These are written
through `RunRecord` itself, so they are run records the read layer accepts,
not hand-shaped JSON.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from acceptance.run_record import RunError, RunRecord
from acceptance.usage import RunTotals

FIXTURE_RUNS = Path(__file__).resolve().parent / "fixtures" / "run-records" / "runs"

_CONFIG = {"mode": "record", "model": "anthropic/claude-sonnet-5-5"}


def _write(root: Path, record: RunRecord) -> None:
    directory = root / record.run_id
    directory.mkdir(parents=True)
    (directory / "run.json").write_text(record.model_dump_json(indent=2) + "\n")
    (directory / "calls.jsonl").write_text("")


def screen_states() -> list[RunRecord]:
    return [
        RunRecord(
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
            totals=RunTotals(
                calls=1727,
                provider_calls=1724,
                replayed_calls=3,
                run_spend_usd=1.8038,
                evidence_cost_usd=1.8619,
            ),
        ),
        RunRecord(
            run_id="71b7cce4f5e19e64",
            command="decompose",
            task_path="current-task.md",
            mode="record",
            run_config=_CONFIG,
            started_at="2026-12-09T11:48:00+00:00",
            ended_at="2026-12-09T11:48:34.600000+00:00",
            status="completed",
            outcome={"obligation_count": 18},
            totals=RunTotals(
                calls=3,
                provider_calls=2,
                replayed_calls=1,
                run_spend_usd=0.043,
                evidence_cost_usd=0.0581,
            ),
        ),
        RunRecord(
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
            totals=RunTotals(
                calls=17,
                provider_calls=12,
                replayed_calls=5,
                run_spend_usd=0.0912,
                evidence_cost_usd=0.121,
            ),
        ),
        RunRecord(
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
            totals=RunTotals(
                calls=66,
                provider_calls=0,
                replayed_calls=66,
                run_spend_usd=0.0,
                evidence_cost_usd=0.3918,
            ),
        ),
    ]


def write_screen_states(root: Path, *, with_fixtures: bool = True) -> Path:
    """Every state the Runs screen draws, under `root`. Returns `root`."""
    root.mkdir(parents=True, exist_ok=True)
    for record in screen_states():
        _write(root, record)
    if with_fixtures:
        for child in FIXTURE_RUNS.iterdir():
            shutil.copytree(child, root / child.name)
    return root


if __name__ == "__main__":
    import sys

    write_screen_states(Path(sys.argv[1]))
