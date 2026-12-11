# Task

Whether an unrequested change is risky becomes its own yes/no judgement,
recorded beside the change's disposition rather than as one of its values. The
disposition says only whether the change serves the mandate: `in_service` or
`separable`. Either kind of change can also be labelled risky, and a risky label
always comes with its own rationale, separate from the rationale for the
disposition.

The disposition step judges the two questions separately. A change whose
disposition is settled without a model call still has its risk judged.

A review in which any unrequested change is labelled risky never reports
`no_material_gaps`. It reports one of the verdicts that already exist; no new
verdict value is introduced. A review with no risky change reaches the same
verdict it would have reached before.

The text report and the run viewer's Report tab show the risky label next to the
disposition of each unrequested change.

A decision record explains the change and which verdict a risky change produces,
and why, replacing the part of the earlier decision that unrequested changes
never affect the verdict.

## Context

Today each unrequested change gets exactly one disposition, `in_service`,
`separable` or `risky`, and unrequested changes are advisory: they never move
the verdict. A change that silently raised a tax rate and edited a test to match
was flagged risky and the review still came out `no_material_gaps`.

## Scope exclusions
- Judging whether requested changes are risky.
- A way for the user to dismiss a risky label.
