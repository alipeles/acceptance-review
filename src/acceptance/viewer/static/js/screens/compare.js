// Screen 6: two runs of one command, side by side (#464). Whether their inputs
// matched, what changed in the obligations and their ratings, both runs'
// chains for a changed rating with the first differing step marked, and each
// step's time, calls and spend.
//
// Reads `/api/runs/<id>/compare` (`acceptance.runs.Runs.compare_choices`, i.e.
// `acceptance run <id> --compare --json`) for the pair picker, and
// `/api/runs/<id>/compare/<other>` (`Runs.compare`, `--compare <other> --json`)
// for the comparison. What each part says comes from compare-format.js; this
// module only lays it out.

import { getJSON } from '../api.js';
import { h } from '../dom.js';
import { kind } from '../kinds.js';
import { choices as formatChoices, screen as format } from './compare-format.js';
import { rawToggle } from './stage.js';
import { marked } from '../terms.js';

const link = (href, text, attrs = {}) => h('a', { href, 'data-link': true, ...attrs }, text);

function picker(view) {
  return h('nav', { class: 'compare-picker', 'aria-label': 'Compare with' },
    h('span', { class: 'muted' }, 'Compare with'),
    view.items.map((item) => link(item.href, [h('span', { class: 'mono' }, item.text), h('span', { class: 'compare-pick-sub' }, item.sub)], {
      class: `compare-pick${item.on ? ' is-on' : ''}`,
      'aria-current': item.on ? 'page' : null,
      'data-choice': item.runId,
      'data-relation': item.relation,
    })),
    view.empty ? h('span', { class: 'muted' }, view.empty) : null);
}

function runCard(card) {
  return h('div', { class: 'compare-run', 'data-run': card.which },
    h('div', { class: 'run-crumb mono' }, card.line),
    h('div', { class: 'mono compare-run-sub' }, card.sub, ' · ', link(card.href, 'open the run')),
    h('div', { class: 'compare-figures' },
      h('div', {}, h('span', { class: 'compare-label' }, 'Result'),
        h('span', { class: `compare-result tone-${card.tone}` }, marked(card.result))),
      card.figures.map((f) => h('div', {}, h('span', { class: 'compare-label' }, marked(f.label)),
        h('span', { class: 'mono compare-value' }, f.value)))));
}

function head(view, listing) {
  const header = view.header;
  return h('section', { class: 'run-head compare-head' },
    h('div', { class: 'run-head-title' },
      h('div', { class: 'run-crumb' },
        link('/runs', 'Runs'), ' / ', link(listing.crumb.runHref, listing.crumb.run), ' / compare'),
      h('h1', {}, header.title)),
    picker(listing),
    h('div', { class: 'compare-pair' }, runCard(header.first),
      h('span', { class: 'compare-arrow mono', 'aria-hidden': 'true' }, '→'),
      runCard(header.second)));
}

function inputsPanel(rows) {
  return h('section', { class: 'panel', 'data-inputs': true },
    h('div', { class: 'panel-head panel-head-split' }, 'Inputs',
      h('span', { class: 'panel-sub' }, 'What has to match for a difference to count as the tool’s own variance. Mode and the run continued are shown, not counted.')),
    h('div', { class: 'table-frame' }, h('div', { role: 'table', class: 'compare-inputs' },
      h('div', { class: 'compare-input table-head', role: 'row' }, h('span', {}, ''), h('span', {}, 'first'), h('span', {}, 'second'), h('span', {}, '')),
      rows.map((r) => h('div', { class: `compare-input${r.differs ? ' is-different' : ''}`, role: 'row', tabindex: '0', 'data-input': r.name, 'data-status': r.status },
        h('span', { class: 'muted' }, r.name),
        h('span', { class: 'mono', 'data-label': 'first' }, r.first),
        h('span', { class: 'mono', 'data-label': 'second' }, r.second),
        h('span', { class: `compare-status status-${r.status.replace(/ /g, '-')}` }, r.status))))));
}

