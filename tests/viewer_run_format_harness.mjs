// Runs the Run screen's formatting (run-format.js) outside a browser, for
// tests/test_viewer_run_screen.py. No dependencies: plain Node.
//
// argv[2]: path to run-format.js. stdin: {"view": RunView JSON} or {"axis": seconds}.
// stdout: {"screen": {...}, "accessed": [...field paths...], "explain": "...",
//          "untimed_why": "..."} or {"axis": {...}}.
//
// The view is wrapped in a Proxy that records every field path the formatting
// reads (array positions as numbers), so the test can check each one exists
// in `acceptance run <id> --json`.

import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const format = await import(pathToFileURL(process.argv[2]).href);
const input = JSON.parse(readFileSync(0, 'utf8'));

if (input.axis !== undefined) {
  process.stdout.write(JSON.stringify({ axis: format.axis(input.axis) }));
  process.exit(0);
}

const accessed = new Set();

function record(value, path) {
  if (value === null || typeof value !== 'object') return value;
  const isArray = Array.isArray(value);
  return new Proxy(value, {
    get(target, key) {
      if (typeof key !== 'string') return target[key];
      // An array's methods and length are not fields; its positions are.
      if (isArray && !/^\d+$/.test(key)) return target[key];
      const child = path ? `${path}.${key}` : key;
      accessed.add(child);
      return record(target[key], child);
    },
  });
}

const screen = format.screen(record(input.view, ''));
process.stdout.write(JSON.stringify({
  screen,
  grouped: screen.timeline.timed ? format.grouped(screen.timeline.rows) : null,
  accessed: [...accessed].sort(),
  explain: format.EXPLAIN,
  untimed_why: format.UNTIMED_WHY,
}));
