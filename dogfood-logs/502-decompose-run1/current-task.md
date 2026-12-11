# Task

`acceptance runs --task <text>` also finds runs by their label. The text matches
the label as a case-insensitive substring, as well as the task file's path or
digest as it does today. For example, `acceptance runs --task coupon` finds the
runs whose label mentions coupon codes.

## Context

Each run now carries a short label saying what its task is. `acceptance runs
--task` matches only the task file's path or its digest, so the labels cannot be
searched.

## Scope exclusions

- No change to how labels are written.