function wordDiff(parts) {
  return parts.map((p) => {
    if (p.op === 'del') return h('del', {}, p.text);
    if (p.op === 'ins') return h('ins', {}, p.text);
    return p.text;
  });
}

function sideCell(side, changed = []) {
  if (side.items === null) return h('div', { class: 'compare-side is-absent' }, h('span', { class: 'muted' }, side.note || 'nothing in this run'));
  return h('div', { class: 'compare-side' },
    side.items.length
      ? h('ul', { class: 'plain-list compare-items' }, side.items.map((i) => h('li', { 'data-item': i.key, class: changed.includes(i.key) ? 'is-changed' : null },
        h('span', { class: 'mono compare-item-label' }, i.label), ' ', h('strong', { class: 'compare-item-value' }, marked(i.value)),
        i.note ? h('span', { class: 'muted block' }, i.note) : null)))
      : h('span', { class: 'muted' }, 'none'),
    side.note ? h('span', { class: 'muted block' }, side.note) : null,
    side.calls.length ? h('span', { class: 'compare-calls' }, side.calls.map((c, i) => [i ? ', ' : '', link(c.href, c.text, { 'data-call': c.number })])) : null);
}

function chainTable(steps) {
  const headRow = h('div', { class: 'compare-step table-head', role: 'row' },
    h('span', {}, '#'), h('span', {}, 'Step'), h('span', {}, 'first'), h('span', {}, 'second'), h('span', {}, ''));
  return h('div', { class: 'table-frame compare-chain', 'data-chain': true },
    h('div', { role: 'table', class: 'compare-chain-inner' }, headRow,
      steps.map((s) => h('div', { class: `compare-step state-${s.state}`, role: 'row', tabindex: '0', 'data-step': s.n, 'data-state': s.state },
        h('span', { class: 'mono' }, String(s.n)),
        h('span', { class: 'cell-stack' }, h('span', { class: 'cell-title' }, s.title),
          s.stageHref ? link(s.stageHref, s.stage, { class: 'cell-sub' }) : h('span', { class: 'cell-sub' }, s.stage)),
        h('div', { 'data-label': 'first' }, sideCell(s.first, s.changed)),
        h('div', { 'data-label': 'second' }, sideCell(s.second, s.changed)),
        h('span', { class: `compare-mark mark-${s.mark.tone}` }, s.mark.text)))));
}

function rating(r) {
  return h('span', { class: `rating rating-${r.state}`, 'data-rating': r.label }, marked(r.label));
}

function differenceBlocks(d) {
  const blocks = [];
  for (const end of [...d.added, ...d.removed]) {
    blocks.push(h('div', { class: 'panel-block compare-diff', 'data-difference': end.badge },
      h('div', { class: 'compare-diff-head' }, h('span', { class: `compare-badge badge-${end.badge}` }, end.badge),
        link(end.href, end.id, { class: 'mono' })),
      h('span', {}, end.text)));
  }
  for (const m of d.matched) {
    if (m.reworded) {
      const r = m.reworded;
      blocks.push(h('div', { class: 'panel-block compare-diff', 'data-difference': 'reworded', 'data-obligation': r.id },
        h('div', { class: 'compare-diff-head' }, h('span', { class: 'compare-badge badge-reworded' }, 'reworded'),
          link(r.href, r.id, { class: 'mono' }),
          h('span', { class: 'muted' }, `${r.renamed ? `was ${r.renamed}; ` : ''}${r.why}${r.claims ? ` (${r.claims})` : ''}`)),
        h('dl', { class: 'fields compare-reworded' },
          h('dt', {}, 'first'), h('dd', {}, r.first),
          h('dt', {}, 'second'), h('dd', {}, wordDiff(r.words)))));
    }
    if (m.changed) {
      const c = m.changed;
      blocks.push(h('div', { class: 'panel-block compare-diff', 'data-difference': 'changed', 'data-obligation': c.id },
        h('div', { class: 'compare-diff-head' }, h('span', { class: 'compare-badge badge-changed' }, c.badge),
          link(c.href, c.id, { class: 'mono' }),
          rating(c.first.rating), h('span', { class: 'muted' }, '→'), rating(c.second.rating)),
        h('span', { class: 'muted' },
          `killed of listed: ${c.first.killed || '—'} → ${c.second.killed || '—'} · coverage ${c.first.coverage} → ${c.second.coverage} · tests recommended for ${c.first.recommended} → ${c.second.recommended}`),
        h('span', { class: 'compare-sub' }, 'Both runs’ chains, step by step. The first step where they differ is outlined.')));
      blocks.push(chainTable(c.chain));
    }
  }
  return blocks;
}

