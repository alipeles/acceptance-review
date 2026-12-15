// Screen 3: one step of a run. What it was given and by which step, what it
// produced, and the model calls it made.
//
// Reads `/api/runs/<id>/stages/<name>`, which is `acceptance.runs.Runs.stage`
// dumped as is (`acceptance run <id> --stage <name> --json`). What each part
// says comes from stage-format.js; this module only lays it out. No call's
// recording is fetched here: a call row links to the call's own screen.

import { getJSON } from '../api.js';
import { clear, h } from '../dom.js';
import { kind } from '../kinds.js';
import { PAGE, SHOWN, SORTS, callPage, screen as format, spans } from './stage-format.js';
import { marked } from '../terms.js';

const link = (href, text, attrs = {}) => h('a', { href, 'data-link': true, ...attrs }, text);

// Stored prose with its `backticked` spans set in the code face, marks dropped.
export function rich(text) {
  return spans(text).map((s) => (s.code ? h('code', { class: 'inline-code' }, s.text) : s.text));
}

function head(header) {
  const nav = (n, side) => {
    if (!n) return null;
    const text = side === 'previous' ? `← ${n.n ? `${n.n} ` : ''}${n.name}` : `${n.n ? `${n.n} ` : ''}${n.name} →`;
    return link(n.href, text, { class: 'stage-nav-link', rel: side === 'previous' ? 'prev' : 'next' });
  };
  return h(
    'section',
    { class: 'run-head stage-head' },
    h(
      'div',
      { class: 'run-head-top' },
      h(
        'div',
        { class: 'run-head-title' },
        h('div', { class: 'run-crumb' },
          link('/runs', 'Runs'), ' / ', link(header.crumb.runHref, header.crumb.run),
          ` / ${header.crumb.position}`),
        h('h1', {}, header.title),
        h('p', { class: 'stage-purpose' }, header.purpose),
      ),
      h('div', { class: 'stage-nav' }, nav(header.previous, 'previous'), nav(header.next, 'next')),
    ),
    header.figures.length
      ? h('div', { class: 'mono stage-figures' },
        header.figures.map((f) => h('span', { 'data-figure': f.key },
          h('span', { class: 'stage-figure-label' }, marked(f.label), ' '), f.value)))
      : null,
  );
}

function panel(title, ...body) {
  return h('section', { class: 'panel' }, h('div', { class: 'panel-head' }, title), ...body);
}

function block(...children) {
  return h('div', { class: 'panel-block' }, ...children);
}

function givenPanel(g) {
  const blocks = [];
  for (const input of g.inputs) {
    blocks.push(block(
      h('div', { class: 'given-line' },
        h('span', { class: input.what.startsWith('did nothing') ? 'muted' : 'cell-strong' },
          input.what || 'its output'),
        link(input.href, input.from, { 'data-given': input.stage })),
    ));
  }
  if (g.none) blocks.push(block(h('span', { class: 'muted' }, g.none)));
  if (g.reused) {
    blocks.push(block(
      h('span', { class: 'cell-strong' }, 'Reused from an earlier review'),
      h('span', { class: 'muted' }, g.reused.text),
      g.reused.items.length
        ? h('ul', { class: 'plain-list mono' }, g.reused.items.map((r) =>
          h('li', {}, `${r.kind} ${r.id}`, r.from ? h('span', { class: 'muted' }, ` · ${r.from}`) : null)))
        : null,
    ));
  }
  if (g.heldBack.length) {
    blocks.push(block(
      h('span', { class: 'cell-strong' }, `Held back: ${g.heldBack.length}`),
      h('ul', { class: 'plain-list' }, g.heldBack.map((item) =>
        h('li', { 'data-held-back': item.id },
          h('span', { class: 'mono' }, item.id), h('span', { class: 'muted block' }, item.reason)))),
    ));
  }
  return panel(g.title, ...blocks);
}

// --- tailored views ---------------------------------------------------------

function claimItem(c) {
  return h('li', { class: 'claim' },
    h('span', { class: 'mono claim-id' }, c.line !== null ? `${c.id} · line ${c.line}` : c.id),
    h('span', {}, c.text ? rich(c.text) : 'not in this run’s claims'));
}

