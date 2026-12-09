// Screen 1: Runs. Every check and decompose run in this repository, newest first.
//
// The rows come from the read layer over run records (#456), which does not
// exist yet; until then `/api/runs` is a placeholder that always returns an
// empty list, and this screen draws its empty state. The columns below follow
// the mockup and are ready for the table component; the function that turns a
// read-layer run into cells is written with #456, against that layer's
// structure, rather than guessed here.

import { getJSON } from '../api.js';
import { h } from '../dom.js';
import { legend } from '../kinds.js';
import { table } from '../table.js';

export const RUN_COLUMNS = [
  { key: 'started', label: 'Started', width: '104px' },
  { key: 'command', label: 'Command', width: '86px' },
  { key: 'task', label: 'Task', width: 'minmax(0, 1fr)' },
  { key: 'revisions', label: 'Revisions', width: '150px' },
  { key: 'result', label: 'Result', width: '178px' },
  { key: 'model_calls', label: 'Model calls', width: '164px' },
  { key: 'time', label: 'Time', width: '64px', align: 'right' },
  { key: 'spent', label: 'Spent', width: '72px', align: 'right' },
  { key: 'evidence_cost', label: 'Evidence cost', width: '96px', align: 'right' },
];

function emptyState() {
  return h(
    'div',
    { class: 'empty' },
    h('h2', {}, 'No runs yet'),
    h('p', {}, 'Every check and decompose run in this repository is listed here. '
      + 'Run one from the repository’s root to see it.'),
    h('p', {}, 'Break a task file into obligations:'),
    h('pre', {}, 'acceptance decompose --task current-task.md'),
    h('p', {}, 'Or review a change against it, calling the model where no recording exists:'),
    h('pre', {}, 'acceptance check --task current-task.md --base <revision> --mode record'),
    h('p', { class: 'muted' }, 'Then reload this page.'),
  );
}

export async function renderRuns(screen) {
  const data = await getJSON('/api/runs');
  const runs = Array.isArray(data.runs) ? data.runs : [];

  screen.append(
    h(
      'div',
      { class: 'screen-head' },
      h(
        'div',
        { class: 'screen-title' },
        h('h1', {}, 'Runs'),
        h('p', {}, 'Every check and decompose run in this repository, newest first.'),
      ),
    ),
  );

  if (runs.length) {
    // Not reachable while /api/runs is the placeholder. Kept honest rather
    // than drawing cells from a run structure that has not been defined.
    screen.append(h('p', { class: 'notice' },
      `${runs.length} runs found. The run list is drawn once the read layer over run records exists.`));
    return;
  }

  screen.append(table({ columns: RUN_COLUMNS, rows: [], empty: emptyState(), minWidth: 1100 }));
  const key = legend(['live', 'replayed'], { explain: true });
  key.append(h('span', {}, 'Evidence cost is what every answer cost when it was first '
    + 'recorded, replayed ones included.'));
  screen.append(key);
}