function resultsPanel(view) {
  const d = view.differences;
  const level = view.runLevel;
  const parts = [
    h('div', { class: 'panel-head panel-head-split' }, 'Results',
      h('span', { class: 'panel-sub' }, 'Obligations are matched by id, then by text, then by the claims they cite.')),
    h('div', { class: 'compare-tiles' }, view.tiles.map((t) => h('div', { 'data-tile': t.key },
      h('span', { class: 'compare-label' }, marked(t.label)), h('span', { class: `mono compare-value${t.zero ? ' is-zero' : ''}` }, String(t.value))))),
    ...differenceBlocks(d),
  ];
  for (const v of level.differ) {
    parts.push(h('div', { class: 'panel-block compare-diff', 'data-difference': v.name },
      h('div', { class: 'compare-diff-head' }, h('span', { class: 'compare-badge badge-changed' }, v.counted ? 'differs' : 'differs, not counted'), h('strong', {}, v.name)),
      h('dl', { class: 'fields' }, h('dt', {}, 'first'), h('dd', {}, v.first), h('dt', {}, 'second'), h('dd', {}, v.second))));
  }
  if (level.same.length) {
    parts.push(h('div', { class: 'panel-block muted', 'data-also': true }, `Also compared, no difference: ${level.same.join('; ')}.`));
  }
  return h('section', { class: 'panel', 'data-results': true }, parts);
}

function bar(row) {
  return h('span', { class: 'compare-bar', role: 'img', 'aria-label': row.text },
    row.segments.map((s) => h('span', {
      class: s.kind === 'reused' ? 'compare-reused' : `kind-${s.kind}`,
      style: { width: `${s.pct}%` },
    })));
}

const STAGE_COLUMNS = '26px minmax(170px, 1.2fr) 150px 92px minmax(200px, 1.4fr) 170px 96px';

