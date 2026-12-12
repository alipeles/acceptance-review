// The Report tab of one run (#462): for a check run, its review as `check`
// prints it, with every obligation, finding and recommendation linked to the
// Obligation screen; for a decompose run, its obligation breakdown.
//
// Reads `/api/runs/<id>` for the run's header (the same header the Pipeline
// tab draws) and `/api/runs/<id>/report` (`acceptance.runs.Runs.report`). What
// each part says comes from report-format.js; this module only lays it out.

import { getJSON } from '../api.js';
import { h } from '../dom.js';
import { tabBar, tabFor } from '../tabs.js';
import { screen as formatRun } from './run-format.js';
import { renderGraph } from './graph.js';
import { head, renderRun } from './run.js';
import { TIER_ORDER, screen as format } from './report-format.js';
import { rawToggle, rich } from './stage.js';
import { marked } from '../terms.js';

const link = (href, text, attrs = {}) => h('a', { href, 'data-link': true, ...attrs }, text);

function panel(title, sub, ...body) {
  return h('section', { class: 'panel report-panel' },
    h('div', { class: 'panel-head panel-head-split' }, h('span', {}, title),
      sub ? h('span', { class: 'panel-sub' }, sub) : null),
    ...body);
}

function ladder(l) {
  return h('span', { class: 'tier-ladder', 'data-tier': l.label },
    h('span', { class: 'ladder', 'aria-hidden': 'true' }, l.filled.map((f) => h('i', { class: f ? 'f' : '' }))),
    h('span', { class: 'mono tier-name' }, marked(l.label)));
}

function badge(r, attrs = {}) {
  return h('span', { class: `rating rating-${r.state}`, 'data-rating': r.label, ...attrs }, marked(r.label));
}

function questionItem(q) {
  return h('li', { class: `open-question question-${q.state}`, 'data-question': q.id },
    h('span', { class: 'question-label' },
      q.state === 'open' ? 'open question, not resolved' : 'open question, resolved',
      h('span', { class: 'question-where' }, [q.importance === 'critical' ? ' · critical' : '', q.where ? ` · ${q.where}` : ''])),
    h('span', {}, rich(q.question)),
    q.rationale ? h('span', { class: 'muted block' }, q.rationale) : null,
    h('span', { class: 'step-sub' }, link(q.href, 'the step that judged it: open-question judgment')));
}

// --- check: the verdict panel -----------------------------------------------------

function verdictPanel(v) {
  const left = h('div', { class: 'report-verdict-main' },
    h('div', { class: 'report-verdict-line' },
      h('span', { class: 'muted' }, 'Task completion:'),
      h('span', { class: `report-verdict verdict-${v.state}`, 'data-verdict': v.label }, marked(v.label)),
      v.lowestTier
        ? h('span', { class: 'report-bound', 'data-bound': true },
          'lowest tier reached: ', ladder(v.lowestTier))
        : null),
    h('p', { class: 'report-rationale', 'data-rationale': true },
      v.rationale.map((p) => (p.href ? link(p.href, p.text, { class: 'mono', 'data-obligation-link': p.id }) : rich(p.text)))),
    v.tally.length
      ? [h('div', { class: 'tally', role: 'img', 'aria-label': v.tally.map((t) => t.text).join(', ') },
        v.tally.map((t) => h('span', { class: `tally-${t.state}`, style: { width: `${t.pct}%` }, title: t.text }))),
      h('div', { class: 'tally-key' }, v.tally.map((t) => h('span', {},
        h('i', { class: `tally-swatch tally-${t.state}` }), t.text)))]
      : null,
    v.questions.length
      ? h('ul', { class: 'plain-list report-verdict-questions' }, v.questions.map(questionItem))
      : null);
  const right = h('div', { class: 'report-verdict-side' },
    h('div', { class: 'field-label' }, 'Evidence limitations'),
    h('ol', { class: 'report-limitations', 'data-limitations': true }, v.limitations.map((l) => h('li', {}, l))),
    v.coverage.length
      ? [h('div', { class: 'field-label' }, 'Mandate coverage'),
        h('pre', { class: 'report-pre report-coverage' }, v.coverage.join('\n'))]
      : null,
    h('div', { class: 'field-label' }, 'Evidence tiers, lowest to highest'),
    h('ol', { class: 'tier-order' }, TIER_ORDER.map((t) => h('li', { class: 'mono' }, marked(t)))));
  return h('section', { class: `panel report-verdict-panel${v.positive ? ' is-positive' : ''}`, 'data-verdict-panel': true },
    left, right);
}

