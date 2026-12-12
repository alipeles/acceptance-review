# Task

On the run viewer's Graph tab, each box in the "Task text" column must show the
heading its sentence sits under and what unit classification decided about it:
whether it feeds a claim or is background. A box for a sentence under a Context
heading must be visibly marked, and a claim built from such a sentence must
carry the same mark, so a reader can see a Context sentence become a claim and
then part of an obligation without clicking anything. Background sentences can
be hidden or shown.

## Context

Today each box in the Task text column shows only its line number. The heading
and the decision appear only in the side panel after a box is clicked. Each
unit saved by unit classification already records its heading, line, decision
and reason, and each claim links to its unit through `Claim.unit_id`, so the
data the screen needs is already in the graph the viewer reads.

## Scope exclusions

- No change to what unit classification decides, or to what a run saves.
- No change to how box labels are shortened, or to how the bottom panel chooses its title.
