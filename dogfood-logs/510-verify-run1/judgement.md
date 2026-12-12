# #510 verification, run 1

Run `5f3727bfca88adff`, live, $0.03, on the 510 branch. Input is #500's task
file, copied unchanged from `dogfood-logs/500-decompose-run1/`, where run
`a9b78ae2bc8f4314` turned two Context sentences on line 22 into claim-06 and
claim-07 and folded them into `price-table-matches-published`.

## Result

No claim cites a Context sentence. All three Context sentences (unit-06 and
unit-07 on line 22, unit-08 on line 24) are listed under "Units set aside as
background" with the code's reason ("Under the task file's Context section,
which is background and never a requirement."). They were not offered to the
model: the unit-classification request was a fresh live call, not a replay of
#500's recording, because those units are no longer in it.

`price-table-matches-published` now cites only claim-01 and claim-02. The other
six obligations are the same requirements #500's run found.

Claim numbers jump from claim-05 to claim-09 because a claim takes its unit's
number and units 06 to 08 are Context. That is by design.

## Surprising, not related to #510

Synthesis returned one unusable answer: it listed claim-01 as uncited while an
obligation cites it. The code already handles it (the citation stands). #500's
run did not show this, so it is model variation on a different claim set, not
caused by this change.
