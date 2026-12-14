# acceptance-review

Independent **acceptance review** for software written with AI coding agents.

Coding agents interpret a task, implement it, write tests, and report that they
are done. That creates a circular assurance problem: the system that did the
work also produces much of the evidence that the work was done. This tool is an
**independent check** — given what you asked for and what changed, it asks
whether the implementation and tests actually demonstrate that the requested
behavior was delivered, and what evidence is still missing before you accept
the change.

It is intended to confirm both:

1. that the agent did **what it was told to do**, and
2. that the agent’s claims about what it did are **backed by evidence** — not
   merely asserted in a completion summary.

Stage 1 ships a **Local Completion Checker** plus a **validation benchmark**,
driven from local artifacts only (task file + Git revisions + source/tests). No
GitHub App, hosted service, or CI access is required for that mode. A later
stage adds repository-native acceptance review (GitHub first) on the same
engine.

This is an early personal project: useful today as a local checker and a place
to measure the reviewer’s own accuracy, and designed so others can try it as it
matures.

## Install

Requires Python 3.10+ and Git.

```bash
pip install -e ".[dev]"
pytest -q
```

CLI entrypoint: `acceptance`.

```bash
acceptance check --task path/to/task.md --base <rev> [--head <rev>]
acceptance recommendation --criterion <id>
acceptance decompose --task path/to/task.md
acceptance diff --base <rev> [--head <rev>]
acceptance classify --task path/to/task.md --base <rev> [--head <rev>]
acceptance runs                        # every recorded run; see below
acceptance run <run id>                # one recorded run
acceptance ui                          # the local run viewer
```

## Run records and the run viewer

Every `acceptance check` and `acceptance decompose` writes a **run record**: a
directory under `.acceptance/runs/<run id>/` saying what was run, every model
call it made, what each step produced, how long it took and what it cost.

**What a run record holds.** Run records, and the recordings of model calls in
`.acceptance/cache/`, contain the **text of your task file** and the **source
code and diffs that were sent to the model**, as well as the model's answers.
Treat them like the code itself.

**They stay on your machine.** Nothing in a run record is uploaded anywhere;
the viewer reads them from disk and serves them only to `127.0.0.1`. In this
repository `.acceptance/runs/` and `.acceptance/cache/` are gitignored. In your
own repository, add both to your `.gitignore` so they are never committed:

```gitignore
.acceptance/runs/
.acceptance/cache/
```

### Commands

```bash
acceptance runs                        # every run, newest first
acceptance runs --command check        # filter by command, --outcome, or --task
acceptance run <run id>                # one run: its steps, time and cost
acceptance run <run id> --stage <step> # one step: what it read, produced and called
acceptance run <run id> --call <n>     # one model call, with its recording
acceptance run <run id> --obligation   # the run's obligations; add an id to follow one
acceptance run <run id> --graph        # the run as a graph, task text to tests
acceptance run <run id> --compare      # runs to compare with; add an id to compare
acceptance ui                          # the viewer, at http://127.0.0.1:8765/
acceptance runs prune --keep 20        # delete all but the newest 20 runs
acceptance runs prune --older-than 30  # delete runs that started over 30 days ago
```

Add `--json` to `runs` or `run` for the same structure the viewer reads.
`prune` never deletes a run still in progress, prints what it freed, and with
`--dry-run` deletes nothing. Given both flags, a run is deleted only when both
select it. Nothing is ever pruned automatically.

### The viewer

`acceptance ui` opens a local, read-only page over the run records. Every term
it uses (live, replayed, spent, evidence cost, wall time, each evidence tier,
rating and verdict) is explained where it appears, and on its Terms screen.
Each screen below is fed by the command in its caption.

**First run.** With no runs yet, the viewer says how to make one.

![The first-run page](docs/viewer/first-run.jpg)

**Runs** — `acceptance runs`. Every run, newest first, and the space run
records take.

![The Runs screen](docs/viewer/runs.jpg)

**A run's Pipeline tab** — `acceptance run <run id>`. Each step, how long it
took, and what it spent.

![The Pipeline tab](docs/viewer/pipeline.jpg)

**A run's Report tab** — `acceptance check`'s report: the verdict, each
obligation's rating and tier.

![The Report tab](docs/viewer/report.jpg)

**A run's Graph tab** — `acceptance run <run id> --graph`. Task text,
obligations, defects and tests, and the links between them.

![The Graph tab](docs/viewer/graph.jpg)

**A step** — `acceptance run <run id> --stage <step>`.

![The Stage screen](docs/viewer/stage.jpg)

**A model call** — `acceptance run <run id> --call <n>`.

![The Call screen](docs/viewer/call.jpg)

**An obligation** — `acceptance run <run id> --obligation <id>`. Where it comes
from in the task, the ways it could be broken, and why it got its rating.

![The Obligation screen](docs/viewer/obligation.jpg)

**Comparing two runs** — `acceptance run <run id> --compare <other id>`.

![The Compare screen](docs/viewer/compare.jpg)

**Terms** — what every word on the screens means.

![The Terms screen](docs/viewer/terms.jpg)

The screenshots show the made-up runs the viewer's tests are built from
(`tests/viewer_runs.py`), not a real review.

## Repository layout

| Path | Contents |
|------|----------|
| `src/acceptance/` | Checker, evidence analysis, report, benchmark harness |
| `docs/` | Product spec (source of truth) and Decision Records |
| `tests/` | Unit tests, fixtures, and archetype cases |
| `.github/workflows/` | CI (lint + tests) and benchmark report stub |

## How the work is tracked

- **Milestones** (M0, M-B0, M1 … M9) group the work, and carry the sequencing
  and dependencies between them.
- **Issues** are individual tasks (Inputs / Deliverable / Acceptance).
- **Labels**: `track:checker` vs `track:benchmark`, `human-gate`, `decision`.

The GitHub backlog is the plan — there is no separate planning document, and
task detail lives in the issue rather than in a file. Resolved design decisions
are written up as Decision Records in `docs/DR-<issue>-<slug>.md`. See
`docs/AI-Assisted-Software-Development-Review-Spec.md` for the full product
definition.

## Disclaimer

This software is early and experimental. An acceptance review is **not** a proof
of correctness, a substitute for human judgment, CI, security review, or your
own testing.

Findings are judgments — often assisted by language models — that can be wrong,
incomplete, or overly confident. Treat positive results as *no material gaps
found at the achievable evidence tier*, not as certification that the change is
safe to ship. Use at your own risk.

## License

Proprietary, all rights reserved. See [LICENSE](LICENSE).
