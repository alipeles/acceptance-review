# #488 decompose run 1: judgement

Run `9544ce229e535d42`, 2026-12-11, `acceptance decompose` on `current-task.md`
in this directory, run from the main checkout with `PYTHONPATH` pointing at the
`488-unhide-steps` worktree's `src`. Live calls, $0.0519. This is data for the
decomposition redesign's evaluation (#440, the milestone's evaluation task); M12
tasks take no gate, so nothing here blocks the work.

The task file was written from #488's Deliverable and Acceptance before either
of its two open decisions was made, and was not changed afterwards.

## Result

17 obligations from 17 claims; linking merged nothing; 2 pieces set aside as
background; none marked unsure.

## Real obligations (15)

Each matches one requirement in the task file, with nothing invented:
`gap-button-with-count`, `gap-toggle-inserts-removes-columns`,
`step-unit-classification`, `step-synthesis-and-linking`,
`step-defect-enumeration-no-column`, `step-nodes-tinted`,
`step-heading-links-stage`, `interaction-carries-through-steps`,
`step-nodes-from-graph-api`, `closed-gaps-unchanged`, `left-columns-stable`,
`gap-state-in-url`, `decompose-first-two-gaps`, `plain-svg-dom-no-external`,
`no-unrequested-changes-drawn`.

## Faithful to the task file, but the build decided otherwise (1)

`step-test-discovery-runs-judgement` asks for three columns between defects and
tests. That is what the task file says. #488 left this open ("decide on a real
check run"), and the build draws only the pair judgement (see the decision 2
comment in `graph-format.js`). A `check` of this branch against this task file
would rightly report it as not addressed. Not a tool defect: the task file
predates the decision.

## Weak, from my wording (1)

`unhide-steps` ("The owner can unhide the hidden pipeline steps") comes from the
sentence "Let the owner unhide them." under `# Task`. It restates the whole
task, and every specific obligation already covers it. The sentence was mine;
the tool turned a summary into an obligation, which is what a summary under
Task invites. Rewording would drop that sentence.

## Noise, possibly the tool's (1)

`claim-06` is the list lead-in "The steps are:", made into a claim and cited by
four obligations beside the specific claim each one rests on. It adds no
requirement and changes no obligation, so it is harmless here. I believe it is
the decomposition taking a list's introductory line as a claim; it may be worth
a look in #440, but I have not checked whether other runs show it.

## Background (2)

`unit-01` and `unit-02` describe how the Graph tab behaves today. They were
under `# Task` where CLAUDE.md says such text belongs in `## Context`, and the
tool set them aside correctly anyway.
