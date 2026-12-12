"""`acceptance runs prune` (#465): it deletes exactly the runs its flags select,
never a run in progress, and prints what it freed.

Every test builds its own runs under `tmp_path`; nothing here touches a real
`.acceptance/runs/`.
"""

from __future__ import annotations

import os
import socket
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from acceptance import cli
from acceptance.run_record import RUN_FILE, RunRecord
from acceptance.runs import Runs
from acceptance.runs_prune import human_bytes, prune

NOW = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)


def _write(root: Path, run_id: str, days_ago: float, *, status="completed", pid=None, size=100):
    directory = root / run_id
    directory.mkdir(parents=True)
    record = RunRecord(
        run_id=run_id,
        command="check",
        mode="replay",
        started_at=(NOW - timedelta(days=days_ago)).isoformat(),
        ended_at=None if status == "running" else (NOW - timedelta(days=days_ago)).isoformat(),
        status=status,
        pid=pid,
        host=socket.gethostname() if pid is not None else None,
    )
    (directory / RUN_FILE).write_text(record.model_dump_json(), encoding="utf-8")
    (directory / "calls.jsonl").write_bytes(b"x" * size)
    return directory


@pytest.fixture
def root(tmp_path):
    root = tmp_path / ".acceptance" / "runs"
    # Five finished runs, newest first: r1 (1 day old) ... r5 (40 days old).
    for i, days in enumerate((1, 3, 10, 20, 40), start=1):
        _write(root, f"r{i}", days)
    return root


def _left(root: Path) -> set[str]:
    return {p.name for p in root.iterdir() if p.is_dir()}


def test_keep_n_deletes_every_run_but_the_newest_n(root):
    result = prune(Runs(root=root), keep=2, now=NOW)
    assert _left(root) == {"r1", "r2"}
    assert sorted(r.run_id for r in result.deleted) == ["r3", "r4", "r5"]


def test_older_than_deletes_exactly_the_runs_started_before_the_cutoff(root):
    result = prune(Runs(root=root), older_than_days=15, now=NOW)
    assert _left(root) == {"r1", "r2", "r3"}
    assert sorted(r.run_id for r in result.deleted) == ["r4", "r5"]


def test_both_flags_delete_only_runs_both_select(root):
    # --keep 1 alone would take r2..r5; --older-than 15 alone r4, r5.
    prune(Runs(root=root), keep=1, older_than_days=15, now=NOW)
    assert _left(root) == {"r1", "r2", "r3"}


def test_keep_larger_than_the_history_deletes_nothing(root):
    result = prune(Runs(root=root), keep=50, now=NOW)
    assert _left(root) == {"r1", "r2", "r3", "r4", "r5"}
    assert result.deleted == [] and result.freed_bytes == 0


def test_a_run_in_progress_is_never_deleted_even_when_selected(root):
    # Stored as running, and its process (this one) is alive: in progress.
    _write(root, "live", 100, status="running", pid=os.getpid())
    # Stored as running with no process id recorded: cannot tell, so spared.
    _write(root, "unknown", 100, status="running")
    result = prune(Runs(root=root), keep=0, now=NOW)
    assert _left(root) == {"live", "unknown"}
    assert {s.run_id for s in result.spared} == {"live", "unknown"}


def test_a_run_whose_process_died_is_not_in_progress_and_can_be_pruned(root):
    # A pid that cannot belong to a live process here.
    _write(root, "dead", 100, status="running", pid=2**22 + 12345)
    prune(Runs(root=root), older_than_days=50, now=NOW)
    assert "dead" not in _left(root)


def test_a_directory_without_a_readable_run_json_is_never_touched(root):
    (root / "half-written").mkdir()
    prune(Runs(root=root), keep=0, now=NOW)
    assert _left(root) == {"half-written"}


def test_nothing_outside_the_runs_root_is_deleted(root, tmp_path):
    outside = tmp_path / "keep-me"
    outside.mkdir()
    (outside / "file").write_text("x")
    sibling = tmp_path / ".acceptance" / "cache"
    sibling.mkdir()
    prune(Runs(root=root), keep=0, now=NOW)
    assert (outside / "file").exists() and sibling.exists()


def test_freed_bytes_are_the_sizes_of_the_deleted_directories(root):
    expected = sum(
        f.stat().st_size for name in ("r4", "r5") for f in (root / name).rglob("*") if f.is_file()
    )
    result = prune(Runs(root=root), older_than_days=15, now=NOW)
    assert result.freed_bytes == expected
    assert result.remaining_runs == 3


def test_dry_run_deletes_nothing_but_reports_the_selection(root):
    result = prune(Runs(root=root), keep=3, now=NOW, dry_run=True)
    assert _left(root) == {"r1", "r2", "r3", "r4", "r5"}
    assert sorted(r.run_id for r in result.deleted) == ["r4", "r5"]
    assert result.remaining_runs == 3


def test_no_flag_is_refused_rather_than_deleting_everything(root):
    with pytest.raises(ValueError):
        prune(Runs(root=root), now=NOW)
    assert len(_left(root)) == 5


def test_the_command_prints_what_it_freed(root, monkeypatch, capsys):
    monkeypatch.chdir(root.parent.parent)
    code = cli.main(["runs", "prune", "--keep", "3"])
    out = capsys.readouterr().out
    assert code == 0
    assert "Deleted r4" in out and "Deleted r5" in out
    assert "Freed " in out and "from 2 runs." in out
    assert _left(root) == {"r1", "r2", "r3"}


def test_the_command_with_no_flag_exits_with_an_error_and_deletes_nothing(
    root, monkeypatch, capsys
):
    monkeypatch.chdir(root.parent.parent)
    assert cli.main(["runs", "prune"]) == 2
    assert "--keep" in capsys.readouterr().err
    assert len(_left(root)) == 5


def test_listing_runs_without_prune_still_works(root, monkeypatch, capsys):
    monkeypatch.chdir(root.parent.parent)
    assert cli.main(["runs", "--command", "check"]) == 0
    assert len(_left(root)) == 5


def test_the_run_list_reports_the_space_run_records_take(root):
    listing = Runs(root=root).list_runs(command="decompose")  # filters ignored
    expected = sum(f.stat().st_size for f in root.rglob("*") if f.is_file())
    assert listing.disk_bytes == expected


@pytest.mark.parametrize(
    ("count", "text"), [(0, "0 B"), (999, "999 B"), (1500, "1.5 KB"), (2_300_000, "2.3 MB")]
)
def test_sizes_print_in_decimal_units(count, text):
    assert human_bytes(count) == text
