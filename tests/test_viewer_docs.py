"""The README and CLAUDE.md say what a newcomer needs about run records and
the viewer (#465)."""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def _read(name: str) -> str:
    """Read when a test runs, not at collection: a partial copy of the tree
    (tests/test_suite_shape_without_root_task_file.py) collects this module."""
    return (REPO / name).read_text(encoding="utf-8")


SCREENS = (
    "first-run",
    "runs",
    "pipeline",
    "report",
    "graph",
    "stage",
    "call",
    "obligation",
    "compare",
    "terms",
)


def _section(text: str, heading: str) -> str:
    start = text.index(heading)
    following = re.search(r"^## ", text[start + len(heading) :], flags=re.MULTILINE)
    return text[start : start + len(heading) + following.start()] if following else text[start:]


def test_the_readme_says_what_a_run_record_holds_and_that_it_stays_local():
    section = _section(_read("README.md"), "## Run records and the run viewer")
    assert "text of your task file" in section
    assert "source" in section and "sent to the model" in section
    assert "stay on your machine" in section
    assert ".acceptance/runs/" in section and ".acceptance/cache/" in section
    assert "gitignore" in section


def test_the_readme_shows_each_screen_and_the_commands_that_feed_it():
    section = _section(_read("README.md"), "## Run records and the run viewer")
    for command in ("acceptance runs", "acceptance run <run id>", "acceptance ui", "runs prune"):
        assert command in section
    for screen in SCREENS:
        image = REPO / "docs" / "viewer" / f"{screen}.jpg"
        assert f"](docs/viewer/{screen}.jpg)" in section, screen
        assert image.is_file(), screen
        # Small enough that the repository does not grow by a megabyte a screen.
        assert image.stat().st_size < 150_000, screen


def test_claude_md_names_the_run_record_and_its_commands():
    for phrase in (
        "run record",
        "acceptance runs",
        "acceptance run <run id>",
        "acceptance ui",
        "runs prune",
    ):
        assert phrase in _read("CLAUDE.md"), phrase