// --- check: the obligations -----------------------------------------------------

function obligationRow(o) {
  const extra = [];
  if (o.items.length) {
    extra.push(h('details', { class: 'report-items' },
      h('summary', {}, `${o.items.length === 1 ? '1 item' : `${o.items.length} items`} (${o.items[0].n} to ${o.items[o.items.length - 1].n})`),
      h('ol', { class: 'report-item-list' }, o.items.map((i) => h('li', {},
        h('span', { class: 'mono muted' }, i.n), h('span', { class: 'mono' }, i.text))))));
  }
  if (o.recommendation) {
    const r = o.recommendation;
    extra.push(h('div', { class: 'report-rec', 'data-recommendation': r.defect },
      r.rows.map(([k, v]) => [h('span', { class: 'k' }, k), h('span', {}, rich(v))]),
      h('span', { class: 'k' }, 'full detail'),
      h('span', {}, link(r.href, 'Obligation screen', { 'data-recommendation-link': o.id }),
        h('span', { class: 'muted' }, ' or '), h('code', { class: 'inline-code' }, r.command))));
  }
  if (o.unobtained) {
    extra.push(h('div', { class: 'report-rec is-unobtained', 'data-unobtained': o.unobtained.defect },
      h('span', { class: 'k' }, 'recommended test'), h('span', {}, o.unobtained.text),
      h('span', { class: 'k' }, 'why'), h('span', {}, o.unobtained.why)));
  }
  if (o.indeterminate) extra.push(h('div', { class: 'report-unknown' }, o.indeterminate));
  for (const note of o.notes) extra.push(h('div', { class: 'muted step-sub' }, note));
  return h('div', { class: 'report-ob', 'data-obligation': o.id },
    h('span', { class: 'mono muted report-n' }, String(o.n)),
    h('span', { class: 'cell-stack report-ob-text' },
      h('span', { class: 'cell-title' }, rich(o.description)),
      link(o.href, o.id, { class: 'mono obligation-id', 'data-obligation-link': o.id }),
      o.claims ? h('span', { class: 'cell-sub' }, `claims: ${o.claims}`) : null,
      o.escalation ? h('span', { class: 'cell-sub' }, 'named by the verdict as where more effort could move it') : null),
    h('span', { class: 'cell-stack', 'data-label': 'Code evidence' },
      o.code.status ? h('span', { class: `tag coverage-${o.code.status}`, 'data-coverage': o.code.status }, o.code.status) : null,
      h('span', { class: 'cell-sub' }, rich(o.code.text))),
    h('span', { class: 'cell-stack', 'data-label': 'Test evidence' },
      badge(o.test.rating),
      o.test.text ? h('span', { class: 'cell-sub' }, rich(o.test.text)) : null),
    h('span', { class: 'cell-stack', 'data-label': 'Tier' },
      o.tier ? ladder(o.tier) : h('span', { class: 'cell-sub' }, 'no test axis')),
    link(o.href, 'Follow it →', { class: 'report-follow' }),
    extra.length ? h('div', { class: 'report-ob-extra' }, extra) : null);
}

