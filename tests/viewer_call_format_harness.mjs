// Runs a screen's formatting module outside a browser, for
// tests/test_viewer_call_screen.py and test_viewer_obligation_screen.py. Plain Node.
//
// argv[2]: path to a format module (call-format.js, obligation-format.js). argv[3],
// optional: the function to run, `screen` unless named. stdin: its input as JSON.
// stdout: {"screen": {...}, "accessed": [...field paths...]}.
//
// The detail is wrapped in a Proxy that records every field path the
// formatting reads (array positions as numbers), so the test can check each
// one exists in `acceptance run <id> --call <n> --json`.

import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const format = await import(pathToFileURL(process.argv[2]).href);
const detail = JSON.parse(readFileSync(0, 'utf8'));

const accessed = new Set();

function record(value, path) {
  if (value === null || typeof value !== 'object') return value;
  const isArray = Array.isArray(value);
  return new Proxy(value, {
    get(target, key) {
      if (typeof key !== 'string') return target[key];
      if (isArray && !/^\d+$/.test(key)) return target[key];
      const child = path ? `${path}.${key}` : key;
      accessed.add(child);
      return record(target[key], child);
    },
    has(target, key) { return key in target; },
    ownKeys(target) { return Reflect.ownKeys(target); },
  });
}

const screen = format[process.argv[3] || 'screen'](record(detail, ''));
process.stdout.write(JSON.stringify({ screen, accessed: [...accessed].sort() }));
