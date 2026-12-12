# #512 decompose, run 1 (data only, not a gate)

Run a6b6ff02cbe5e73e. Four obligations, three units set aside as background.
Under the 2026-12-11 rule this run is data only: nobody confirmed the
breakdown and the work went ahead regardless.

## What looks right

- `full-suite-passes-3-10-and-3-12` and the scope exclusion
  `no-ci-matrix-or-min-version-change` are the two things the task asks for.
- The three Context sentences (Python 3.12's `sum()` change, `requires-python`,
  CI running 3.12 only) were all set aside as background, as intended.

## Surprising

- `totals-consistent-across-versions` and `recorded-totals-match-recomputed`
  are close to one requirement said twice. The second follows from the first.
  Linking did not merge them. Part of the cause is my wording: the second
  sentence of the Task ("Today, summing ... gives a slightly different last
  digit ...") describes today's behaviour and belongs in Context. It fed both
  obligations as claim-02. That is a task-file authoring fault, not clearly a
  tool defect.
- The first live attempt failed inside the sandbox with a connection error on
  every call; it ran outside the sandbox. Not a tool defect.
