# Remove the per-requirement obligation path and the ten old obligation types

Child of #435 (decomposition redesign). Follows #449 (switch the pipeline over
to synthesized obligations), which moved every caller onto synthesis and left
the old per-requirement code in place but uncalled. The owner split #449 in two
on 2026-11-03: #449 switches callers over, and this issue deletes what is left.
Design doc `docs/decomposition-redesign.md` §5 step 3 and §6;
`docs/DR-437-obligation-types.md` (four obligation types replace ten);
`docs/DR-449-uncited-claims.md` (how claims that no obligation cites affect the
verdict).

Remove the per-requirement derivation: `requirement/obligations.py::decompose`,
the summary pass, and the requirement registry's role in decomposition. Remove
the `--continue` carry of obligations per requirement. #443 rebuilds carry over
claims, and until it lands `--continue` carries nothing. Remove the ten old
values from `ObligationType`, and every branch that reads them, including the
per-type failure modes in `defects/taxonomy.py`.

Edit spec §7.3 (requirement interpretation) so its "as built" paragraph
describes synthesis, and its type list is DR-437's four types with a pointer
to DR-437.

## Acceptance
- No code path produces obligations directly from requirements or lines; the
  per-requirement functions and their tests are gone, not merely uncalled.
- `ObligationType` holds exactly the four types of DR-437.
- `--continue` no longer carries obligations per requirement, and its help text
  says what it carries until #443 lands.
- Spec §7.3's "as built" paragraph describes synthesis, not per-requirement
  derivation, and lists the four types.
