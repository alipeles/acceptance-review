# Switch the pipeline over to synthesized obligations and remove the per-requirement path

Child of #435 (decomposition redesign). Follows #437, which builds synthesis and records its obligations in `Review.synthesized_obligations` beside the per-requirement ones. Design doc `docs/decomposition-redesign.md` section 5 steps 3 and 8, section 6; `docs/DR-437-obligation-types.md`.

Mapping, defect enumeration, coverage, recommendations and the verdict run over synthesized obligations. The per-requirement derivation (`requirement/obligations.py::decompose`, the summary pass, the requirement registry's role in decomposition) is removed, along with the ten old obligation types. Linking stays as the residual de-duplication of section 5 step 8, over synthesized obligations, labelled by claim instead of by requirement.

What reads the per-requirement output today and has to be rebuilt or retired: the requirement map (the verdict's mandate-coverage bound, the report's coverage block, the `decompose` output), the `--continue` carry of obligations per requirement (retired here; #443 rebuilds carry over claims), `cli.py::run_classify`, `benchmark/decomposition.py::decompose_case`, and the open questions decomposition raised (none are raised until #439).

Defect enumeration asks about its four general failure modes for a `requested_behavior` obligation and does not enumerate the other three types. This changes enumeration's requests, so its recordings re-record here.

Archetype ground-truth labels carry the old types. Map the mechanical ones (every behaviour type to `requested_behavior`); for the rest, give the owner one document with each label's evidence, a plain-English explanation and a recommended label, and change none until the owner decides.

## Acceptance
- `run_review`, the `decompose` command, `classify` and the benchmark all obtain obligations from synthesis; no code path produces obligations directly from requirements or lines. The test pinning the CLI and the benchmark to `run_review` also pins that both go through synthesis.
- `ObligationType` holds exactly the four types of DR-437.
- Mandate coverage is measured over claims: a claim no obligation cites is reported. Whether an uncited claim bounds the verdict is decided here and raised as a decision, since many uncited claims are legitimate asides.
- The owner has decided every archetype label that did not map mechanically, from a document as described above.
- Spec §7.3's "as built" paragraph describes synthesis, not per-requirement derivation.
