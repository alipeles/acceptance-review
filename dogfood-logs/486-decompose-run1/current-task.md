# Task

Add one read-layer function, `Runs.graph(run_id)`, that returns one run's whole graph as a typed model: task text, claims, obligations, defects and tests as nodes, and the links between them as edges.

Each node has an id, a kind, a short content-based label, the full text, and where it applies a status. An obligation's status is one of supported, weak evidence, not addressed, or needs a person or undecided, read from its stored coverage status, evidence class and required evidence and never recomputed. A defect's status is caught, survives or not judged.

Between task text and claims, the result carries each piece of task text's decision and reason. Between claims and obligations, it carries the draft obligations synthesis wrote, the obligations after linking, and which drafts were merged into which.

The result accounts for every test that test discovery found. A test that catches no defect is placed in exactly one of three groups: found and judged but catching no defect; set aside, with its stored reason; or never judged against any defect, with its cause.

A `decompose` run returns task text, claims and obligations only, with no statuses.

The same model is available as `acceptance run <id> --graph --json` and as `GET /api/runs/<id>/graph`.

## Constraints

- Reading a graph writes nothing: the run record, the stored review and the rendered report are unchanged.

## Scope exclusions

- Unrequested changes are not part of the graph.
- No drawing of the graph.
