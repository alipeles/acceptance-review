// Screen 1: Runs. Every check and decompose run in this repository, newest first.
//
// Reads `/api/runs`, which is `acceptance.runs.Runs.list_runs()` dumped as is.
// What each cell says comes from runs-format.js; this module only lays it out.

import { getJSON } from '../api.js';
import { h } from '../dom.js';
import { legend } from '../kinds.js';
import { keepCurrent } from '../poll.js';
import { table } from '../table.js';
import { FILTERS, applyFilter, filterCounts, isWatched, row } from './runs-format.js';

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

const RENDER = {
  started: (c) => h('span', { class: 'cell-muted' }, c.started),
  command: (c) => h('span', { class: 'mono cell-strong' }, c.command),
  task: (c) =>
    h('span', { class: 'cell-stack' },
      h('span', { class: 'cell-title' },
        h('span', { 'data-label': true }, c.task.title),
        c.task.file ? h('span', { class: 'mono cell-file', 'data-task-file': true }, c.task.file) : null),
      h('span', { class: 'mono cell-sub' }, c.task.sub)),
  revisions: (c) => h('span', { class: 'mono cell-rev' }, c.revisions),
  result: (c) =>
    h('span', { class: 'cell-stack cell-result' },
      h('span', { class: `result-badge tone-${c.result.tone}`, 'data-result': true }, c.result.text),
      c.result.detail ? h('span', { class: 'cell-sub' }, c.result.detail) : null),
  model_calls: (c) => {
    const calls = c.model_calls;
    if (calls.missing) return h('span', { class: 'cell-sub' }, calls.text);
    return h('span', { class: 'cell-stack calls' },
      h('span', {
        class: 'calls-bar kind-replayed',
        role: 'img',
        'aria-label': `${calls.live} live calls, ${calls.replayed} replayed calls`,
      }, h('span', { class: 'kind-live', style: { width: `${calls.livePct}%` } })),
      h('span', { class: 'cell-calls' }, calls.text));
  },
  time: (c) => h('span', { class: 'mono cell-num' }, c.time),
  spent: (c) => h('span', { class: 'mono cell-strong' }, c.spent),
  evidence_cost: (c) => h('span', { class: 'mono cell-muted' }, c.evidence_cost),
};

const COLUMNS = RUN_COLUMNS.map((column) => ({
  ...column,
  render: (entry) => RENDER[column.key](entry.cells),
}));

function emptyState(filtered) {
  if (filtered) {
    return h('div', { class: 'empty' }, h('p', {}, 'No run matches this filter.'));
  }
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

function filterBar(entries, active) {
  const counts = filterCounts(entries);
  return h(
    'nav',
    { class: 'filters', 'aria-label': 'Filter runs' },
    FILTERS.map((f) =>
      h('a', {
        href: f.id === 'all' ? '/runs' : `/runs?filter=${f.id}`,
        'data-link': true,
        class: 'filter',
        'aria-current': f.id === active ? 'true' : undefined,
      }, `${f.label} ${counts[f.id]}`),
    ),
  );
}

let generation = 0;

export async function renderRuns(screen) {
  const mine = ++generation;
  const address = location.pathname + location.search;
  const read = () => getJSON('/api/runs');
  const first = draw(screen, await read());
  // While a run in the list is still going, the list is read again until
  // none is (poll.js, #463). Not awaited by the shell.
  keepCurrent({
    first,
    read,
    draw: (listing) => draw(screen, listing),
    watched: (listing) => listing.runs.some(isWatched),
    still: () => mine === generation && location.pathname + location.search === address,
  });
}

function draw(screen, listing) {
  const nodes = document.createDocumentFragment();
  build(nodes, listing);
  screen.replaceChildren(nodes);
  return listing;
}

function build(screen, listing) {
  const entries = listing.runs;
  const active = new URLSearchParams(location.search).get('filter') || 'all';
  const shown = applyFilter(entries, active);
  const now = new Date();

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
      entries.length ? filterBar(entries, active) : null,
    ),
  );

  screen.append(
    table({
      columns: COLUMNS,
      rows: shown.map((entry) => ({ entry, cells: row(entry, now) })),
      rowHref: (r) => `/runs/${encodeURIComponent(r.entry.run.run_id)}`,
      empty: emptyState(entries.length > 0),
      // The fixed columns and gaps take about 1,080px, so the Task column
      // keeps at least 200px before the table scrolls sideways in its frame.
      minWidth: 1280,
    }),
  );

  if (listing.unreadable.length) {
    screen.append(
      h('div', { class: 'notice' },
        h('p', {}, `${listing.unreadable.length} run directories could not be read:`),
        h('ul', {}, listing.unreadable.map((u) =>
          h('li', {}, h('span', { class: 'mono' }, u.run_id), ` — ${u.reason}`)))),
    );
  }

  const key = legend(['live', 'replayed'], { explain: true });
  key.append(h('span', {}, 'Evidence cost is what every answer cost when it was first '
    + 'recorded, replayed ones included.'));
  screen.append(key);
}
