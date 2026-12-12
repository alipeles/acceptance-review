"""Test discovery (M4.1, §9.1 "candidate tests").

Collects the tests relevant to a change set: every added/modified test, plus
existing (untouched) tests whose NAMES OVERLAP what the change touched — the
names a test calls (`_names_called`), every identifier it mentions
(`_names_referenced`), and the modules it imports (`_imported_module_stems`),
intersected with `_changed_symbol_names` and `_changed_module_stems` — via
Python AST, no LLM call (this is structural, like M2's diff/context
extraction). This produces the *candidate* set the later stages judge; it does
not judge test strength or relevance beyond "this test touches changed code."

**There is no call graph here, and the distinction is load-bearing.** Nothing
resolves a called name to its definition and nothing follows an edge
transitively. So this module reports *positive* name overlap and **cannot
establish that a static path is absent** — a test that reaches changed code
through a helper it never names is not found. This docstring claimed a call
graph until 2026-09-01, and the claim was believed: DR-312's resolved question 2
originally scoped the reachability prefilter against "M4.1 discovery's call
graph", and a code check caught it only just before #314 was filed.

Changed-symbol names come from `change/context.py`'s `changed_definitions` —
the same enclosing-definition extraction M2.2 uses for surrounding-code
retrieval, reused here rather than recomputed. Existing-test-file discovery
scans the repo by pytest's own naming convention (`test_*.py`/`*_test.py`),
skipping anything git ignores or `.acceptance/ignore` matches (#377), and
excluding vendored/generated directories (the same denylist as
change/context.py's caller scan — kept local here rather than imported, since
these are small, stable utilities and the two scans walk the tree for
different purposes).
"""

from __future__ import annotations

import ast
import subprocess
from enum import Enum
from pathlib import Path

import pathspec
from pydantic import Field

from acceptance.change.context import changed_definitions
from acceptance.change.diff import read_ignore_patterns
from acceptance.model_base import PersistableModel
from acceptance.review_state import ChangeSet

_EXCLUDED_DIRS = {
    ".venv",
    "venv",
    ".git",
    "__pycache__",
    "node_modules",
    "build",
    "dist",
    ".tox",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "site-packages",
    ".eggs",
}


class TestDiscoveryBudget(PersistableModel):
    __test__ = False  # not a pytest test class; matches TestEvidence's precedent

    max_files_scanned: int = 500


class DiscoveryReason(str, Enum):
    ADDED_OR_MODIFIED = "added_or_modified"
    CALLS_CHANGED_SYMBOL = "calls_changed_symbol"
    REFERENCES_CHANGED_SYMBOL = "references_changed_symbol"
    IMPORTS_CHANGED_MODULE = "imports_changed_module"
    NAME_MATCHES_SYMBOL = "name_matches_symbol"


class DiscoveredTest(PersistableModel):
    """A candidate test, why it was discovered (never zero reasons), and its
    source (so M4.2 mapping and M5 analysis judge its assertions without
    re-parsing — discovery already has the AST node in hand)."""

    test_id: str  # pytest nodeid: "path/test_x.py::test_fn" or "...::TestC::test_m"
    file: str
    reasons: list[DiscoveryReason] = Field(default_factory=list)
    source: str = ""


class TestDiscoveryResult(PersistableModel):
    __test__ = False  # not a pytest test class; matches TestEvidence's precedent

    tests: list[DiscoveredTest] = Field(default_factory=list)
    files_scanned: int = 0
    files_scanned_truncated: bool = False


class _TestItem:
    def __init__(self, node: ast.AST, name: str, class_name: str | None):
        self.node = node
        self.name = name
        self.class_name = class_name


def _test_items(module: ast.Module) -> list[_TestItem]:
    """Pytest-collectible test functions: top-level `test_*` functions, and
    `test_*` methods on a top-level `Test*` class — pytest's own default
    collection convention (`python_functions`/`python_classes`)."""
    items: list[_TestItem] = []
    for node in module.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith(
            "test_"
        ):
            items.append(_TestItem(node, node.name, None))
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            for child in node.body:
                if isinstance(
                    child, (ast.FunctionDef, ast.AsyncFunctionDef)
                ) and child.name.startswith("test_"):
                    items.append(_TestItem(child, child.name, node.name))
    return items


def _node_id(path: str, item: _TestItem) -> str:
    if item.class_name:
        return f"{path}::{item.class_name}::{item.name}"
    return f"{path}::{item.name}"


def definition_start_line(node: ast.AST) -> int:
    """The 1-based line a definition's text starts on: its first decorator, or
    its `def`/`class` line when it has none. A test's text must keep its
    decorators — `@pytest.mark.parametrize` carries the inputs it runs with
    (#509). Shared with the pair judgement's context builder (`jev_context`)."""
    return min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])


def _node_source(source: str, item: _TestItem) -> str:
    lines = source.splitlines()
    end = getattr(item.node, "end_lineno", item.node.lineno)
    return "\n".join(lines[definition_start_line(item.node) - 1 : end])


def _is_test_file(path: Path) -> bool:
    name = path.name
    return name.startswith("test_") or name.endswith("_test.py")


def _names_called(node: ast.AST) -> set[str]:
    names: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Call):
            func = child.func
            if isinstance(func, ast.Name):
                names.add(func.id)
            elif isinstance(func, ast.Attribute):
                names.add(func.attr)
    return names


def _names_referenced(node: ast.AST) -> set[str]:
    names: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Name):
            names.add(child.id)
        elif isinstance(child, ast.Attribute):
            names.add(child.attr)
    return names


