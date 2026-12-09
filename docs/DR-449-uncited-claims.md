# DR-449: when an uncited claim bounds the verdict

Issue #449 (switch the pipeline over to synthesized obligations). Decided by the
owner, 2026-11-03.

## Question

Since #449 a review's obligations come from synthesis, which builds them from
the mandate's claims (#436, #437). Mandate coverage is therefore measured over
claims: a claim no obligation cites is reported. Should such a claim also bound
the verdict, the way a requirement that produced nothing judgeable did (#214)?

Many uncited claims are legitimate: an aside, a reference, a sentence restating
how things are today that the claims stage did not set aside as background. A
rule that bounded on every one would cap almost every review. A rule that
bounded on none would let a synthesis that silently drops a requirement score
better, which is the failure #214 was written to stop.

## Decision

Synthesis accounts for every claim. Its answer lists each claim it cites in no
obligation under `uncited`, with a one-sentence reason (`UncitedClaim`).

- A claim cited by an obligation in the final set, after linking, is judged.
- A claim cited by none, with a reason: **taken at face value**, disclosed in
  the report and the `decompose` output, and not counted against coverage.
  This is the claim-level form of #214's rule for a requirement declined with
  a reason. Whether the reason is right is decomposition quality, measured by
  #440, and is not re-judged inside the verdict.
- A claim cited by none and given no reason: the review cannot speak to it and
  nothing says why. `MandateCoverage.uncited_claims` names it, and it caps a
  `no_material_gaps` verdict at `unable_to_determine`, as #214's unjudged
  requirements did. A verdict that is already non-positive keeps its verdict
  and gains the disclosure.

A schema cannot force the answer to mention every claim, so the third case can
occur, and the code checks for it rather than trusting the answer.

Units the claims stage set aside as background are counted and disclosed
(`MandateCoverage.background_units`) and never bound the verdict: that stage
gave a reason for each.

## Alternatives rejected

- **Report only, never bound.** Simplest, but a synthesis that drops a
  requirement would then make a review look no worse, which #214 exists to
  prevent.
- **Every uncited claim bounds.** Strict, but every aside in a mandate would cap
  the review until #438 (pruning to the acceptance standard) lands.

## Consequences

- `_Synthesis` gains an `uncited` list, so synthesis's recordings re-record.
- `MandateCoverage` changes from requirement fields (`total_requirements`,
  `declined_requirements`, `unjudged_requirements`, `unread_source_blocks`) to
  claim fields (`total_claims`, `declined_claims`, `uncited_claims`,
  `background_units`). A review stored before #449 no longer parses; the prior-
  review scan already skips such a review (`rerun.py::find_prior_review`), so
  the next run is a full one rather than a crash.
- The report's mandate-coverage block lists each uncited claim, its line and
  its reason, or "(none given)".
