"""Where a running viewer can be found, so `check` and `decompose` can say (#463).

`acceptance ui` writes `.acceptance/ui.json` when it starts listening and
removes it when it stops: its address, its process id and the machine it runs
on. `check` and `decompose` read the file before they start, and when the
viewer it names is still running they print the address of their own run on
stderr. Nothing is sent to the viewer and nothing waits on it: reading one
small file is the whole cost, and a missing, stale or unreadable file means
nothing is printed.

The module sits outside `acceptance.viewer` so that `check` and `decompose`
never import the viewer (#457).
"""

from __future__ import annotations

import json
import os
import socket
from pathlib import Path

from acceptance.runs import process_alive

ADDRESS_FILE = Path(".acceptance") / "ui.json"


def write_address(url: str, repo: Path | None = None) -> Path:
    """Record that this process serves the viewer at `url`."""
    path = (repo or Path.cwd()) / ADDRESS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    staging = path.with_name(path.name + ".tmp")
    staging.write_text(
        json.dumps({"url": url, "pid": os.getpid(), "host": socket.gethostname()}) + "\n",
        encoding="utf-8",
    )
    os.replace(staging, path)
    return path


def remove_address(repo: Path | None = None) -> None:
    """Remove the address file, if this process wrote it."""
    path = (repo or Path.cwd()) / ADDRESS_FILE
    try:
        written = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if isinstance(written, dict) and written.get("pid") == os.getpid():
        path.unlink(missing_ok=True)


def running_viewer(repo: Path | None = None) -> str | None:
    """The address of the viewer serving `repo`, or None when none is running.

    A file left by a viewer whose process has gone is ignored.
    """
    path = (repo or Path.cwd()) / ADDRESS_FILE
    try:
        written = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(written, dict):
        return None
    url, pid, host = written.get("url"), written.get("pid"), written.get("host")
    if not isinstance(url, str) or not isinstance(pid, int):
        return None
    if process_alive(pid, host if isinstance(host, str) else None) is not True:
        return None
    return url.rstrip("/")


def run_address(run_id: str, repo: Path | None = None) -> str | None:
    """Where run `run_id` can be watched, when a viewer is running; else None."""
    base = running_viewer(repo)
    return f"{base}/runs/{run_id}" if base is not None else None
