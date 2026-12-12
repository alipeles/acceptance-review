"""`acceptance runs prune`: delete old run directories on request (#465).

Run records grow with every `check` and `decompose`, and nothing deletes them
automatically. This module chooses which runs a person's flags select, and
deletes exactly those:

- `keep`: every run but the newest `keep`, ordered by when each started;
- `older_than_days`: every run that started more than that many days ago.

Given both, a run is deleted only when both select it, so adding a flag can
only make the selection smaller. A run still in progress is never deleted,
whatever the flags say: one stored as running is spared unless its process
is known to have ended (`runs.run_status`). A directory with no readable
`run.json` is never touched either, because neither its age nor its state can
be told; it may be a run that has only just begun writing.

Only directories directly under the runs root are deleted, and only ones the
read layer itself would accept as a run id, so a selection can never reach
outside `.acceptance/runs/`.
"""

from __future__ import annotations

import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

from acceptance.runs import Runs, directory_bytes, read_run, run_status


class PrunedRun(BaseModel):
    run_id: str
    started_at: str
    bytes: int


class SparedRun(BaseModel):
    """A run the flags selected but that was left alone, and why."""

    run_id: str
    reason: str


class PruneResult(BaseModel):
    deleted: list[PrunedRun] = Field(default_factory=list)
    spared: list[SparedRun] = Field(default_factory=list)
    freed_bytes: int = 0
    # Run directories left after pruning, and the bytes they take.
    remaining_runs: int = 0
    remaining_bytes: int = 0
    dry_run: bool = False


def _started(text: str) -> datetime | None:
    try:
        when = datetime.fromisoformat(text)
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def prune(
    runs: Runs,
    *,
    keep: int | None = None,
    older_than_days: float | None = None,
    now: datetime | None = None,
    dry_run: bool = False,
) -> PruneResult:
    """Delete the runs `keep` and `older_than_days` select; see the module doc.

    At least one of the two must be given: pruning with no flag would delete
    everything, which is never what a bare command should do.
    """
    if keep is None and older_than_days is None:
        raise ValueError("give --keep N, --older-than DAYS, or both")
    if keep is not None and keep < 0:
        raise ValueError("--keep must be 0 or more")
    if older_than_days is not None and older_than_days < 0:
        raise ValueError("--older-than must be 0 or more")
    now = now or datetime.now(timezone.utc)
    result = PruneResult(dry_run=dry_run)
    root = runs.root
    if not root.is_dir():
        return result

    readable = []
    for child in sorted(root.iterdir()):
        if not child.is_dir() or child.is_symlink():
            continue
        try:
            record = read_run(child)
        except (OSError, ValueError, ValidationError):
            continue  # never touched: its age and state cannot be told
        try:
            runs.directory(child.name)  # the read layer's own id check
        except LookupError:
            continue
        readable.append((child, record))

    # Newest first, as `acceptance runs` lists them.
    readable.sort(key=lambda pair: (pair[1].started_at, pair[1].run_id), reverse=True)
    cutoff = now - timedelta(days=older_than_days) if older_than_days is not None else None

    for position, (directory, record) in enumerate(readable):
        selected = True
        if keep is not None and position < keep:
            selected = False
        if cutoff is not None:
            started = _started(record.started_at)
            if started is None or started >= cutoff:
                selected = False
        if not selected:
            continue
        status, _alive = run_status(record)
        if status == "running":
            result.spared.append(SparedRun(run_id=directory.name, reason="still in progress"))
            continue
        size = directory_bytes(directory)
        if not dry_run:
            shutil.rmtree(directory)
        result.deleted.append(
            PrunedRun(run_id=directory.name, started_at=record.started_at, bytes=size)
        )
        result.freed_bytes += size

    gone = {run.run_id for run in result.deleted}
    for child in root.iterdir():
        if child.is_dir() and child.name not in gone:
            result.remaining_runs += 1
            result.remaining_bytes += directory_bytes(child)
    return result


def human_bytes(count: int) -> str:
    """`1.4 MB`, `812 KB`, `0 B`: decimal units, as disk tools print them."""
    value = float(count)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1000 or unit == "GB":
            return f"{int(value)} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1000
    raise AssertionError("unreachable")


def render(result: PruneResult, root: Path) -> str:
    verb = "Would delete" if result.dry_run else "Deleted"
    lines = []
    for run in result.deleted:
        lines.append(f"{verb} {run.run_id}  ({human_bytes(run.bytes)}, started {run.started_at})")
    for run in result.spared:
        lines.append(f"Kept {run.run_id}: {run.reason}")
    count = len(result.deleted)
    noun = "run" if count == 1 else "runs"
    if result.dry_run:
        lines.append(f"Would free {human_bytes(result.freed_bytes)} from {count} {noun}.")
    else:
        lines.append(f"Freed {human_bytes(result.freed_bytes)} from {count} {noun}.")
    lines.append(
        f"{root} now holds {result.remaining_runs} run directories, "
        f"{human_bytes(result.remaining_bytes)}."
    )
    return "\n".join(lines)
