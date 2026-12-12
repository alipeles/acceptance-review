// Runs the Graph tab's formatting (graph-format.js) outside a browser, for
// tests/test_viewer_graph_tab.py. Plain Node.
//
// argv[2]: path to graph-format.js. stdin: {"graph": RunGraph JSON, "pin": id or
// null, "open": [gap key, ...] (optional, #488), "unfold": [obligation id, ...]
// or "all" (optional, the obligations whose defects are unfolded)}.
// stdout: {"screen": screen(graph, pin, open, unfold),
//          "details": {node id: detail(graph, id, open, unfold)},
//          "url": the view's URL, "reloaded": {"open", "pin", "unfold", "hidden"} read back from it,
//          "accessed": [...field paths...]}.
//
// The graph is wrapped in a Proxy that records every field path the formatting
// reads (array positions left out), so the test can check each one exists in
// `GET /api/runs/<id>/graph`.

import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const format = await import(pathToFileURL(process.argv[2]).href);
const input = JSON.parse(readFileSync(0, 'utf8'));

const accessed = new Set();

function record(value, path) {
  if (value === null || typeof value !== 'object') return value;
  const isArray = Array.isArray(value);
  return new Proxy(value, {
    get(target, key) {
      if (typeof key !== 'string') return target[key];
      if (isArray) {
        if (!/^\d+$/.test(key)) return target[key];
        return record(target[key], path);
      }
      const child = path ? `${path}.${key}` : key;
      accessed.add(child);
      return record(target[key], child);
    },
    has(target, key) { return key in target; },
    ownKeys(target) { return Reflect.ownKeys(target); },
  });
}

const graph = record(input.graph, '');
const open = input.open ?? [];
// "all" unfolds every obligation's defects.
const asked = input.unfold === 'all' ? format.foldKeys(input.graph) : (input.unfold ?? []);
const screen = format.screen(graph, input.pin ?? null, open, asked, !!input.hidden);
const unfold = screen.unfold;
const details = {};
for (const node of screen.nodes) details[node.id] = format.detail(graph, node.id, open, unfold);
for (const gap of screen.gaps) if (gap.offer === 'about') details[gap.id] = format.detail(graph, gap.id, open, unfold);
// The URL the screen would keep for this view, and the gaps and pin a reload of
// that URL would open (#488).
const url = format.graphPath(input.graph.run_id, screen.pin, screen.open, unfold, screen.hidden);
const query = new URL(url, 'http://viewer').searchParams;
const reloaded = {
  open: format.openGaps(input.graph, query.get('open')),
  pin: query.get('pin'),
  unfold: format.unfoldKeys(input.graph, query.get('unfold')),
  hidden: format.backgroundHidden(query.get('background')),
};
process.stdout.write(JSON.stringify({ screen, details, url, reloaded, accessed: [...accessed].sort() }));