function obligationsPanel(rows) {
  const headRow = h('div', { class: 'report-ob report-ob-head', role: 'row' },
    h('span', {}, '#'), h('span', {}, 'Obligation'), h('span', {}, 'Code evidence'),
    h('span', {}, 'Test evidence'), h('span', {}, 'Tier'), h('span', {}, ''));
  return panel('Obligations', 'Each one opens on the Obligation screen. Ratings and tiers as stored.',
    h('div', { class: 'report-obs', 'data-obligations': true }, headRow,
      rows.length ? rows.map(obligationRow) : h('div', { class: 'table-empty' }, '(none)')));
}

// --- check: findings, questions, the rest ------------------------------------------

function findingItem(f) {
  return h('li', { class: `report-finding severity-${f.severity}${f.printed ? '' : ' is-unprinted'}`, 'data-finding': f.type },
    h('div', { class: 'report-finding-head' },
      h('span', { class: 'mono cell-title' }, f.type),
      h('span', { class: 'tag' }, f.severity),
      h('span', { class: `tier tier-${f.tier}`, 'data-tier': f.tier }, marked(f.tier)),
      f.disposition ? h('span', { class: 'tag' }, f.disposition) : null,
      f.risky ? h('span', { class: 'tag tag-risky', 'data-risky': 'true' }, 'risky') : null,
      h('span', { class: f.printed ? 'cell-sub' : 'cell-sub unprinted-mark', 'data-printed': String(f.printed) }, f.printedNote)),
    h('span', {}, rich(f.description)),
    f.refs.length ? h('span', { class: 'mono cell-sub' }, f.refs.join(' · ')) : null,
    f.risky ? h('span', { class: 'muted', 'data-risk-rationale': true }, `risky: ${f.riskRationale}`) : null,
    f.action ? h('span', { class: 'muted' }, f.action) : null,
    f.uncertainty ? h('span', { class: 'muted' }, `uncertainty: ${f.uncertainty}`) : null,
    f.drill ? h('span', { class: 'step-sub' }, link(f.drill.href, f.drill.text, { 'data-drill': f.drill.kind })) : null);
}

function sectionBlock(s) {
  const body = h('pre', { class: 'report-pre' }, s.lines.join('\n'));
  const head = [h('span', { class: 'report-section-title' }, s.title),
    h('span', { class: 'cell-sub' }, s.summary),
    s.needsHumanReview ? h('span', { class: 'needs-review' }, 'needs human review') : null];
  return h('details', { class: 'report-section', 'data-section': s.key, open: !s.folded },
    h('summary', {}, head), body);
}

function reviewBody(view) {
  const parts = [verdictPanel(view.verdict), obligationsPanel(view.obligations)];
  parts.push(panel('Findings', view.findings.summary,
    view.findings.rows.length
      ? h('ul', { class: 'plain-list report-findings', 'data-findings': true }, view.findings.rows.map(findingItem))
      : h('div', { class: 'panel-body muted' }, 'Unrequested changes: (none)')));
  parts.push(panel('Open questions', view.questions.summary,
    view.questions.rows.length
      ? h('div', { class: 'panel-body' }, h('ul', { class: 'plain-list', 'data-questions': true }, view.questions.rows.map(questionItem)))
      : null));
  if (view.sections.length) {
    parts.push(panel('The rest of the report', 'In the order check prints it. Long sections start folded.',
      h('div', { class: 'report-sections' }, view.sections.map((s) => sectionBlock({ ...s, needsHumanReview: s.needs_human_review })))));
  }
  parts.push(h('div', { class: 'report-raw' },
    rawToggle(view.printed, 'The report as check prints it from this review'),
  ));
  return parts;
}

// --- decompose: the breakdown ---------------------------------------------------

