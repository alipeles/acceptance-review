# Task

Text under a task file's `## Context` heading must never become a claim. Its
sentences, including those under a sub-heading inside Context, are set aside as
background by the code that reads the task file, without asking the model to
decide them, and a run still lists them among the units set aside as background.

Every other part of the task file is decided as it is today.

## Context

A recent decompose run turned two Context sentences into claims after the model
marked them "unsure", and both were folded into an obligation. A third Context
sentence in the same run was set aside correctly.

## Scope exclusions

- Text under headings other than `## Context`, including `## Background`.
- How a sentence under `# Task` that describes today's behaviour is decided.
