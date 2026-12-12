// Screen 2: one run, the pipeline. Every step in the order it ran, on one time
// axis, with its time, calls, tokens and spend.
//
// Reads `/api/runs/<id>`, which is `acceptance.runs.Runs.run(id)` dumped as is
// (`acceptance run <id> --json`). What each figure says comes from
// run-format.js; this module only lays it out.

import { getJSON } from '../api.js';
import { h } from '../dom.js';
import { kind, legend } from '../kinds.js';
import { keepCurrent } from '../poll.js';
import { tabBar } from '../tabs.js';
import { EXPLAIN, grouped, screen as format } from './run-format.js';
import { marked } from '../terms.js';

// Step number, step, given → produced, timeline, wall time, calls, tokens, spend.
const COLUMNS = '26px 236px 260px minmax(200px, 1fr) 104px 110px 146px 108px';
const UNTIMED_COLUMNS = '26px minmax(220px, 1fr) 140px 130px 170px 120px';

function totalsGrid(totals) {
  return h(
    'div',
    { class: 'run-totals' },
    totals.map((t) =>
      h('div', { class: 'run-total', 'data-total': t.key },
        h('span', { class: 'run-total-label' }, marked(t.label)),
        h('span', { class: 'mono run-total-value' }, t.value),
        h('span', { class: 'run-total-sub' }, t.sub))),
  );
}

function outcome(result) {
  return h(
    'div',
    { class: `run-outcome tone-${result.tone}` },
    h('span', { class: 'run-outcome-text', 'data-result': true }, marked(result.text)),
    result.detail ? h('span', { class: 'run-outcome-detail' }, result.detail) : null,
    result.rationale ? h('span', { class: 'run-outcome-detail' }, result.rationale) : null,
  );
}

export function head(header) {
  return h(
    'section',
    { class: 'run-head' },
    h(
      'div',
      { class: 'run-head-top' },
      h(
        'div',
        { class: 'run-head-title' },
        h('div', { class: 'run-crumb' },
          h('a', { href: '/runs', 'data-link': true }, 'Runs'), ` / ${header.crumb}`),
        h('h1', {},
          h('span', { 'data-label': true }, header.title),
          header.taskFile
            ? h('span', { class: 'mono run-task-file', 'data-task-file': true }, header.taskFile)
            : null),
        h('div', { class: 'mono run-meta' },
          header.meta.map((m) => h('span', {}, m.text,
            m.link ? h('a', { href: m.link.href, 'data-link': true }, m.link.text) : null))),
        header.obligations
          ? h('a', { href: header.obligations.href, 'data-link': true, class: 'run-obligations-link' },
            header.obligations.text)
          : null,
      ),
      outcome(header.result),
    ),
    totalsGrid(header.totals),
  );
}

function stoppedNotice(error) {
  return h(
    'div',
    { class: 'notice run-stopped', role: 'alert' },
    h('strong', {}, `${error.where}.`),
    ' ',
    h('span', { class: 'mono' }, error.error),
  );
}

function axisHead(ax) {
  return h(
    'span',
    { class: 'mono run-axis', 'aria-hidden': 'true' },
    ax.ticks.map((t) => h('span', { style: { left: `${t.pct}%` } }, t.label)),
    h('span', { class: 'run-axis-end' }, ax.end),
  );
}

function barCell(row) {
  if (!row.bar) return h('span', { class: 'run-track' });
  const label = row.current
    ? `${kind(row.work).label}, running for ${row.wall} so far`
    : `${kind(row.work).label}, ${row.wall} on the clock`;
  return h(
    'span',
    { class: 'run-track', role: 'img', 'aria-label': label },
    h('span', {
      class: `run-bar kind-${row.work}`,
      'data-open': row.current ? true : undefined,
      style: { left: `${row.bar.left}%`, width: `${row.bar.width}%` },
    }),
  );
}

function stack(main, sub, mainClass = 'mono') {
  return h('span', { class: 'cell-stack align-end' },
    h('span', { class: mainClass }, main),
    sub ? h('span', { class: 'cell-sub' }, sub) : null);
}

