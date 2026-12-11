# Task

Defect enumeration lists the realistic ways each requested behaviour could
break, so that later steps can ask whether the tests would catch each one. It
must list those defects whether or not the delivered code appears to have them:
a correct implementation with tests that only check a value comes back must
still get defects for its obligations, so that the weak tests are measured. An
empty defect set remains a valid answer only for an obligation that no
realistic change to the code could break, and its reason must say why in those
terms.

The enumeration stage still never sees a test, and it still does not invent
defects: each defect must be a plausible mistake for the code under review.

## Context

Today the enumeration prompt asks only for defects that are plausible given the
code shown, and says a criterion satisfied by construction earns no defect. On
small, correct code the model therefore lists nothing, and every obligation is
rated as having no plausible defect however weak its tests are.

## Scope exclusions

- Tests that the review sets aside are still judged; that is not changed here.