function stagesPanel(stages) {
  const row = (r) => h(r.href ? 'a' : 'div', {
    class: 'table-row compare-stage', role: 'row', href: r.href || undefined, tabindex: r.href ? undefined : '0', 'data-link': r.href ? true : undefined,
    'data-stage': r.name, style: { gridTemplateColumns: STAGE_COLUMNS },
  },
  h('span', { class: 'mono cell-sub' }, String(r.n)),
  h('span', { class: 'cell-stack' }, h('span', { class: 'cell-title' }, r.name), h('span', { class: 'cell-sub' }, r.kind)),
  h('span', { class: 'mono align-right' }, r.wall),
  h('span', { class: 'mono align-right' }, r.calls),
  h('span', { class: 'cell-stack' }, bar(r), h('span', { class: 'cell-sub' }, r.text), r.reusedFrom ? h('span', { class: 'cell-sub' }, r.reusedFrom) : null),
  h('span', { class: 'mono align-right' }, r.spent),
  h('span', { class: `mono align-right change-${r.change.tone}` }, r.change.text));
  const legend = h('div', { class: 'legend' },
    ['replayed', 'live', 'sandboxed', 'local'].map((id) => h('span', { class: 'legend-item' },
      h('span', { class: `kind-swatch kind-${id}`, 'aria-hidden': 'true' }), id === 'live' ? 'asked again, live' : kind(id).label)),
    h('span', { class: 'legend-item' }, h('span', { class: 'kind-swatch compare-reused', 'aria-hidden': 'true' }), 'reused from an earlier review, no call made'));
  return h('section', { class: 'panel', 'data-stages': true },
    h('div', { class: 'panel-head panel-head-split' }, 'Time, calls and spend, by step',
      h('span', { class: 'panel-sub' }, 'First → second. How the second run’s calls were answered.')),
    h('div', { class: 'panel-block' }, legend),
    h('div', { class: 'table-frame' }, h('div', { role: 'table', style: { minWidth: '1000px' } },
      h('div', { class: 'table-row table-head', role: 'row', style: { gridTemplateColumns: STAGE_COLUMNS } },
        h('span', {}, '#'), h('span', {}, 'Step'), h('span', { class: 'align-right' }, marked('Wall time')), h('span', { class: 'align-right' }, 'Calls'),
        h('span', {}, 'Second run’s calls'), h('span', { class: 'align-right' }, marked('Spent')), h('span', { class: 'align-right' }, 'Change')),
      stages.rows.map(row),
      h('div', { class: 'table-row compare-stage compare-whole', role: 'row', tabindex: '0', 'data-whole': true, style: { gridTemplateColumns: STAGE_COLUMNS } },
        h('span', {}, ''), h('span', { class: 'cell-title' }, 'Whole run'),
        h('span', { class: 'mono align-right' }, stages.whole.wall), h('span', { class: 'mono align-right' }, stages.whole.calls),
        h('span', { class: 'cell-sub' }, stages.whole.text), h('span', { class: 'mono align-right' }, stages.whole.spent),
        h('span', { class: `mono align-right change-${stages.whole.change.tone}` }, stages.whole.change.text)))));
}

export async function renderCompareChoices(screen, params) {
  const listing = formatChoices(await getJSON(`/api/runs/${encodeURIComponent(params.id)}/compare`));
  document.title = `compare · ${listing.crumb.run} · acceptance`;
  screen.append(h('section', { class: 'run-head compare-head' },
    h('div', { class: 'run-head-title' },
      h('div', { class: 'run-crumb' }, link('/runs', 'Runs'), ' / ', link(listing.crumb.runHref, listing.crumb.run), ' / compare'),
      h('h1', {}, listing.title),
      h('p', { class: 'muted' }, 'Pick a run to compare this one with. The run it continues comes first, then runs at the same head, then runs of the same task at another head, then any other run of the same command.')),
    picker(listing)));
  screen.append(h('p', { class: 'muted compare-foot' }, 'From the terminal: ', h('code', {}, listing.command_line)));
}

export async function renderCompare(screen, params) {
  const [listing, comparison] = await Promise.all([
    getJSON(`/api/runs/${encodeURIComponent(params.id)}/compare`),
    getJSON(`/api/runs/${encodeURIComponent(params.id)}/compare/${encodeURIComponent(params.other)}`),
  ]);
  const view = format(comparison);
  document.title = `compare · ${view.header.crumb.run} · acceptance`;
  screen.append(head(view, formatChoices(listing, params.other)));
  screen.append(h('div', { class: `compare-headline headline-${view.header.headline.tone}`, role: 'status', 'data-headline': view.header.headline.tone },
    h('strong', {}, view.header.headline.text)));
  screen.append(inputsPanel(view.inputs));
  screen.append(resultsPanel(view));
  screen.append(stagesPanel(view.stages));
  screen.append(h('p', { class: 'muted compare-foot' }, 'The same comparison from the terminal: ', h('code', {}, view.command_line),
    '; add ', h('code', {}, '--json'), ' for the structure this screen is drawn from.'));
  screen.append(rawToggle(comparison, 'Everything above, as JSON'));
}
