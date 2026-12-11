// Runs the Graph tab's formatting (graph-format.js) outside a browser, for
// tests/test_viewer_graph_tab.py. Plain Node.
//
// argv[2]: path to graph-format.js. stdin: {"graph": RunGraph JSON, "pin": id or null}.
// stdout: {"screen": screen(graph, pin), "details": {node id: detail(graph, id)},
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
const screen = format.screen(graph, input.pin ?? null);
const details = {};
for (const node of screen.nodes) details[node.id] = format.detail(graph, node.id);
process.stdout.write(JSON.stringify({ screen, details, accessed: [...accessed].sort() }));
