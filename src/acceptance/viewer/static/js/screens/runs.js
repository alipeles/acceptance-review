// Screen 1: Runs. Every check and decompose run in this repository, newest first.
//
// Reads `/api/runs`, which is `acceptance.runs.Runs.list_runs()` dumped as is.
// What each cell says comes from runs-format.js; this module only lays it out.

import { getJSON } from '../api.js';
import { h } from '../dom.js';
import { legend } from '../kinds.js';
import { keepCurrent } from '../poll.js';
import { table } from '../table.js';
import { term } from '../terms.js';
import { FILTERS, applyFilter, diskSpace, filterCounts, isWatched, row } from './runs-format.js';

export const RUN_COLUMNS = [
  { key: 'started', label: 'Started', width: '104px' },
  { key: 'command', label: 'Command', width: '86px' },
  { key: 'task', label: 'Task', width: 'minmax(0, 1fr)' },
  { key: 'revisions', label: 'Revisions', width: '150px' },
  { key: 'result', label: 'Result', width: '178px' },
  { key: 'model_calls', label: 'Model calls', width: '164px' },
  { key: 'time', label: 'Wall time', term: 'wall_time', width: '80px', align: 'right' },
  { key: 'spent', label: 'Spent', term: 'spent', width: '72px', align: 'right' },
  { key: 'evidence_cost', label: 'Evidence cost', term: 'evidence_cost', width: '104px', align: 'right' },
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
      h('span', { class: `result-badge tone-${c.result.tone}`, 'data-result': true },
        term(c.result.text, c.result.text)),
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
      h('span', { class: 'cell-calls' },
        `${calls.liveText} `, term('live'), ` · ${calls.replayedText} `, term('replayed')));
  },
  time: (c) => h('span', { class: 'mono cell-num' }, c.time),
  spent: (c) => h('span', { class: 'mono cell-strong' }, c.spent),
  evidence_cost: (c) => h('span', { class: 'mono cell-muted' }, c.evidence_cost),
};

// Built for each drawing: a heading that is a term is a DOM node, never shared.
const columns = () => RUN_COLUMNS.map((column) => ({
  ...column,
  label: column.term ? term(column.term, column.label) : column.label,
  render: (entry) => RENDER[column.key](entry.cells),
}));

// The page a repository with no runs opens on (#465): three lines on how to
// make one, and nothing else, so a newcomer meets no empty table.
function firstRun(screen) {
  const command = (text) => h('code', { class: 'mono' }, text);
  screen.append(h('div', { class: 'first-run', 'data-first-run': true },
    h('h1', {}, 'No runs yet'),
    h('p', {}, 'Each time ', command('acceptance decompose'), ' or ', command('acceptance check'),
      ' runs in this repository, it is recorded here.'),
    h('p', {}, 'To break a task file into obligations, run ',
      command('acceptance decompose --task <task file>'), ' from the repository’s root.'),
    h('p', {}, 'To review a change against it, run ',
      command('acceptance check --task <task file> --base <revision> --mode record'),
      ', then reload this page.')));
}

function emptyState() {
  return h('div', { class: 'empty' }, h('p', {}, 'No run matches this filter.'));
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
  if (!entries.length && !listing.unreadable.length) {
    firstRun(screen);
    return;
  }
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
        h('p', { class: 'muted', 'data-disk': true }, diskSpace(listing),
          ' To delete old ones, run ', h('code', { class: 'mono' }, 'acceptance runs prune --keep N'), '.'),
      ),
      entries.length ? filterBar(entries, active) : null,
    ),
  );

  screen.append(
    table({
      columns: columns(),
      rows: shown.map((entry) => ({ entry, cells: row(entry, now) })),
      rowHref: (r) => `/runs/${encodeURIComponent(r.entry.run.run_id)}`,
      empty: emptyState(),
      // The fixed columns and gaps take about 1,100px, so the Task column
      // keeps at least 200px before the table scrolls sideways in its frame.
      minWidth: 1300,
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

  screen.append(legend(['live', 'replayed'], { explain: true }));
}
