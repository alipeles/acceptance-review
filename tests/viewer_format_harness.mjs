// Runs the Runs screen's cell formatting (runs-format.js) outside a browser,
// for tests/test_viewer_runs_screen.py. No dependencies: plain Node.
//
// argv[2]: path to runs-format.js. stdin: {"listing": RunList JSON, "now": ISO}.
// stdout: {"rows": [...], "counts": {...}, "accessed": [...field paths...]}.
//
// Each entry is wrapped in a Proxy that records every field path the
// formatting reads, so the test can check each one exists in
// `acceptance runs --json`.

import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const format = await import(pathToFileURL(process.argv[2]).href);
const input = JSON.parse(readFileSync(0, 'utf8'));
const accessed = new Set();

function record(value, path) {
  if (value === null || typeof value !== 'object') return value;
  return new Proxy(value, {
    get(target, key) {
      if (typeof key !== 'string') return target[key];
      const child = path ? `${path}.${key}` : key;
      accessed.add(child);
      return record(target[key], child);
    },
  });
}

const entries = input.listing.runs;
const now = new Date(input.now);
const rows = entries.map((entry) => format.row(record(entry, ''), now));
const counts = format.filterCounts(entries);
const filtered = {};
for (const f of format.FILTERS) {
  filtered[f.id] = format.applyFilter(entries, f.id).map((e) => e.run.run_id);
}
process.stdout.write(JSON.stringify({ rows, counts, filtered, accessed: [...accessed].sort() }));
