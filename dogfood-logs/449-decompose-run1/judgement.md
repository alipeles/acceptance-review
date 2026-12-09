# #449 decompose, run 1: data for #440

M11 task, so not a gate. `decompose` ran on #449's issue body as filed, using
`main` at 3150432, before the switch-over. Synthesis ran beside the old
per-requirement path.

- **Synthesis:** 20 obligations from 15 claims, with 3 units set aside as
  background. Every claim is cited.
- **Per-requirement path:** 0 obligations. The issue body has no `# Task`
  heading, so the old parse found no requirements. That is the failure the
  claims path exists to avoid.

Observations for #440:
- `re-record-enumeration-recordings` is about the work process, not the
  software. It is the same kind of obligation as `re-record-once` at #432.
- The `owner-…` and `no-label-change-…` obligations are also about process:
  getting a person's decision. Synthesis typed one of them `scope_exclusion`,
  which is defensible.
- `rebuild-or-retire-requirement-map-consumers`, `retire-continue-obligation-carry`,
  `rebuild-classify-and-benchmark-decompose-case` and
  `no-decomposition-open-questions` all cite claim-07. One claim that lists
  several things was correctly split into several obligations.
