# #369 decompose run 1 — judgement (data only, not a gate)

Run under the 2026-12-11 rule: `decompose` is data, nobody confirms the
breakdown, and the work continues whatever it says. Run id `1ba74f0949ba0f94`,
cost $0.03. The first two attempts failed with a connection error because the
sandbox blocked the provider; the third ran with the sandbox off.

## What it produced

Eight obligations from seven claims. The three that carry the task are right:
`vcs-history-failures-kept-or-labelled`, `vcs-history-reason-not-broken-test`,
and the two hermetic ones (`hermetic-no-network`,
`hermetic-original-untouched`). The two scope exclusions are faithful.

## Surprising

- `run-candidates-in-project-and-copy` and `set-aside-copy-only-failures` come
  from the first two sentences of the Task section, which describe how the
  review already behaves. This is the #212 shape (background written under
  Task is read as mandate). The authoring is partly at fault: those sentences
  belong under `## Context`. Not a new tool defect.
- `vcs-history-failures-kept-or-labelled` cites the Context line (claim-06) as
  a source. Context is supposed to yield no obligation; here it was attached as
  a second source of an obligation that already existed, which is harmless but
  worth noticing.
- `vcs-history-failures-kept-or-labelled` and
  `vcs-history-reason-not-broken-test` overlap: the second restates the
  "so a reader sees a limit of the copy" clause of the same sentence.
