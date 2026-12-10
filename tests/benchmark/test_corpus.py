"""#190: the rating-stability corpus as materializable benchmark cases.

These cases are pinned to real commits in this repository rather than to
hand-built fixture trees, so the materializer's job is different from
`fixtures.py`'s: nothing is copied, and the thing that can go wrong is the
history moving underneath it.
"""

import json
import subprocess
from pathlib import Path

import pytest

from acceptance.benchmark.corpus import (
    UnresolvableRevisionError,
    build_corpus_case,
    load_corpus_meta,
    materialize_corpus_run,
    remove_corpus_worktree,
    resolve_case_revisions,
)

REPO = Path(__file__).resolve().parents[2]
CASES_DIR = REPO / "tests" / "fixtures" / "rating-regression"
CORPUS_DIR = REPO / "tests" / "fixtures" / "rating-stability"

CASE_DIRS = sorted(p for p in CASES_DIR.iterdir() if p.is_dir())


@pytest.fixture
def worktree(tmp_path):
    """Materialize into tmp_path, and always delete the checkout afterwards."""
    dest = tmp_path / "worktree"
    yield dest
    remove_corpus_worktree(REPO, dest)


def _git_out(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


def _write_case(case_dir: Path, base: str, head: str) -> None:
    case_dir.mkdir(parents=True)
    (case_dir / "case.json").write_text(
        json.dumps(
            {
                "corpus_run": case_dir.name,
                "base_revision": base,
                "head_revision": head,
                "judgement": "n/a",
                "summary": "n/a",
            }
        )
    )


def test_materializing_and_removing_a_case_registers_nothing_in_the_repository(tmp_path):
    """#446: materializing used to run `git worktree add`, which writes a
    registration into this repository's `.git/worktrees/`. The sandbox forbids
    that write, and an interrupted run left the entry behind for someone to
    prune. No registration may point into this test's directory.

    Only this test's own paths are checked, not the whole list: other sessions
    add and remove worktrees of this repository concurrently.
    """

    def registered_here() -> list[str]:
        listing = _git_out(REPO, "worktree", "list", "--porcelain")
        root = str(tmp_path.resolve())
        return [
            line
            for line in listing.splitlines()
            if line.startswith("worktree ") and str(Path(line[9:]).resolve()).startswith(root)
        ]

    dest = tmp_path / "wt0"

    run = materialize_corpus_run(CASES_DIR / "167-gate2-run3", REPO, dest)
    assert _git_out(run.worktree, "rev-parse", "HEAD") == run.head_sha
    assert registered_here() == []

    remove_corpus_worktree(REPO, dest)
    assert not dest.exists()
    assert registered_here() == []


def test_a_revision_no_ref_reaches_still_materializes(tmp_path):
    """A plain clone copies only what refs reach, so a case whose head survives
    only as an unreferenced object (a deleted branch, a stash) would fail to
    check out. The checkout borrows the source's object store, so it must not.
    Built in a scratch repository so nothing is written to this one.
    """
    source = tmp_path / "source"
    source.mkdir()
    _git_out(source, "init", "--quiet")
    for name, value in (("user.name", "t"), ("user.email", "t@example.com")):
        _git_out(source, "config", name, value)
    (source / "a.txt").write_text("base\n")
    _git_out(source, "add", "a.txt")
    _git_out(source, "commit", "--quiet", "-m", "base")
    base = _git_out(source, "rev-parse", "HEAD")
    (source / "a.txt").write_text("head\n")
    _git_out(source, "commit", "--quiet", "-am", "head")
    head = _git_out(source, "rev-parse", "HEAD")
    _git_out(source, "reset", "--quiet", "--hard", base)
    _git_out(source, "reflog", "expire", "--expire=now", "--all")
    assert _git_out(source, "branch", "--contains", base)
    assert head not in _git_out(source, "log", "--all", "--format=%H")

    case_dir = tmp_path / "cases" / "000-gate2-run1"
    _write_case(case_dir, base, head)
    run = materialize_corpus_run(case_dir, source, tmp_path / "wt0")

    assert (run.worktree / "a.txt").read_text() == "head\n"
    assert _git_out(run.worktree, "rev-parse", "HEAD") == head
    assert _git_out(run.worktree, "rev-parse", f"{base}^{{commit}}") == base


@pytest.mark.parametrize("case_dir", CASE_DIRS, ids=lambda p: p.name)
def test_every_case_names_a_revision_this_repository_still_has(case_dir):
    """The suite is pinned to real history. If a rebase ever orphans one of
    these commits, this fails by name — the case cannot quietly disappear."""
    meta = load_corpus_meta(case_dir)
    base, head = resolve_case_revisions(case_dir, REPO)
    assert base.startswith(meta.base_revision)
    assert head.startswith(meta.head_revision)


def test_a_revision_that_no_longer_resolves_fails_by_name(tmp_path):
    """The failure mode that matters: a suite pinned to history must break
    loudly when the history moves, never shrink silently."""
    case_dir = tmp_path / "999-gate2-run1"
    case_dir.mkdir()
    (case_dir / "case.json").write_text(
        json.dumps(
            {
                "corpus_run": "999-gate2-run1",
                "base_revision": "839ea47",
                "head_revision": "0" * 40,
                "judgement": "n/a",
                "summary": "n/a",
            }
        )
    )

    with pytest.raises(UnresolvableRevisionError) as excinfo:
        materialize_corpus_run(case_dir, REPO, tmp_path / "wt")

    assert "999-gate2-run1" in str(excinfo.value)


def test_the_worktree_holds_the_tree_as_it_was_not_as_it_is(worktree):
    """The reason a worktree exists at all.

    `evidence/discovery.py` scans the filesystem for `test_*.py`, not the git
    revision, so a case pointed at the live repo would discover today's tests
    against a historical diff. The check is a file this repository has now and
    did not have at the case's head revision.
    """
    case_dir = CASES_DIR / "167-gate2-run3"
    run = materialize_corpus_run(case_dir, REPO, worktree)

    assert (run.worktree / "tests" / "test_cli.py").is_file()
    # Added well after 95b880a — its presence would mean we were looking at the
    # working tree rather than the revision under review.
    assert not (run.worktree / "src" / "acceptance" / "benchmark" / "corpus.py").exists()
    assert (REPO / "src" / "acceptance" / "benchmark" / "corpus.py").is_file()


def test_the_case_carries_the_task_file_the_run_was_actually_given(worktree):
    case_dir = CASES_DIR / "167-gate2-run3"
    case = build_corpus_case(case_dir, REPO, CORPUS_DIR, worktree)

    corpus_task = (CORPUS_DIR / "167-gate2-run3" / "current-task.md").read_text()
    assert case.inputs.task_text == corpus_task
    # Read from the corpus, never copied into the case directory — a second
    # copy could drift from the evidence record.
    assert not (case_dir / "current-task.md").exists()


@pytest.mark.parametrize("case_dir", CASE_DIRS, ids=lambda p: p.name)
def test_every_case_is_traceable_to_the_judgement_it_came_from(case_dir):
    meta = load_corpus_meta(case_dir)
    judgement = CORPUS_DIR / meta.corpus_run / "judgement.md"
    assert judgement.is_file()
    assert meta.corpus_run in meta.judgement or "judgement.md" in meta.judgement


@pytest.mark.parametrize("case_dir", CASE_DIRS, ids=lambda p: p.name)
def test_every_case_names_a_corpus_run_that_exists(case_dir):
    meta = load_corpus_meta(case_dir)
    run = CORPUS_DIR / meta.corpus_run
    assert (run / "current-task.md").is_file()
    assert (run / "check-output.log").is_file()


# The both-directions property is asserted over the case SET in
# `test_rating_regression.py`, not per case. Two cases — `167-gate2-run5` and
# the `163-gate2-run1` control — are legitimately all-strong, so a per-case
# version would have forced a label the corpus does not support.


@pytest.mark.parametrize("case_dir", CASE_DIRS, ids=lambda p: p.name)
def test_every_head_revision_is_kept_alive_by_a_tag(case_dir):
    """Every corpus head was squash-merged, so none is reachable from `main`.
    The `corpus/*` tags are the only thing keeping those objects alive — delete
    one and a fresh clone loses the case entirely.

    CI found this the direct way: a working copy had the objects because it had
    the original branch, and the runner did not.
    """
    import subprocess

    meta = load_corpus_meta(case_dir)
    tag = f"corpus/{meta.corpus_run}"
    result = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", f"{tag}^{{commit}}"],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"{tag} is missing; {meta.corpus_run} will not survive a clone"
    assert result.stdout.strip().startswith(meta.head_revision)