function obligationsView(o) {
  const parts = o.items.map((item) => h(
    'article',
    { class: 'item', 'data-obligation': item.id },
    h('div', { class: 'item-head' },
      h('span', { class: 'mono cell-title' }, item.id),
      h('span', { class: 'tags' }, item.tags.map((t) => h('span', { class: 'tag' }, t)))),
    h('p', { class: 'item-text' }, rich(item.description)),
    h('p', { class: 'item-look' }, h('span', { class: 'field-label' }, 'Look for '), rich(item.lookFor)),
    h('ul', { class: 'plain-list claims' }, item.claims.map(claimItem)),
  ));
  if (o.declined.length) {
    parts.push(h('div', { class: 'item-group' },
      h('h3', {}, 'Claims no obligation cites, with a reason'),
      h('ul', { class: 'plain-list claims' }, o.declined.map((c) => h('li', { class: 'claim' },
        h('span', { class: 'mono claim-id' }, c.line !== null ? `${c.id} · line ${c.line}` : c.id),
        h('span', {}, rich(c.text)), h('span', { class: 'muted block' }, `reason: ${c.reason}`))))));
  }
  if (o.silent.length) {
    parts.push(h('div', { class: 'item-group is-warning' },
      h('h3', {}, 'Claims no obligation cites, with no reason'),
      h('p', { class: 'muted' }, 'These bound a review’s verdict.'),
      h('ul', { class: 'plain-list claims' }, o.silent.map(claimItem))));
  }
  return parts;
}

function unitsView(u) {
  const parts = [h('p', { class: 'muted view-summary' }, u.summary)];
  if (u.undecided) parts.push(h('p', { class: 'notice' }, u.undecided));
  for (const group of u.groups) {
    parts.push(h('div', { class: `item-group unit-group-${group.key}`, 'data-group': group.key },
      h('h3', {}, `${group.title} (${group.items.length})`),
      h('p', { class: 'muted' }, group.note),
      h('ul', { class: 'plain-list units' }, group.items.map((item) => h('li', { class: 'unit', 'data-unit': item.id },
        h('span', { class: 'mono claim-id' },
          `${item.claim || item.id} · line ${item.line}${item.heading && item.showHeading ? ` · under “${item.heading}”` : ''}`,
          item.undecided ? ' · not decided' : ''),
        h('span', {}, rich(item.text)),
        h('span', { class: 'muted block' }, `${item.decision}: ${item.reason}`))))));
  }
  return parts;
}

// Each verdict on a defect, then each pair left unjudged. The first SHOWN
// are drawn; the rest fold under a "show more" line, so a defect judged
// against forty tests stays one screen tall until opened.
function verdictList(verdicts, unjudged) {
  const lines = [
    ...verdicts.map((v) => h('li', {},
      h('span', { class: 'mono' }, v.test), ' ',
      h('span', { class: v.kills ? 'verdict-kills' : 'verdict-passes' }, v.result),
      v.judged ? h('span', { class: 'muted' }, ` · ${v.judged}`) : null,
      v.reason ? h('span', { class: 'muted block' }, v.reason) : null)),
    ...unjudged.map((u) => h('li', {},
      h('span', { class: 'mono' }, u.test), ' ',
      h('span', { class: 'muted' }, `not judged: ${u.cause}`),
      u.reason ? h('span', { class: 'muted block' }, u.reason) : null)),
  ];
  const rest = lines.slice(SHOWN);
  return h('ul', { class: 'plain-list verdicts' }, lines.slice(0, SHOWN),
    rest.length
      ? h('li', {}, h('details', { class: 'raw' }, h('summary', {}, `Show ${rest.length} more`),
        h('ul', { class: 'plain-list verdicts' }, rest)))
      : null);
}

