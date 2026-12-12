# #510 verification, run 2

Run `147787eee3f77db0`, $0.00, on the 510 branch, same task file as run 1.

`decompose` records only what is missing, so all four calls replayed run 1's
recordings. This run therefore shows reproducibility, not a second independent
model sample: the output after the run id lines is byte-identical to run 1's
(checked with `cmp`).

No claim cites a Context sentence; unit-06, unit-07 and unit-08 are set aside
as background with the code's reason, exactly as in run 1. Since the Context
units never reach the model, a second live sample could not change that: the
exclusion is decided by the code from the parse, not by any answer.
