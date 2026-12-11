# #487 decompose run 1: judgement

Run as data only, under the M11/M12 rule in CLAUDE.md (no gates for M12
tasks). Live run `e111dc2ad0f9aad4`, made from the main checkout with
`PYTHONPATH` pointed at the `487-graph-tab` worktree's `src`. The task file was
written from #487's body and its comment (the three grouped test nodes), at
ticket grade, before reading this output.

## The breakdown

21 obligations from 21 claims, one per claim, no merges, no open questions, no
unit set aside as background. Every obligation traces to a sentence of the task
file, and none is invented. Nothing in the task file is missing.

- 17 `requested_behavior` obligations, one per sentence of the Task section.
  The grain is fine (hover, pin and the panel link are three obligations, which
  matches how the sentences were written) but not wrong.
- 2 `constraint` obligations (plain SVG and DOM; a DOM-free formatting module
  tested under Node), both `code_only`, which is right.
- 2 `scope_exclusion` obligations.

## One misreading, caused by my wording

`no-unrequested-changes` reads the scope exclusion "Unrequested changes." as
"the change makes no changes beyond those requested". I meant "the graph does
not draw unrequested changes", which is what #487's "Not in scope" says. The
bare two-word bullet supports both readings, so this is weak wording in the
task file, not a tool defect. Rewording it to "Drawing unrequested changes on
the graph." would remove the ambiguity. Not rewritten, because this run is data
and is not iterated.

## Tool defects

None found in this run.