function defectsView(d) {
  const columns = h('div', { class: 'defect-row table-head' },
    h('span', {}, 'Obligation'), h('span', { class: 'align-right' }, 'Defects'),
    h('span', { class: 'align-right' }, 'Killed'), h('span', { class: 'align-right' }, 'In the code'),
    h('span', { class: 'align-right' }, 'Survived'),
    h('span', { class: 'align-right' }, 'Not judged'));
  const rows = d.rows.map((row) => h(
    'details',
    { class: 'defect-group', open: row.open, 'data-obligation': row.obligation },
    h('summary', { class: 'defect-row' },
      h('span', { class: 'mono cell-title' }, row.obligation),
      h('span', { class: 'mono align-right' }, String(row.defects)),
      h('span', { class: 'mono align-right' }, String(row.killed)),
      h('span', { class: `mono align-right${row.inCode ? ' is-in-code' : ''}` }, String(row.inCode)),
      h('span', { class: `mono align-right${row.survived ? ' is-survived' : ''}` }, String(row.survived)),
      h('span', { class: 'mono align-right' }, String(row.notJudged))),
    row.reason ? h('p', { class: 'muted defect-note' }, row.reason) : null,
    row.carried ? h('p', { class: 'muted defect-note' }, `Reused, established against ${row.carried}.`) : null,
    h('ul', { class: 'plain-list defects' }, row.items.map((item) => h('li', { class: 'defect', 'data-defect': item.id },
      h('div', { class: 'defect-head' },
        h('span', { class: 'mono claim-id', title: item.id }, `${item.short} · ${item.type}`),
        h('span', { class: `outcome outcome-${item.outcome.replace(/ /g, '-')}` }, marked(item.outcome))),
      h('span', {}, rich(item.description)),
      item.mutation.length ? h('span', { class: 'muted block' }, `mutation: ${item.mutation.join(', ')}`) : null,
      item.recommended ? h('span', { class: 'muted block' }, `${item.recommended} test recommendation(s)`) : null,
      item.verdicts.length || item.unjudged.length ? verdictList(item.verdicts, item.unjudged) : null))),
  ));
  return [h('p', { class: 'muted view-summary' },
    'Killed: a test was found or judged to fail on the defect. In the code: the delivered code '
      + 'already has the defect, so no test could fail on its being added. Survived: tests were '
      + 'judged and none fails on it. Not judged: no test was judged against it.'),
  h('div', { class: 'table-frame' }, h('div', { style: { minWidth: '660px' } }, columns, rows))];
}

function pairsView(p) {
  const parts = [h('p', { class: 'muted view-summary' }, p.summary)];
  for (const group of p.groups) {
    parts.push(h('div', { class: 'item-group', 'data-obligation': group.obligation },
      h('h3', { class: 'mono' }, group.obligation || 'defects of no enumerated obligation'),
      h('ul', { class: 'plain-list defects' }, group.defects.map((row) => h('li', {
        class: `defect${row.verdicts.length && !row.fails ? ' is-survived-defect' : ''}`,
        'data-defect': row.defect,
      },
      h('div', { class: 'defect-head' },
        h('span', { class: 'mono claim-id', title: row.defect }, row.short),
        h('span', { class: 'muted' },
          `${row.fails} fail · ${row.passes} pass${row.unjudged.length ? ` · ${row.unjudged.length} not judged` : ''}`)),
      row.description ? h('span', {}, rich(row.description)) : null,
      verdictList(row.verdicts, row.unjudged))))));
  }
  if (p.unusable.length) {
    parts.push(h('div', { class: 'item-group is-warning' }, h('h3', {}, 'Unusable answers'),
      h('ul', { class: 'plain-list mono' }, p.unusable.map((u) => h('li', {}, u)))));
  }
  return parts;
}

// --- the generic viewer -----------------------------------------------------

const LIST_PAGE = 20;

// `prose`: set a text's `backticked` spans in the code face, as the tailored
// views do (the call screen's answer); otherwise texts are drawn as is.
export function treeNode(node, { prose = false } = {}) {
  if (node.kind === 'empty') return h('span', { class: 'muted' }, node.text);
  if (node.kind === 'text') {
    return h('span', { class: node.long ? 'pre-text' : undefined }, prose ? rich(node.text) : node.text);
  }
  if (node.kind === 'fields') {
    return h('dl', { class: 'fields' }, node.fields.map((f) => [
      h('dt', {}, f.label), h('dd', {}, treeNode(f.value, { prose }))]));
  }
  const list = h('ol', { class: 'tree-list' });
  let shown = 0;
  const more = h('button', { type: 'button', class: 'more-button' });
  const showMore = () => {
    const next = node.items.slice(shown, shown + LIST_PAGE);
    for (const item of next) {
      list.append(h('li', {}, item.title ? h('div', { class: 'mono cell-title' }, item.title) : null,
        treeNode(item.value, { prose })));
    }
    shown += next.length;
    const rest = node.items.length - shown;
    more.textContent = `Show ${Math.min(rest, LIST_PAGE)} more of ${rest}`;
    more.hidden = rest <= 0;
  };
  more.addEventListener('click', showMore);
  showMore();
  return h('div', {}, list, more);
}

