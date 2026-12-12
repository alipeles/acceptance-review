# Task

A run's cost and time totals must come out the same on every Python version the
project supports. Today, summing the per-stage cost figures gives a slightly
different last digit on Python 3.10 than on Python 3.12, so totals written into
a run record on one version do not equal the same totals recomputed on another,
and the test suite fails on Python 3.10.

When the work is done, the full test suite passes on Python 3.10 and on Python
3.12.

## Context

Python 3.12 changed `sum()` over floats to a more exact method. `pyproject.toml`
declares `requires-python = ">=3.10"`. CI runs Python 3.12 only.

## Scope exclusions

- Whether CI also tests on Python 3.10, or whether the minimum supported Python
  version is raised, is a separate decision and is not part of this task.
