# #492 decompose run 1: judgement

Data only. #492 is an M12 task (run record and run viewer), so it takes neither
gate; this run was made under the 2026-12-11 rule that `decompose` runs on every
task's text as data.

- Run id: `17f4e5980dcdcd56`, live (record mode), from the main checkout with
  `PYTHONPATH` pointing at the `492-run-labels` worktree's `src`, so the run used
  the branch's code, including the new label step.
- Cost: $0.0367 over 4 live calls. The label call was 715 prompt tokens and 20
  output tokens on `anthropic/claude-haiku-5-5`, $0.0001.
- Label written to `run.json`: **"Stored run labels with fallback display"**.

## The obligation breakdown

11 obligations from 12 claims, none merged. I would defend all eleven: each is a
real requirement of #492's Deliverable or Acceptance, and none is invented. No
requirement of the issue is missing.

One point worth noting, not a defect I would file: `label-from-task-file-only`
was built from a sentence under `## Context` ("so the label has to come from the
task file rather than from an issue tracker"). Context is meant to yield no
obligation, but the claims stage reads every block by design (#436, the heading
is a hint, not the decision), and the sentence does state a real constraint (the
local-only rule, spec §3.1). The other Context sentence, describing today's
behaviour, was correctly set aside as background.

No open questions were raised.
