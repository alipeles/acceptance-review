# #485 Gate 2, run 3 — judgement

Run 345972f62789aea1, head 27b740f, $1.42. **Not clean by the gate's
definition.** Verdict INCOMPLETE: two obligations partially supported, two
with no mapped test, two unrequested changes labelled risky, and one claim
marked "needs human review". By my triage every item is now either overridden
by the owner, tracked as owner-approved follow-up, or attributed to a tool
defect. None is a defect in this delivery that I would fix. Stopped for the
owner.

## Owner overrides in force (2026-12-11, relayed by the coordinator)

> Gate 2: the owner overrides the four risky labels on this branch's own
> changes from run e0c5efba0a60ae93. When you re-run Gate 2, any risky label
> on those same four changes is overridden by the owner.

> The owner's override now also covers the new risky label on the
> unrequested_finding change (raise instead of skip).

## Unrequested changes

1. `unrequested_finding` raises instead of skipping: in service, risky.
   **Overridden** (the second decision above).
2. The region-coverage helper counts `## Context`: in service, **no longer
   risky**. The new risk prompt stopped flagging it, as the owner's meaning
   intends.
3. Severity `high` and "Scrutinize before merging" for a risky change: in
   service, risky. **Overridden** (run 1's change 4). Its rationale also
   asks whether severity feeds the verdict. It does not: `derive_verdict`
   does not read severity for unrequested changes, and
   `tests/test_verdict.py::test_a_risky_unrequested_change_leaves_a_positive_verdict_unchanged`
   pins that, using a risky finding with severity `high`.

## Weak test evidence

- `risk-threshold-surprise` (3 of 5). **Owner-approved follow-up.** The
  recommendation asks for a labelled corpus of recorded risk judgements. That
  is the measurement DR-485 names as the condition for making risky block,
  queued in docs/DEFERRED.md as "[2026-12-11] Decision: the risk judgement
  may be too eager…". This run's version of the recommendation adds specific
  cases worth folding into that entry: an optional parameter with a default,
  a new name added to `__all__`, a dependency bump the task itself needs, and
  a docstring edit, paired with real breaking changes as controls.
- `risk-label-shown-in-surfaces` (3 of 4). **Tool defect**, as in run 2: the
  run comparison reads findings through `VerdictOutput.findings:
  list[Finding]`, so the legacy read applies. This is evidence for the
  existing #183 draft, "The check that looks for existing defects in
  delivered code sees only the edited file".

## Obligations with no mapped test

- `disposition-two-values` and `risk-label-either-disposition` went from
  "partially supported" and "strongly supported" in run 2 to "no plausible
  defect; no mapped test" here. The tests are unchanged and still in the
  suite: `tests/test_review_state.py::test_the_disposition_no_longer_offers_risky`,
  `tests/test_llm.py::test_the_schema_sent_to_the_provider_has_no_ref_indirection`,
  and the `tests/coverage/test_disposition.py` risky-label tests. **Tool
  defect**: the mapping lost tests between a run and its continuation with
  no change to those tests. New draft below.

## Claim marked "needs human review"

- The viewer ignores old "risky" records: **false**, the same claim as runs 1
  and 2. The viewer reads through `Review.from_dict` (src/acceptance/runs.py
  line 236). Evidence for the same #183 draft.

## Set-aside candidate tests

Ten `tests/test_viewer_report_tab.py` tests were set aside as
`network_blocked`. They start the viewer on 127.0.0.1, and the execution
sandbox blocks loopback. No conclusion rests on them. The same ten appear in
runs 1 and 2, and I missed them in those judgements. **Tool limitation**:
draft below.

## Not flagged

`decision-record`: "no plausible defect; test evidence not obtainable". It did
not block the verdict, as in runs 1 and 2.

## Drafted filings (not filed)

1. Under the test discovery and mapping umbrella #182: "A continued check run
   drops test mappings that the run before it had". Evidence: this run versus
   d33703b5b1277841, `disposition-two-values` and
   `risk-label-either-disposition`, with the same tests.
2. Under the evidence-judgement umbrella #183: "The execution sandbox blocks
   loopback, so tests that start a local server are set aside". Evidence:
   ten `tests/test_viewer_report_tab.py` tests, `ACCEPTANCE_NETWORK_BLOCKED:
   connecting to ('127.0.0.1', …)`, in all three runs. I have not checked
   whether the backlog already has it.
