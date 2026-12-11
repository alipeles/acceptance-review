# Task

Whether an unrequested change is risky becomes its own yes/no judgement,
recorded beside the change's disposition rather than as one of its values. The
disposition says only whether the change serves the mandate: `in_service` or
`separable`. Either kind of change can also be labelled risky, and a risky label
always comes with a rationale recorded in a field of its own, apart from the
field that holds the disposition's rationale.

The disposition step judges the two questions separately. A change whose
disposition is settled without a model call still has its risk judged.

A change is risky only when it carries a level of risk that would surprise the
user who asked for the task, and that they should know about before merging,
not merely because it carries some risk. Silently changing a tax rate and
editing a test to match is risky. Ordinary, visible, low-consequence edits are
not: a tweak to a test helper, a backward-compatible read of old data, showing
an existing label in one more place.

The risky label is advisory, like the disposition: a review reaches the same
verdict whether or not any unrequested change is labelled risky.

The text report, the run viewer's Report tab, `acceptance classify` and the run
comparison show the risky label next to the disposition of each unrequested
change.

A decision record explains the change: why risk is separate from the
disposition, what risky means, why the label does not move the verdict for
now, and the condition under which it would.

## Context

Today each unrequested change gets exactly one disposition, `in_service`,
`separable` or `risky`, and unrequested changes are advisory: they never move
the verdict. A change that silently raised a tax rate and edited a test to match
was flagged risky, and the test edit beside it was never judged for risk at all.

## Scope exclusions
- Judging whether requested changes are risky.
- A way for the user to dismiss a risky label.