// A folded raw view, filled only when opened. A string is shown exactly as
// stored; anything else as indented JSON.
export function rawToggle(output, title = 'Raw JSON') {
  const pre = h('pre', { class: 'raw-json' });
  const details = h('details', { class: 'raw' }, h('summary', {}, title), pre);
  details.addEventListener('toggle', () => {
    if (details.open && !pre.textContent) {
      pre.textContent = typeof output === 'string' ? output : JSON.stringify(output, null, 2);
    }
  });
  return details;
}

function producedPanel(p, detail) {
  let body;
  if (p.view === 'none') body = [h('p', { class: 'muted' }, p.none)];
  else if (p.view === 'units') body = unitsView(p.units);
  else if (p.view === 'obligations') body = obligationsView(p.obligations);
  else if (p.view === 'defects') body = defectsView(p.defects);
  else if (p.view === 'pairs') body = pairsView(p.pairs);
  else body = [h('div', { class: 'generic', 'data-generic': true }, treeNode(p.tree))];
  return h('section', { class: 'panel panel-wide', 'data-view': p.view },
    h('div', { class: 'panel-head' }, p.title),
    h('div', { class: 'panel-body' }, body,
      p.observed ? h('details', { class: 'raw' }, h('summary', {}, 'Observed during the step'),
        treeNode(p.observed)) : null,
      detail.output ? rawToggle(detail.output.output) : null));
}

// --- calls ------------------------------------------------------------------

const CALL_COLUMNS = '56px minmax(160px, 1fr) 96px 84px 76px 70px 190px 84px 96px';

