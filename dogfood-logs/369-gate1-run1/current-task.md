# Task

Before it injects defects, a review runs the candidate tests twice: once in the
project and once in an unmodified copy of it. A test that passes in the project
but not in the copy is set aside. The copy leaves out the project's
version-control history, so a test that resolves an old commit passes in the
project and fails in the copy, and the report presents it as a failing test.

When the work is done, a test that fails in the copy only because the copy has
no version-control history is either run with the history it needs and kept, or
set aside with a reason that says the copy lacks version-control history, so a
reader sees a limit of the copy rather than a broken test.

Running tests must stay hermetic: no network access, and nothing a test does in
the copy may change the original project or its history.

## Context

Seen on `tests/benchmark/test_rating_regression.py::test_scoring_goes_through_the_shared_benchmark_path`,
which fails in the copy with "names revision '4d13ba1', which this repository no
longer resolves", although the revision resolves in the project.

## Scope exclusions

- Other directories the copy leaves out, such as caches and dependency trees.
- How tests that ran and failed in the project itself are reported.
