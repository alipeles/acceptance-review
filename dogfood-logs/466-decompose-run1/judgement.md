# #466 decompose, run 1: data for #440

The issue text of #466 (remove the per-requirement obligation path and the ten
old obligation types), run after #466 merged, at d266cf2 (PR #475). This is the
first `decompose` with the per-requirement path gone, so it runs synthesis alone.
Live: 3 calls, $0.0323. Run id 24b336104d36c6c0.

- 6 obligations from 9 claims, 4 units set aside as background. Linking merged
  nothing.
- Every Acceptance bullet is cited by an obligation, and every instruction in
  the body is covered. No invented obligation; nothing missing.
- No process-shaped obligations this time (runs 1 and 2 of #449 had several,
  such as re-recording enumeration recordings). The mandate is smaller and
  mostly deletion, which may be why.

## Possible defects, for #440 to weigh

- **Partial duplicate.** `continue-no-per-requirement-carry` and
  `continue-help-text` both cite claim-07 and claim-12. The first already says
  `--continue` "carries nothing until #443 lands"; the second is only the help
  text saying so. Defensible as two checkable things (behaviour and help text),
  but the overlap in cited claims is what linking exists to look at, and it
  merged nothing.
- **Evidence kind on a document edit.** `spec-7-3-updated` is marked
  `code_and_tests`, but its deliverable is a spec paragraph. No test can show
  it; a reader of the spec can. Whether synthesis should mark a documentation
  obligation differently is a question for the redesign.
- `remove-old-type-branches` and `obligation-type-four-values` both come from
  claim-08. That split is right: removing enum values and removing the code
  that reads them are separately checkable.