function stageRow(row) {
  const classes = ['table-row', 'run-row'];
  if (row.skipped) classes.push('is-skipped');
  if (row.failed) classes.push('is-failed');
  if (row.current) classes.push('is-current');
  if (row.upcoming) classes.push('is-upcoming');
  // A step still to come has nothing to open, so it is not a link.
  return h(
    row.href ? 'a' : 'div',
    {
      class: classes.join(' '),
      role: 'row',
      href: row.href || undefined,
      'data-link': row.href ? true : undefined,
      'data-stage': row.name,
      'data-state': row.current ? 'running' : row.upcoming ? 'upcoming' : undefined,
      'data-calls-so-far': row.current ? String(row.callsSoFar) : undefined,
      style: { gridTemplateColumns: COLUMNS },
    },
    h('span', { class: 'mono cell-sub' }, String(row.n)),
    h('span', { class: 'cell-stack' },
      h('span', { class: 'cell-title' }, row.name),
      h('span', { class: 'cell-sub' }, row.failed ? `${row.kind} · ${row.status}` : row.kind)),
    h('span', { class: row.skipped ? 'run-io muted' : 'run-io' }, row.io),
    barCell(row),
    stack(row.wall, row.wallSub),
    h('span', { class: 'align-right run-calls' }, row.calls),
    h('span', { class: 'mono align-right run-tokens' }, row.tokens),
    stack(row.spent, row.spentSub, 'mono cell-strong'),
  );
}

function timedTable(timeline) {
  const headRow = h(
    'div',
    { class: 'table-row table-head run-head-row', role: 'row', style: { gridTemplateColumns: COLUMNS } },
    h('span', {}, '#'),
    h('span', {}, 'Step'),
    h('span', {}, 'Given → produced'),
    axisHead(timeline.axis),
    h('span', { class: 'align-right' }, marked('Wall time')),
    h('span', { class: 'align-right' }, 'Calls'),
    h('span', { class: 'align-right' }, 'Tokens in / out'),
    h('span', { class: 'align-right' }, marked('Spent')),
  );
  const body = grouped(timeline.rows).map((item) =>
    item.group ? h('div', { class: 'run-phase', role: 'row', tabindex: '0' }, item.group) : stageRow(item));
  return h('div', { class: 'table-frame' },
    h('div', { role: 'table', style: { minWidth: '1260px' } }, headRow, body));
}

function untimedTable(timeline) {
  const headRow = h(
    'div',
    { class: 'table-row table-head run-head-row', role: 'row', style: { gridTemplateColumns: UNTIMED_COLUMNS } },
    h('span', {}, '#'),
    h('span', {}, 'Stage'),
    h('span', { class: 'align-right' }, 'Calls'),
    h('span', { class: 'align-right' }, 'Call time'),
    h('span', { class: 'align-right' }, 'Tokens in / out'),
    h('span', { class: 'align-right' }, marked('Spent')),
  );
  const body = timeline.rows.length
    ? timeline.rows.map((row) => h(
      'div',
      { class: 'table-row run-row', role: 'row', style: { gridTemplateColumns: UNTIMED_COLUMNS } },
      h('span', { class: 'mono cell-sub' }, String(row.n)),
      h('span', { class: 'cell-title' }, row.name),
      h('span', { class: 'align-right run-calls' }, row.calls),
      h('span', { class: 'mono align-right' }, row.callTime),
      h('span', { class: 'mono align-right run-tokens' }, row.tokens),
      stack(row.spent, row.spentSub, 'mono cell-strong'),
    ))
    : [h('div', { class: 'table-empty' }, 'This run recorded no model call.')];
  return h('div', { class: 'table-frame' },
    h('div', { role: 'table', style: { minWidth: '820px' } }, headRow, body));
}

let generation = 0;

export async function renderRun(screen, params) {
  const mine = ++generation;
  const path = location.pathname;
  const read = () => getJSON(`/api/runs/${encodeURIComponent(params.id)}`);
  const first = draw(screen, await read());
  // A run still going is read again until it ends (poll.js, #463). Not
  // awaited by the shell, so the screen is drawn at once.
  keepCurrent({
    first,
    read,
    draw: (view) => draw(screen, view),
    watched: (drawn) => drawn.watched,
    still: () => mine === generation && location.pathname === path,
  });
}

function draw(screen, view) {
  const nodes = document.createDocumentFragment();
  const drawn = format(view);
  build(nodes, drawn, view);
  screen.replaceChildren(nodes);
  return drawn;
}

function build(screen, { header, timeline }, view) {
  document.title = `${header.running ? 'running · ' : ''}${header.crumb} · acceptance`;

  screen.append(head(header));
  // The way into the Compare screen (#464), for every run.
  screen.lastChild.querySelector('.run-head-title').append(h('a', {
    href: `/runs/${encodeURIComponent(view.summary.run.run_id)}/compare`, 'data-link': true, class: 'run-compare-link',
  }, 'Compare with another run →'));
  screen.lastChild.append(tabBar(view.summary.run, 'pipeline'));
  if (header.error) screen.append(stoppedNotice(header.error));

  if (timeline.timed) {
    screen.append(legend(['live', 'replayed', 'sandboxed', 'local']));
    screen.append(timedTable(timeline));
    screen.append(h('p', { class: 'run-explain' }, EXPLAIN));
  } else {
    screen.append(h('div', { class: 'notice', 'data-untimed': true }, timeline.why));
    screen.append(untimedTable(timeline));
  }
}
