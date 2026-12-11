# Task
Each `check` and `decompose` run gets a short label of a few words saying what
its task is, for example "Coupon codes with a capped discount". One small model
call over the parsed Task section writes it. The call is schema-constrained,
recorded and replayable like every other model call, appears in the run's
record of model calls, and uses a cheap model.

The label is stored in the run's record (`run.json`). The list of runs and the
header of a run's page show the label, with the task file name beside it in
smaller type. A run written before this change has no stored label: it shows
the first sentence of its Task section, shortened, or the file name when there
is no Task section. That fallback is computed when the run is read; nothing is
written into old runs. If the label call fails, the run still completes and
shows the fallback. The label can be read from `acceptance runs` as well as
from the viewer.

## Constraints
- The label never enters review state, the stored review or the rendered
  report, which stay byte-identical across reruns.

## Scope exclusions
- No change to the task-file format, such as a `# Task: <title>` heading.

## Context
Every run in the list of runs, and every run page header, currently reads
"task.md" plus a run id, so twenty runs over five different tasks look the
same. The checker reads only the task file, so the label has to come from the
task file rather than from an issue tracker.