function claimMap(m) {
  const box = h('div', { class: 'dmap', 'data-map': true });
  // Parsed from markup, so the SVG namespace comes from the HTML parser and no
  // URL appears in a shipped file (tests/test_viewer.py checks for any).
  const holder = document.createElement('div');
  holder.innerHTML = '<svg class="dmap-lines" aria-hidden="true"></svg>';
  const svg = holder.firstChild;
  const claims = h('div', { class: 'dmap-col' }, m.claims.map((c) => h('div', { class: 'dmap-claim', 'data-c': c.id },
    h('span', { class: 'mono cell-title' }, c.id), h('span', { class: 'cell-sub' }, ` line ${c.line}`),
    h('span', { class: 'block' }, rich(c.text)))));
  const obls = h('div', { class: 'dmap-col dmap-obls' }, m.obligations.map((o) => h('div', { class: 'dmap-ob', 'data-o': o.id },
    link(o.href, o.id, { class: 'mono', 'data-obligation-link': o.id }),
    h('span', { class: 'cell-sub block' }, o.claims.length === 1 ? 'cites 1 claim' : `cites ${o.claims.length} claims`))));
  box.append(svg, claims, h('div', {}), obls);
  const draw = () => {
    const R = box.getBoundingClientRect();
    const paths = [];
    for (const o of m.obligations) {
      const ob = box.querySelector(`[data-o="${CSS.escape(o.id)}"]`);
      if (!ob) continue;
      const b = ob.getBoundingClientRect();
      for (const id of o.claims) {
        const cl = box.querySelector(`[data-c="${CSS.escape(id)}"]`);
        if (!cl) continue;
        const c = cl.getBoundingClientRect();
        const x1 = c.right - R.left; const y1 = c.top + c.height / 2 - R.top;
        const x2 = b.left - R.left; const y2 = b.top + b.height / 2 - R.top; const mx = (x1 + x2) / 2;
        paths.push(`<path d="M${x1} ${y1} C${mx} ${y1} ${mx} ${y2} ${x2} ${y2}" fill="none" stroke="#545B69" stroke-width="1.2"/><circle cx="${x1}" cy="${y1}" r="2.5" fill="#15181E"/>`);
      }
    }
    svg.innerHTML = paths.join('');
  };
  new ResizeObserver(draw).observe(box);
  // On a phone the map is a list: each claim and the obligations citing it.
  const list = h('ul', { class: 'plain-list dmap-list' }, m.claims.map((c) => h('li', {},
    h('span', { class: 'mono cell-title' }, `${c.id} `), h('span', { class: 'cell-sub' }, `line ${c.line} → `),
    c.citedBy.length
      ? c.citedBy.map((id, i) => [i ? ', ' : '', link(m.obligations.find((o) => o.id === id).href, id, { class: 'mono' })])
      : h('span', { class: 'unprinted-mark' }, 'cited by none'))));
  return [box, list];
}

function unitRows(units, empty) {
  if (!units.length) return h('div', { class: 'panel-body muted' }, empty);
  return h('div', { class: 'report-units' },
    h('div', { class: 'report-unit report-unit-head' }, h('span', {}, 'Unit'), h('span', {}, 'Line'), h('span', {}, 'Text'), h('span', {}, 'Reason')),
    units.map((u) => h('div', { class: 'report-unit', 'data-unit': u.id },
      h('span', { class: 'mono step-sub' }, u.id),
      h('span', { class: 'mono muted step-sub' }, String(u.line)),
      h('span', { class: 'mono step-sub pre-line' }, u.text),
      h('span', { class: 'muted' }, u.reason))));
}

