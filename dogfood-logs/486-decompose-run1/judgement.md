# #486 decompose run 1: judgement

Run `7f4cb0e90a95db8f`, 2026-12-11, live, $0.0440. Data only: under the rule of
2026-12-11 `decompose` is not a gate for this task and Gate 2 is suspended. The
task file was written afterwards from #486's issue text, ticket grade, after
the code was already written.

16 obligations from 13 claims, no unit set aside, nothing merged by linking.

## Accurate

Thirteen of the sixteen are the issue's deliverable, one each: the node fields,
the four obligation statuses, reading status from stored fields, the three
defect statuses, the two step outputs, accounting for every discovered test,
the three groups, the decompose case, the CLI, the HTTP route and read-only.

## Surprising

- **`no-unrequested-changes` misreads the scope exclusion.** The task file says
  "Unrequested changes are not part of the graph", meaning the graph has no
  nodes for detected unrequested changes. The obligation reads it as "the
  change does not include unrequested changes beyond the graph", a constraint on
  the diff. The sentence is ambiguous because "unrequested change" is also the
  tool's own term for a diff change no obligation asked for, so this is at least
  partly my wording. A better wording: "The graph has no nodes for unrequested
  changes."
- **`graph-in-read-layer` is a near-duplicate of `runs-graph-function`.** Both
  come from claim-01. The second adds only "one function rather than several
  entry points", which the first already says. Linking asked about no pair at
  all: its prefilter record shows all 79 pairs it considered excluded by the
  distance threshold of 0.1, so 0 merge decisions were made.
- `obligation-status-values` and `obligation-status-from-stored` split one
  sentence into two obligations. Defensible: one is about the value set, the
  other about where it comes from.

No open questions were raised.
