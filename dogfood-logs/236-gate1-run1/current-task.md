# Task

When a model call in replay mode finds no recorded transcript, the error it
raises must explain the miss without guessing at its cause. It states what the
request key covers — the prompt and messages, the model, the seed and the other
determinism controls, the response schema, and the inputs the stage was given —
so the reader can work out which of those moved.

An edited prompt is one example of such a change, not the conclusion. The
command that re-records the prompt-quality tests stays in the message, offered
as what to do once the reader has confirmed that a prompt edit is the cause. A
reader whose inputs changed, for instance because the change set under review
differed between the recording and the replay, is not directed to re-record the
recorded corpus.

## Context

Today the full error text says the most likely cause is that a prompt was
edited, and tells the reader to re-record. A miss caused by a changed change set
was once reported this way, and following the advice would have re-recorded
everything for nothing.

## Scope exclusions

- How request keys are computed does not change.
- No prompt or response schema changes.
- The short command-line form of the error, and the embedding-request error,
  are out of scope.