function breakdownBody(view) {
  const parts = [panel(view.headline, `Which claims each obligation cites. ${view.uncitedNote}`, claimMap(view.map))];
  parts.push(panel('Each obligation, with the claims it cites', 'Wording as synthesis produced it.',
    h('div', { class: 'report-cards' }, view.obligations.map((o) => h('div', { class: 'report-card', 'data-obligation': o.id },
      h('div', { class: 'cell-stack' },
        h('div', { class: 'item-head' }, link(o.href, o.id, { class: 'mono cell-title', 'data-obligation-link': o.id }),
          h('span', { class: 'mono cell-sub' }, o.bracket)),
        h('span', {}, rich(o.description)),
        h('dl', { class: 'fields' }, h('dt', {}, 'look for'), h('dd', {}, rich(o.lookFor)))),
      h('div', { class: 'cell-stack report-cites' }, o.claims.map((c) => h('div', { class: 'claim-quote', 'data-claim': c.id },
        h('span', { class: 'step-sub mono' }, c.line ? `${c.id} · line ${c.line}` : c.id),
        h('blockquote', { class: 'quote' }, c.text)))))))));
  if (view.declined.length || view.silent.length) {
    parts.push(panel('Claims no obligation cites', '',
      h('div', { class: 'panel-body' },
        view.declined.map((d) => h('div', { class: 'claim-quote', 'data-declined': d.id },
          h('span', { class: 'step-sub mono' }, d.claim ? `${d.id} · line ${d.claim.line}` : d.id),
          d.claim ? h('blockquote', { class: 'quote' }, d.claim.text) : null,
          h('span', { class: 'muted' }, `reason: ${d.reason}`))),
        view.silent.map((s) => h('div', { class: 'claim-quote is-silent', 'data-silent': s.id },
          h('span', { class: 'step-sub mono unprinted-mark' }, `${s.id} · cited by none, with no reason (this bounds a review)`),
          s.claim ? h('blockquote', { class: 'quote' }, s.claim.text) : null)))));
  }
  parts.push(panel(`Set aside as background: ${view.background.length === 1 ? '1 unit' : `${view.background.length} units`}`,
    'Each with the reason unit classification gave. Nothing here became a claim.',
    unitRows(view.background, 'No unit was set aside.')));
  parts.push(panel(`Marked unsure: ${view.unsure.length === 1 ? '1 unit' : `${view.unsure.length} units`}`,
    'Unsure units still become claims. The first place to look when a claim turns out to be noise.',
    unitRows(view.unsure, 'No unit was marked unsure in this run.')));
  if (view.undecided.length) {
    parts.push(panel(`Not decided by the answer: ${view.undecided.length === 1 ? '1 unit' : `${view.undecided.length} units`}`,
      'The answer did not decide these exactly once, so each became a claim by default.',
      unitRows(view.undecided, '')));
  }
  parts.push(h('p', { class: 'run-explain' }, 'From the run\'s saved outputs: units and claims from ',
    link(view.unitsHref, 'unit classification'), `, obligations from ${view.sources.obligations || 'synthesis'}.`));
  return parts;
}

// --- the screen -------------------------------------------------------------------

export async function renderReport(screen, params) {
  const id = encodeURIComponent(params.id);
  const [run, report] = await Promise.all([getJSON(`/api/runs/${id}`), getJSON(`/api/runs/${id}/report`)]);
  const { header } = formatRun(run);
  document.title = `report · ${header.crumb} · acceptance`;
  const top = head(header);
  top.append(tabBar(run.summary.run, 'report'));
  screen.append(top);
  const view = format(report);
  const body = h('div', { class: 'report', 'data-report': view.kind });
  if (view.kind === 'review') body.append(...reviewBody(view));
  else if (view.kind === 'breakdown') body.append(...breakdownBody(view));
  else body.append(h('div', { class: 'notice', 'data-missing': true }, view.text));
  screen.append(body);
}

// `/runs/<id>`: the tab this run opens on. A completed check opens on Report
// unless Pipeline was last chosen for check runs; see tabs.js.
export async function renderRunHome(screen, params) {
  const run = await getJSON(`/api/runs/${encodeURIComponent(params.id)}`);
  const tab = tabFor(run.summary.run);
  if (tab === 'report') return renderReport(screen, params);
  if (tab === 'graph') return renderGraph(screen, params);
  return renderRun(screen, params);
}
