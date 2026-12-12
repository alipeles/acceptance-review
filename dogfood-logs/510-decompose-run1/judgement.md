# #510, decompose run 1 (data only)

Run `1123a4daac5b8b31`, live, $0.02. Under the 2026-12-11 rule this run is
data, not a gate: nobody confirmed the breakdown and nothing waited on it. It
was run on the 510 branch's code, after the fix, so its own `## Context`
section also exercises the change.

## The breakdown

Six obligations from five claims. Four are the requirements: Context text never
becomes a claim, the code sets Context aside without a model call, the run
still lists those sentences as background, and everything outside Context is
decided as before. Two are the scope exclusions. None is invented and none is
missing. `context-set-aside-by-code` and `context-listed-as-background-units`
both cite claim-02, which says both things in one sentence; splitting them is
right.

`other-parts-decided-unchanged` is a fair reading of "Every other part of the
task file is decided as it is today", though its "look for" (outputs identical
to before) is only checkable over recorded runs. That is the wording, not a
tool defect.

## Surprising

Nothing. Both Context sentences (lines 12 and 13) are listed under "Units set
aside as background" with the code's reason, and no claim cites either. No unit
was marked unsure. No open question was raised.