def _imported_module_stems(module: ast.Module) -> set[str]:
    stems: set[str] = set()
    for node in ast.walk(module):
        if isinstance(node, ast.Import):
            for alias in node.names:
                stems.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            stems.add(node.module.split(".")[0])
    return stems


def _changed_symbol_names(repo: Path, change_set: ChangeSet) -> set[str]:
    return {defn.qualname.rsplit(".", 1)[-1] for defn in changed_definitions(repo, change_set)}


def _changed_module_stems(change_set: ChangeSet) -> set[str]:
    return {
        Path(f.path).stem
        for f in change_set.files
        if f.category == "source" and f.status != "deleted" and f.path.endswith(".py")
    }


def _added_or_modified_tests(repo: Path, change_set: ChangeSet) -> dict[str, DiscoveredTest]:
    discovered: dict[str, DiscoveredTest] = {}
    for file_change in change_set.files:
        if file_change.category != "test" or file_change.status == "deleted":
            continue
        # The change set calls every file under `tests/` a test file, which is
        # right for what changed but wrong for what pytest collects: it never
        # collects from `conftest.py` or a helper module. A fixture named
        # `test_db_url` in a conftest was offered as a test, pytest refused it,
        # and the review reported a test that never existed (#405). The same
        # file-name rule the scan of existing tests uses settles it.
        if not _is_test_file(Path(file_change.path)):
            continue
        source = _read(repo / file_change.path)
        module = _parse(source) if source is not None else None
        if module is None:
            continue
        for item in _test_items(module):
            test_id = _node_id(file_change.path, item)
            discovered[test_id] = DiscoveredTest(
                test_id=test_id,
                file=file_change.path,
                reasons=[DiscoveryReason.ADDED_OR_MODIFIED],
                source=_node_source(source, item),
            )
    return discovered


def _git_listed_files(repo: Path) -> list[str] | None:
    """Every file git would show under `repo` — tracked, plus untracked files
    git's own ignore rules (`.gitignore`, `.git/info/exclude`, the global
    excludes file) do not exclude — as paths relative to `repo`. None when
    `repo` is not inside a Git work tree, or git is unavailable."""
    try:
        output = subprocess.run(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            cwd=repo,
            check=True,
            capture_output=True,
            text=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    return [path for path in output.split("\0") if path]


def _existing_test_files(repo: Path, budget: TestDiscoveryBudget) -> tuple[list[Path], bool]:
    """Existing test files the repo has not chosen to ignore (#377).

    In a Git work tree the list comes from git itself, so a gitignored
    directory — a scratch checkout of another project, say — never supplies
    candidates. Outside Git it falls back to walking the tree. Either way the
    repo's own `.acceptance/ignore` applies, read exactly as the diff reads it,
    and so does the fixed `_EXCLUDED_DIRS` list."""
    listed = _git_listed_files(repo)
    if listed is None:
        candidates = {path.relative_to(repo).as_posix() for path in repo.rglob("*.py")}
    else:
        candidates = {path for path in listed if path.endswith(".py")}
    ignore_spec = pathspec.PathSpec.from_lines("gitignore", read_ignore_patterns(repo))
    files = sorted(
        repo / rel
        for rel in candidates
        if _is_test_file(Path(rel))
        and not (_EXCLUDED_DIRS & set(Path(rel).parts[:-1]))
        and not ignore_spec.match_file(rel)
        and (repo / rel).is_file()
    )
    return files[: budget.max_files_scanned], len(files) > budget.max_files_scanned


def discover_tests(
    repo: Path, change_set: ChangeSet, budget: TestDiscoveryBudget | None = None
) -> TestDiscoveryResult:
    """Discover the tests relevant to a change set."""
    budget = budget or TestDiscoveryBudget()

    discovered = _added_or_modified_tests(repo, change_set)
    already_covered = {f.path for f in change_set.files}

    symbol_names = _changed_symbol_names(repo, change_set)
    module_stems = _changed_module_stems(change_set)

    files, files_truncated = _existing_test_files(repo, budget)
    files_scanned = 0
    for path in files:
        rel = str(path.relative_to(repo))
        if rel in already_covered:
            continue  # added/modified tests are handled above, with their own reason
        source = _read(path)
        module = _parse(source) if source is not None else None
        if module is None:
            continue
        files_scanned += 1

        module_import_hit = bool(_imported_module_stems(module) & module_stems)
        for item in _test_items(module):
            called = _names_called(item.node) & symbol_names
            touched_only = (_names_referenced(item.node) & symbol_names) - called

            reasons = []
            if called:
                reasons.append(DiscoveryReason.CALLS_CHANGED_SYMBOL)
            if touched_only:
                reasons.append(DiscoveryReason.REFERENCES_CHANGED_SYMBOL)
            if module_import_hit:
                reasons.append(DiscoveryReason.IMPORTS_CHANGED_MODULE)
            if any(name in item.name for name in symbol_names):
                reasons.append(DiscoveryReason.NAME_MATCHES_SYMBOL)

            if reasons:
                test_id = _node_id(rel, item)
                discovered[test_id] = DiscoveredTest(
                    test_id=test_id, file=rel, reasons=reasons, source=_node_source(source, item)
                )

    return TestDiscoveryResult(
        tests=sorted(discovered.values(), key=lambda t: t.test_id),
        files_scanned=files_scanned,
        files_scanned_truncated=files_truncated,
    )


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _parse(source: str) -> ast.Module | None:
    try:
        return ast.parse(source)
    except SyntaxError:
        return None
