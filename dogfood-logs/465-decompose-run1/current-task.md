# Task

The run viewer, `acceptance ui`, can be used by someone who has never seen the
tool.

When the repository holds no runs, the viewer shows a first-run page that says
in three lines how to produce a run, and shows no empty tables.

Every term a newcomer would not know has a one-sentence explanation reachable
from where it appears: live, replayed, spent, evidence cost, wall time, each
evidence tier, each rating and each verdict. The explanations are written once
and every screen draws on that one source.

Every table row, tab and link can be reached with the keyboard alone. Text
meets a contrast of 4.5 to 1 against its background, and no state is carried by
colour alone. An automated check confirms the contrast.

`acceptance runs prune --keep N` keeps the newest N runs and deletes the rest;
`--older-than DAYS` deletes runs that started more than that many days ago. It
deletes exactly the runs its flags select, never a run still in progress, and
prints what it freed. The Runs screen shows how much disk space run records
take. Nothing is pruned automatically.

The README gains a section on the viewer: what a run record contains, stated
plainly (the task text and the source code sent to the model), that run records
stay on the machine and that `.acceptance/` is gitignored, the commands that
feed each screen, and a screenshot of each screen. `CLAUDE.md`'s repository
layout and command list name the run record, `acceptance runs`,
`acceptance run` and `acceptance ui`.

## Context

The viewer was built for its owner, who already knows what a replayed call and
an evidence tier are. Its Runs screen today shows an empty table with a short
how-to under it when there are no runs.

## Scope exclusions
- Editing the product specification.
- Pruning anything other than run directories, such as cached recordings.
