# #485 Gate 2, run 1 — judgement

Run e0c5efba0a60ae93, head 254974d, $2.01. **Not clean.** Verdict INCOMPLETE:
two obligations partially supported, four unrequested changes labelled risky,
and a "needs human review" section. Stopped here for the owner.

## Weak test evidence

### `risky-label-rationale` (partially supported, 2 of 3)

- `legacy-risk-rationale-copies-disposition-rationale` — **real.** Reading a
  pre-DR-485 `DispositionedChange` sets the risk rationale to the stored
  rationale and keeps it as the disposition rationale too, so the two are
  identical. Fix: give the legacy disposition rationale its own text.
- `risk-rationale-may-be-empty-on-dispositioned-change` — **real, small.**
  Only `Finding` requires a non-empty risk rationale; `DispositionedChange` and
  `_RiskJudgment` do not. Fix: the same validator on `DispositionedChange`.
- `risk-rationale-distinctness-not-enforced` — **my wording.** "its own
  rationale, separate from the rationale for the disposition" meant a separate
  field; the tool read it as "different text". Fix the wording in
  `current-task.md` (sanctioned rewrite), not the code.
- Recommended test (enforce distinctness) follows the wording reading above.

### `risky-never-no-material-gaps` (partially supported, 3 of 5)

- `risky-change-dropped-before-finding` — **real but narrow.**
  `unrequested_finding` returns None for a change with no diff refs, so a
  risky one would never reach the verdict. Detection already drops such
  changes (comment in disposition.py), so I believe it is unreachable; not
  verified. Fix options: emit risky ones with a fallback link, or assert
  detection never yields them.
- `risky-filter-keyed-on-type-and-truthiness` — **tool defect.** The mutant
  (`finding.risky` -> `finding.risky is True`) is equivalent for a
  `bool | None` field; no test can tell them apart.

## Claims marked "needs human review" (static, already present)

- `viewer-ignores-legacy-risky-disposition` — **false; tool defect.** The
  viewer reads stored reviews through `Review.from_dict` (src/acceptance/runs.py
  line 236), so the legacy upgrade runs before report-format.js sees the data.
  The judge saw only report-format.js.
- `ground-truth-risky-defaults-and-no-legacy-upgrade` — design call:
  `GroundTruthUnrequestedChange.risky` defaults to False. Making it required
  would force every human label to state it. No legacy label remains.
- `legacy-risky-disposition-not-upgraded-when-rationale-present` — real but
  harmless: the guard in `DispositionedChange` is unnecessary. Drop it.
- `risky-label-nullable-not-yes-no` — design call: `risky` is None only on
  records written before DR-485, which never judged risk. Every new record
  carries True or False. Making it required would mean inventing a judgement
  for old records.
- `disposition-prompt-still-decides-risk` (not mutable) — real smell: the
  disposition request still carries the "Scope-expansion policy" line in its
  shared opening, though the disposition prompt no longer uses it. Moving it
  would re-record the disposition corpus again.

## Unrequested changes, all labelled risky (each blocks the verdict now)

1. `tests/requirement/region_coverage.py` counts `parsed.context` — in service,
   risky. True: it is outside the mandate and loosens an existing check (though
   to match what the parser already does).
2. Legacy read of `disposition: "risky"` — in service, risky. True and
   intended (approved in the Gate 1 plan).
3. Risky label in `acceptance classify` and `runs_compare` — separable, risky.
   True: beyond the task file, which names only the report and Report tab.
4. Severity `high` when risky and the combined recommendation — in service,
   risky. True; a consequence of removing the `RISKY` value.

**Consequence of the owner's no-dismissal rule:** an intended, approved risky
change (item 2) keeps every future Gate 2 on this task from being clean.

## Not flagged

`decision-record` came back "no plausible defect; test evidence not
obtainable" and did not block the verdict. The drafted filing about
documentation obligations demanding tests did not bite on this run.
