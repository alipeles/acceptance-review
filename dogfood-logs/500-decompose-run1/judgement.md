# #500 and #501, decompose run 1 (data only)

Run `a9b78ae2bc8f4314`, live, $0.03. Under the 2026-12-11 rule this run is data,
not a gate: nobody confirmed the breakdown and nothing waited on it.

## The breakdown

Seven obligations. Five are the real requirements: the price table matches the
published Sonnet 5.5 and Haiku 5.5 prices, the table carries the check date, the
replay error names the stage's own model, the CLI says to re-run with
`--mode record`, and request keys do not change. Two are the scope exclusions.
None is invented and none is missing. `price-check-date-comment` overlaps
`price-table-matches-published`, which also cites claim-02, but it is a
separable check, so the split is defensible.

## Surprising

Two sentences from the `## Context` section (line 22) became claims, claim-06
and claim-07, and were folded into `price-table-matches-published`. CLAUDE.md
says Context yields no obligation. The third Context sentence, line 24, was set
aside as background, so the section is handled sentence by sentence rather than
as a whole. Here the effect was harmless, because both sentences restate what
the Task already asks, but a Context sentence describing behaviour to keep
would have become a mandate. The tool marked both units "unsure", which is the
honest answer, but it built claims from them anyway.
