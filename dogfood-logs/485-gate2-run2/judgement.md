# #485 Gate 2, run 2 — judgement

Run d33703b5b1277841, head b7403e7, $2.31. **Not clean.** Verdict INCOMPLETE:
four obligations partially supported or unsupported, two unrequested changes
labelled risky, and a "needs human review" section. Stopped for the owner.

## Owner override in force

Owner decision, 2026-12-11, relayed by the coordinator:

> Gate 2: the owner overrides the four risky labels on this branch's own
> changes from run e0c5efba0a60ae93. When you re-run Gate 2, any risky label
> on those same four changes is overridden by the owner.

The four changes from run 1: the region-coverage helper counting `## Context`;
the legacy read of `disposition: "risky"`; `classify` and `runs_compare`
showing the label; severity `high` and the combined recommendation.

## Unrequested changes

1. `tests/requirement/region_coverage.py` counts `parsed.context`, labelled
   in service and risky. **Overridden by the owner** (run 1's change 1).
2. `unrequested_finding` raises instead of returning None for a change with
   no diff location, labelled in service and risky. **Not covered by the
   override**: it is new in this round. The owner asked for this path to be
   closed and I chose "raise". The label is accurate as written: it changes
   an existing failure path. Whether it should count as risky depends on
   the next point.

Both risk rationales cite the strict policy ("Under the strict
scope-expansion policy, any edit to existing behavior adjacent to the request
is risky"). This repo runs strict, and the risk prompt's strict clause
overrides the surprise test, so under strict the new meaning of risky does not
take effect. **Decision for the owner**: what strict means once risky means
"would surprise the user".

## Weak test evidence

- `disposition-two-values` (1 of 2). Real, small:
  `GroundTruthUnrequestedChange` has no legacy read, so a benchmark label
  still saying `"disposition": "risky"` fails to load. None is left in this
  repo. Fix: the same before-validator, plus a test.
- `risk-rationale-own-field` (0 of 3, no mapped test). Real: `_RiskJudgment`
  accepts `risky: true` with a blank rationale, and `DispositionedChange` then
  rejects it, which stops the whole review. The model client has no retry
  (`SchemaValidationError`, src/acceptance/llm.py line 1676). Fix: reject it
  at the call boundary, on `_RiskJudgment`, plus a test.
- `risk-threshold-surprise` (3 of 5). Real: the only recorded evidence for
  the new meaning is one archetype (a new `shipped_count` key). A test needs
  recorded replays over labelled small diffs: the tax-rate-plus-test edit,
  a test-helper tweak, a legacy read, an extra display place, a breaking
  signature change. That is the measurement DR-485 names as the condition
  for making risky block. It also depends on the strict decision above.
- `risk-label-shown-in-surfaces` (3 of 4). **False; tool defect.** The run
  comparison reads stored findings through `VerdictOutput.findings:
  list[Finding]` (src/acceptance/stage_outputs.py line 160), so the legacy
  read applies before `_unrequested` sees them. The judge saw only
  runs_compare.py.

## Claims marked "needs human review"

- Viewer ignores legacy "risky" records: **false**, same as run 1. The viewer
  reads through `Review.from_dict` (src/acceptance/runs.py line 236).
- `GroundTruthUnrequestedChange` has no risk rationale field: design. A
  human label states the label, not a model rationale. Its missing legacy
  read is the real part (above).
- `_RiskJudgment` blank rationale: real (above).

## Not flagged

`decision-record`: "no plausible defect; test evidence not obtainable". It did
not block, so there is nothing to record against the queued filing about
documentation obligations that demand tests.

## Owner's answers, 2026-12-11 (relayed by the coordinator)

- **Override extended.** "The owner's override now also covers the new risky
  label on the unrequested_finding change (raise instead of skip)." So both
  risky labels in this run are overridden.
- **Strict.** Option (a): strict lowers the bar; the "any adjacent edit is
  risky" clause is dropped. Done in the next commit.
- **Small fixes.** The legacy read on `GroundTruthUnrequestedChange` and the
  blank-rationale rejection on `_RiskJudgment` are fixed, each with a test.
- **`risk-threshold-surprise`** is recorded against the queued follow-up in
  docs/DEFERRED.md, "[2026-12-11] Decision: the risk judgement may be too
  eager…": the labelled risk examples are the measurement DR-485 names as
  the condition for making risky block. Not part of #485.
- **`risk-label-shown-in-surfaces`** and the viewer claim are a tool defect,
  added as evidence to the existing #183 draft, "The check that looks for
  existing defects in delivered code sees only the edited file".
