# #502 decompose run 1 — judgement

Run as data only (2026-12-11 rule: Gate 1 is data, Gate 2 suspended). Live run
`4d4200ec7c92c227`, from the main checkout with PYTHONPATH pointing at the
502-runs-search-label worktree's `src`. No `revisions.txt`: decompose takes no
revisions.

## Breakdown

Four obligations, all accurate, none invented, none missing:

- `task-filter-matches-label` — the core behaviour.
- `label-match-case-insensitive-substring` — the qualifier, kept as its own
  obligation rather than folded into the first. Reasonable.
- `task-path-digest-matching-preserved` — correctly derived from "as it does
  today" under Task.
- `no-change-to-label-writing` — the scope exclusion, satisfied by absence.

Both Context sentences were set aside as background, with sound reasons. No open
questions were raised, which fits a small, fully specified task.

## Surprises

None. The `run labelling` step itself shows up in the footer on Haiku, as #492
intended.