function callsPanel(detail, summary) {
  const state = { answered: 'all', subject: '', sort: 'order', descending: false, page: 0 };
  const body = h('div', {});
  const range = h('span', { class: 'muted' });
  const hint = h('span', { class: 'muted' });
  const prev = h('button', { type: 'button' }, '← Previous');
  const next = h('button', { type: 'button' }, 'Next →');

  const sortHead = (key, text, align) => {
    const button = h('button', { type: 'button', class: 'sort-button', 'data-sort': key }, marked(text));
    button.addEventListener('click', () => {
      state.descending = state.sort === key ? !state.descending : true;
      state.sort = key;
      state.page = 0;
      draw();
    });
    return h('span', { class: align === 'right' ? 'align-right' : undefined }, button);
  };

  function draw() {
    const page = callPage(detail, state);
    range.textContent = page.range;
    hint.textContent = `Sorted by ${SORTS[state.sort].label}${state.descending ? ', largest first' : ''}. Click a column to sort. ${PAGE} a page.`;
    prev.disabled = page.page === 0;
    next.disabled = page.page >= page.pages - 1;
    clear(body);
    const headRow = h('div', { class: 'table-row table-head', role: 'row', style: { gridTemplateColumns: CALL_COLUMNS } },
      sortHead('order', '#'), h('span', {}, 'Asked about'), h('span', {}, 'Answered'),
      sortHead('in', 'In', 'right'), sortHead('out', 'Out', 'right'),
      h('span', { class: 'align-right' }, 'Cached'), sortHead('time', 'Time'),
      sortHead('spend', 'Spent', 'right'), h('span', {}, 'Recording'));
    for (const b of headRow.querySelectorAll('[data-sort]')) {
      if (b.dataset.sort === state.sort) b.setAttribute('aria-sort', state.descending ? 'descending' : 'ascending');
    }
    const rows = page.rows.map((r) => h('a', {
      class: 'table-row call-row', role: 'row', href: r.href, 'data-link': true, 'data-call': r.key,
      style: { gridTemplateColumns: CALL_COLUMNS },
    },
    h('span', { class: 'mono cell-sub' }, String(r.n)),
    h('span', { class: 'cell-stack' }, h('span', { class: 'mono call-about' }, r.about || '—'),
      summary.labels.length > 1 ? h('span', { class: 'cell-sub' }, r.label) : null),
    h('span', { class: 'answered' },
      h('span', { class: `kind-swatch kind-${r.live ? 'live' : 'replayed'}`, role: 'img', 'aria-label': kind(r.live ? 'live' : 'replayed').label }),
      marked(r.answered)),
    h('span', { class: 'mono align-right' }, r.tokensInText),
    h('span', { class: 'mono align-right' }, r.tokensOutText),
    h('span', { class: 'mono align-right muted' }, r.cachedText),
    h('span', { class: 'call-time' },
      h('span', { class: 'call-track', 'aria-hidden': 'true' },
        h('span', { class: `call-bar kind-${r.live ? 'live' : 'replayed'}`, style: { width: `${r.timePct}%` } })),
      h('span', { class: 'mono' }, r.timeText, r.timeNote ? h('span', { class: 'cell-sub' }, ' rec.') : null)),
    h('span', { class: 'mono align-right cell-strong' }, r.spendText),
    h('span', { class: 'mono call-key' }, r.keyText)));
    body.append(h('div', { class: 'table-frame' },
      h('div', { role: 'table', style: { minWidth: '1000px' } }, headRow,
        rows.length ? rows : h('div', { class: 'table-empty' }, 'No call matches these filters.'))));
  }

  const answered = h('select', { 'aria-label': 'Answered' },
    ['all', 'live', 'replayed'].map((v) => h('option', { value: v }, v === 'all' ? 'live and replayed' : v)));
  answered.addEventListener('change', () => { state.answered = answered.value; state.page = 0; draw(); });
  const subject = h('select', { 'aria-label': 'Asked about' },
    h('option', { value: '' }, 'any subject'),
    summary.subjects.map((s) => h('option', { value: s.id }, `${s.text} (${s.calls})`)));
  subject.addEventListener('change', () => { state.subject = subject.value; state.page = 0; draw(); });
  prev.addEventListener('click', () => { state.page -= 1; draw(); });
  next.addEventListener('click', () => { state.page += 1; draw(); });

  draw();
  return h('section', { class: 'panel', 'data-calls': true },
    h('div', { class: 'panel-head panel-head-split' },
      h('span', {}, summary.title), h('span', { class: 'muted panel-sub' }, summary.sub)),
    h('div', { class: 'call-controls' }, answered, subject,
      hint),
    body,
    h('div', { class: 'call-pager' }, prev, range, next));
}

export async function renderStage(screen, params) {
  const detail = await getJSON(
    `/api/runs/${encodeURIComponent(params.id)}/stages/${encodeURIComponent(params.name)}`,
  );
  const view = format(detail);
  document.title = `${detail.name} · run ${detail.run_id.slice(0, 8)} · acceptance`;
  screen.append(head(view.header));
  if (view.skipped) {
    screen.append(h('div', { class: 'notice stage-skipped', role: 'status', 'data-skipped': true },
      h('strong', {}, 'This step did nothing: '), view.skipped));
  }
  if (view.notInRecord) screen.append(h('div', { class: 'notice' }, view.notInRecord));
  if (view.header.status === 'failed') {
    screen.append(h('div', { class: 'notice run-stopped', role: 'alert' },
      'The run stopped in this step. What it produced before stopping was not saved.'));
  }
  // A step that did nothing shows its reason, and a panel only where there is
  // something in it.
  const g = view.given;
  const hasGiven = !view.skipped || g.inputs.length || g.reused || g.heldBack.length;
  const hasProduced = !view.skipped || (detail.output && !view.produced.empty);
  if (hasGiven || hasProduced) {
    screen.append(h('div', { class: 'stage-columns' },
      hasGiven ? givenPanel(g) : null,
      hasProduced ? producedPanel(view.produced, detail) : null));
  }
  if (view.calls) screen.append(callsPanel(detail, view.calls));
  else if (!view.skipped && view.header.kind) {
    screen.append(h('p', { class: 'muted stage-no-calls' }, 'This step made no model call.'));
  }
}
