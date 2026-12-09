# #449 decompose, run 2: data for #440

The same mandate as run 1, run on branch `449-switch-over` after the switch.
`decompose` now builds claims, synthesizes and links, and synthesis lists any
claim it leaves uncited, with a reason (DR-449).

- 18 obligations from 15 claims, with 3 units set aside as background. Linking
  merged nothing.
- Every claim is cited, so the uncited list is empty. The mandate has no aside
  that survived the claims stage.
- The synthesized set moved between runs (20 obligations in run 1, 18 here)
  although the mandate did not change. The synthesis request changed, because
  `uncited` was added, so this is a new sample rather than a replay. Run 2
  bundles what run 1 split (claim-07's consumers, and the removal of the ten
  old types folded into the removal of the per-requirement path). That is a
  difference of shape, not a lost requirement: every Acceptance bullet is
  still cited.
- The run is still process-heavy (`rerecord-enumeration-recordings`,
  `owner-label-decision-document`), as run 1 was.
