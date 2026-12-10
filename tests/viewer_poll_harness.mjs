// Drives the viewer's polling loop (poll.js) with the Run screen's own
// formatting (run-format.js), outside a browser, for
// tests/test_viewer_live_run.py. No dependencies: plain Node.
//
// argv[2]: path to poll.js; argv[3]: path to run-format.js.
// stdin: {"views": [RunView, ...], "leave_after": n | null}. The first view
// is what the screen first drew; each later one is what the next read of the
// route returns. With `leave_after`, the reader moves to another screen
// after that many reads.
// stdout: {"result": "ended" | "left", "reads": n, "draws": [screen, ...]}.

import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const poll = await import(pathToFileURL(process.argv[2]).href);
const format = await import(pathToFileURL(process.argv[3]).href);
const input = JSON.parse(readFileSync(0, 'utf8'));

const later = input.views.slice(1);
let reads = 0;
const draws = [];

const result = await poll.keepCurrent({
  first: format.screen(input.views[0]),
  read: async () => {
    if (reads >= later.length) throw new Error('read past the last view');
    const view = later[reads];
    reads += 1;
    return view;
  },
  draw: (view) => {
    const drawn = format.screen(view);
    draws.push(drawn);
    return drawn;
  },
  watched: (drawn) => drawn.watched,
  still: () => input.leave_after === null || input.leave_after === undefined
    || reads < input.leave_after,
  wait: () => Promise.resolve(),
});

process.stdout.write(JSON.stringify({ result, reads, draws }));
