# Decision Record 457 — The run viewer's stack

*Relates to issue #457 (`acceptance ui`: a local read-only server, the app
shell, and the Runs screen), under umbrella #451 (run record and run viewer).
Status: accepted and built: the server, the shell, and the Runs screen over
#456's read layer (`acceptance.runs`). Track: checker.*

---

## Context

#451 asks for a viewer over run records: five screens (Runs, one run, one
stage, one model call, one obligation), later a report tab, a live view and a
comparison. It has to keep the checker's local-only property (spec §3.1): the
viewer is optional, runs on the owner's machine, makes no outbound request, and
`check` and `decompose` must not depend on it.

## Decision

**Server: the standard library's `http.server`**, as
`ThreadingHTTPServer` in `src/acceptance/viewer/server.py`.

- Bound to `127.0.0.1`, fixed in code. There is no `--host` flag: one would
  turn a read-only local page into a network service.
- Answers GET and HEAD only; every other method gets 405. There is no write
  route, so the viewer cannot change a run, a review or a task file.
- Three kinds of path: `/api/...` is JSON from a route table in
  `viewer/api.py`; `/static/...` is a file from the package's `static/`
  directory; any other path returns `index.html`, so each screen has a URL that
  can be linked and reloaded.
- Every response carries a Content-Security-Policy of `default-src 'self'`,
  so a browser refuses any script, style, font, image or fetch from another
  host even if one slipped into the files. The scan in `tests/test_viewer.py`
  is the first line; the header is the second.
- `cli.py` imports the viewer only inside the `ui` branch of `main`. A test
  imports `acceptance.cli` in a fresh interpreter and asserts no
  `acceptance.viewer` module was loaded.

**Front end: plain HTML, CSS and JavaScript modules, no build step.** What is
in `src/acceptance/viewer/static/` is exactly what the browser runs. The repo
gains no Node toolchain, no `package.json` and no lockfile. Shared pieces are
modules: `router.js` (history-API routing), `table.js` (the table component),
`kinds.js` (the four kinds of work), `dom.js` (builds nodes; text is always set
as text, never parsed as HTML, so stored wording reaches the screen unchanged).

**The API is the read layer, dumped.** Each route in `viewer/api.py` calls
one function of `acceptance.runs.Runs` (`list_runs`, `run`, `stage`, `call`,
`obligation`) and returns its model's `model_dump(mode="json")`, unchanged.
`/api/runs` is what `acceptance runs --json` prints. `RunNotFound` becomes 404
and `RunFormatError` 422. The screens format; the API never reshapes.

**What a cell says lives in one DOM-free module per screen**
(`screens/runs-format.js` for Runs). The tests run that same module under
Node through `tests/viewer_format_harness.mjs`, which imports nothing outside
Node itself, so the repository still has no `package.json` and no build. The
harness wraps each run in a Proxy that records every field the formatting
reads, and the parity test checks each one is present in
`acceptance runs --json`. On CI (`CI` set) a missing `node` fails these tests
rather than skipping them; GitHub's Ubuntu runners ship Node.

**Results are shown exactly as stored.** The Result cell is the read layer's
`result`: a verdict's own value (`incomplete`, `no_material_gaps`), a
decompose's `18 obligations`, or a status (`failed`). It is not reworded,
title-cased or mapped to friendlier words, because any mapping is a second
place where a bounded result could turn into "passed". A `no_material_gaps`
row adds "at the achievable evidence tier" beneath it. The mockup drew results
in capitals (`INCOMPLETE`, `NO MATERIAL GAPS`); that is the one visible
departure from it, and it is the owner's call at sign-off.

**The four kinds of work differ by pattern and label, not only colour.** Live
model calls are solid blue, replayed calls diagonal hatching, sandboxed test
runs a dot grid on orange, local work fine vertical ruling on near-black. The
mockup drew sandboxed and local work as flat fills, which in greyscale leaves
three solid bars; the patterns were added so the issue's "pattern as well as
colour" holds in greyscale.

**Packaging.** `pyproject.toml` lists `static/*` and `static/**/*` as package
data for `acceptance.viewer`. A test asks setuptools' own `build_py`, configured
from `pyproject.toml`, which data files it would ship, and fails if any file
under `static/` is missing. setuptools joined the `dev` extra for that test,
since a fresh venv on Python 3.12 has none.

**Typefaces.** IBM Plex Sans 1.3.6 and IBM Plex Mono 2.5.0, from the IBM/plex
GitHub releases, are bundled as `.woff2` under `static/fonts/`, upright only, in
the three weights the screens use (400, 500, 600): six files, about 350 KB. The
SIL Open Font License 1.1 permits redistributing them inside the package with
the licence beside them, which is `static/fonts/OFL.txt`. `app.css` declares them
with `@font-face` using relative URLs, so they are served by the viewer itself
and the Content-Security-Policy's `font-src 'self'` covers them. The system sans
and monospace stacks remain as fallbacks. Nothing is fetched at run time.

## Alternatives turned down

**A React and Vite build.** A second toolchain (Node, a package manager, a
lockfile, a build step in CI, and built output either committed or built at
install time) for five screens. The screens are tables and timelines over JSON
that already has a typed shape; a component framework buys little that the
`table.js` and `kinds.js` modules do not. It would also break "what is in the
repo is what runs".

**A static single-file export per run.** `acceptance` would write one
self-contained HTML file per run. It needs no server, but there is no list of
runs (the Runs screen is the entry point), no link from one run to another,
and a file per run to keep in step with the record format: every change to the
page means regenerating or abandoning the old exports.

**A hosted or third-party tracing product** (an LLM observability service, an
OpenTelemetry back end). Two reasons. A replayed call never reaches the
provider, so a tracing hook on the provider client never sees it, and replay is
the default mode; most runs would be invisible. And such a product knows calls,
not stages: it has no idea of a stage's typed inputs and outputs, an
obligation, or an evidence tier, which is what the Stage and Obligation screens
show. It would also send run content off the machine.

**Server library: a small framework (Starlette, FastAPI, Flask, Bottle).**
Rejected for now. The server answers a fixed set of GET routes on loopback; the
standard library does that in about a hundred lines with no new dependency and
no ASGI server. FastAPI's typed responses would be the main gain, and pydantic
models can still be serialised by hand. Revisit if #463 (watching a run while
it is still going) needs server-sent events at a scale `http.server` handles
badly.

## Open

- **Screens 3 to 5.** The routes for one stage, one call and one obligation
  exist and are covered by the parity test; the screens that draw them are
  #459 to #461. Until then a step's link on the Run screen opens the shell's
  "no screen at this address" page. Screen 2, one run, is #458: it follows the
  pattern above (`screens/run-format.js` with no DOM, tested under Node by
  `tests/viewer_run_format_harness.mjs`), and groups steps under the phase
  `stages.Stage.phase` names, which the read layer passes on as
  `StageView.phase`.
