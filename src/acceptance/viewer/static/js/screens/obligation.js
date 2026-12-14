// Screen 5: follow one obligation, from the task text to its rating and what
// is still needed; and the run's list of obligations it is opened from.
//
// Reads `/api/runs/<id>/obligations/<id>` (`acceptance.runs.Runs.obligation`,
// i.e. `acceptance run <id> --obligation <id> --json`) and
// `/api/runs/<id>/obligations` (`Runs.obligations`, `--obligation` with no id).
// What each part says comes from obligation-format.js; this module only lays
// it out. Each step names the step of the run that produced it and links to
// the calls behind it; the raw record is one fold away.

import { getJSON } from '../api.js';
import { h } from '../dom.js';
import { list as formatList, screen as format } from './obligation-format.js';
import { rawToggle, rich } from './stage.js';
import { marked } from '../terms.js';

const link = (href, text, attrs = {}) => h('a', { href, 'data-link': true, ...attrs }, text);

function rating(r, attrs = {}) {
  return h('span', { class: `rating rating-${r.state}`, 'data-rating': r.label, ...attrs }, marked(r.label));
}

function head(header) {
  const nav = [header.previous, header.next].filter(Boolean).map((n) => link(n.href,
    n.side === 'previous' ? `← ${n.id}` : `${n.id} →`,
    { class: 'stage-nav-link', rel: n.side === 'previous' ? 'prev' : 'next' }));
  const v = header.verdict;
  return h(
    'section',
    { class: 'run-head stage-head obligation-head' },
    h('div', { class: 'run-head-top' },
      h('div', { class: 'run-head-title' },
        h('div', { class: 'run-crumb' },
          link('/runs', 'Runs'), ' / ', link(header.crumb.runHref, header.crumb.run), ' / ',
          link(header.crumb.listHref, header.crumb.list), ` / ${header.crumb.position}`),
        h('h1', {}, rich(header.title)),
        h('span', { class: 'mono obligation-id' }, header.id),
        nav.length ? h('div', { class: 'stage-nav obligation-nav' }, nav) : null),
      h('div', { class: `verdict-box rating-box-${v.state}`, 'data-verdict': v.state },
        h('span', { class: 'verdict-label' }, marked(v.label)),
        h('span', { class: 'verdict-text' }, rich(v.text)))),
  );
}

function sourceLine(s) {
  return h('span', { class: 'step-source' },
    s.stageHref ? link(s.stageHref, s.stage, { 'data-stage': s.stage }) : h('span', { 'data-stage': s.stage }, s.stage),
    s.kind ? ` · ${s.kind}` : '',
    s.calls.map((c) => [' · ', link(c.href, c.text, { 'data-call': c.number })]));
}

function rows(list) {
  return h('dl', { class: 'fields step-fields' }, list.map(([k, v, mono]) => [
    h('dt', {}, k), h('dd', { class: mono ? 'mono pre-line' : undefined }, mono ? v : rich(v))]));
}

// --- each step's body ---------------------------------------------------------

function originBody(b) {
  const parts = b.claims.map((c) => h('div', { class: 'claim-quote', 'data-claim': c.id },
    h('span', { class: 'step-sub mono' }, `${c.id} · ${c.where}`),
    h('blockquote', { class: 'quote' }, c.text)));
  for (const s of b.spans) {
    parts.push(h('div', { class: 'claim-quote' }, h('span', { class: 'step-sub mono' }, s.where),
      h('blockquote', { class: 'quote' }, s.text)));
  }
  return parts;
}

function questionItem(q) {
  return h('li', { class: `open-question question-${q.state}`, 'data-question': q.id },
    h('span', { class: 'question-label' }, q.label),
    h('span', {}, rich(q.question)),
    q.rationale ? h('span', { class: 'muted block' }, q.rationale) : null);
}

function statedBody(b) {
  const parts = [rows(b.rows)];
  const also = h('div', { class: 'also-from' }, h('span', { class: 'field-label' }, 'Also from its claims'));
  if (b.alsoFrom.length) {
    for (const a of b.alsoFrom) {
      also.append(h('div', {}, `${a.text} `,
        a.obligations.map((o, i) => [i ? ', ' : '', link(o.href, o.id, { class: 'mono', 'data-sibling': o.id })])));
    }
  } else also.append(h('span', { class: 'muted' }, b.alsoNone));
  parts.push(also);
  if (b.questions.length) {
    parts.push(h('div', { class: 'also-from' }, h('span', { class: 'field-label' }, 'Open questions about the same text'),
      h('ul', { class: 'plain-list' }, b.questions.map(questionItem))));
  }
  if (b.from) parts.push(h('span', { class: 'muted step-sub' }, b.from));
  return parts;
}

function checkLine(c) {
  return h('li', { class: `check check-${c.kind}` },
    h('span', { class: 'check-how' }, c.how),
    c.test ? [' · ', h('span', { class: 'mono' }, c.test)] : null,
    ': ',
    h('span', { class: `check-result${c.kills ? ' verdict-kills' : c.kind === 'verdict' ? ' verdict-passes' : ''}` }, marked(c.result)),
    c.tier ? h('span', { class: `tier tier-${c.tier}`, 'data-tier': c.tier }, marked(c.tier)) : null,
    c.text ? h('span', { class: 'muted block' }, c.text) : null);
}

function defectsBody(b) {
  const parts = [h('p', { class: 'view-summary' }, b.summary)];
  if (b.execution) parts.push(h('p', { class: 'muted step-sub' }, b.execution));
  if (b.empty) parts.push(h('p', { class: 'muted' }, b.empty));
  if (b.carried) parts.push(h('p', { class: 'muted' }, b.carried));
  const cols = h('div', { class: 'chain-defect chain-defect-head' },
    h('span', {}, 'Defect'), h('span', {}, 'How it was checked'),
    h('span', {}, 'Result'), h('span', {}, 'Evidence tier'));
  const list = b.rows.map((d) => h('div', { class: `chain-defect state-${d.state}`, 'data-defect': d.id, 'data-state': d.state },
    h('div', { class: 'cell-stack' },
      h('span', { class: 'mono step-sub', title: d.id }, `${d.short} · ${d.type}`),
      h('span', {}, rich(d.description))),
    h('div', { class: 'cell-stack', 'data-label': 'How it was checked' },
      d.checks.length ? h('ul', { class: 'plain-list checks' }, d.checks.map(checkLine)) : h('span', { class: 'muted' }, d.none),
      d.calls.length
        ? h('div', { class: 'defect-calls step-sub' }, d.calls.map((g) => h('span', { class: 'block' },
          link(g.stageHref, g.stage), ': ', g.links.map((l, i) => [i ? ', ' : '', link(l.href, l.text, { 'data-call': l.number })]))))
        : null),
    h('div', { class: 'cell-stack', 'data-label': 'Result' },
      h('span', { class: `defect-state defect-state-${d.state}` }, marked(d.stateLabel)),
      h('span', { class: 'muted step-sub' }, d.stateNote),
      d.caughtBy.length ? h('span', { class: 'mono step-sub' }, `caught by ${d.caughtBy.join(', ')}`) : null),
    h('div', { class: 'cell-stack', 'data-label': 'Evidence tier' },
      h('span', { class: `tier tier-${d.tier || 'none'}`, 'data-tier': d.tier || 'none' }, marked(d.tierText)),
      d.tierNote ? h('span', { class: 'muted step-sub' }, d.tierNote) : null)));
  parts.push(h('div', { class: 'table-frame chain-defects' }, h('div', { class: 'chain-defects-inner' }, cols, list)));
  return parts;
}

function ratingBody(b) {
  const parts = [];
  parts.push(h('p', { class: 'rating-line' },
    b.rating ? rating({ state: b.rating.replace(/_/g, '-'), label: b.rating }) : h('span', { class: 'muted' }, 'not rated'),
    b.counts ? h('span', { class: 'mono' }, ` ${b.counts}`) : null,
    b.tier ? [' · tier ', h('span', { class: `tier tier-${b.tier}`, 'data-tier': b.tier }, marked(b.tier))] : null));
  if (b.explanation) parts.push(h('p', { class: 'muted' }, `Stored explanation: ${b.explanation}`));
  if (b.rules.length) {
    parts.push(h('div', { class: 'rules' },
      h('span', { class: 'field-label' }, 'The rule (support derivation applies it; no model is asked)'),
      h('ol', { class: 'plain-list rule-list' }, b.rules.map((r) => h('li', { class: r.applies ? 'rule applies' : 'rule' },
        h('span', {}, r.when), h('span', { class: 'mono' }, `→ ${r.gives}`),
        r.applies ? h('span', { class: 'rule-mark' }, 'this one') : null)))));
  }
  if (b.gap) parts.push(h('p', { class: 'rating-gap', 'data-gap': true }, b.gap));
  if (b.mismatch) parts.push(h('p', { class: 'notice' }, b.mismatch));
  if (b.prior) parts.push(h('p', { class: `prior prior-${b.priorState}`, 'data-prior': b.priorState }, b.prior));
  return parts;
}

function coverageBody(b) {
  const parts = [rows(b.rows)];
  if (b.inCode.length) {
    parts.push(h('div', { class: 'also-from in-code', 'data-in-code': true },
      h('span', { class: 'field-label' }, b.inCodeTitle),
      h('ul', { class: 'plain-list' }, b.inCode.map((p) => h('li', { 'data-defect': p.id },
        h('span', { class: 'mono', title: p.id }, p.short), ': ', rich(p.reason),
        p.where ? h('span', { class: 'block mono step-sub' }, `at ${p.where}: ${p.quote}`) : null)))));
  }
  return parts;
}

function neededBody(b) {
  const parts = [];
  for (const item of b.items) {
    parts.push(h('div', { class: 'recommendation', 'data-recommendation': item.defect },
      h('div', { class: 'field-head' }, h('span', { class: 'field-label' }, `For defect ${item.short}`),
        h('span', { class: `confirmed${item.isConfirmed ? ' is-confirmed' : ' is-unconfirmed'}`, 'data-confirmed': String(item.isConfirmed) },
          item.isConfirmed ? 'confirmed' : 'not confirmed')),
      h('span', { class: 'muted' }, rich(item.plausible)),
      rows(item.rows.map(([k, v]) => [k, v, false])),
      h('span', { class: 'step-sub' }, item.confirmed),
      item.carried ? h('span', { class: 'muted step-sub' }, item.carried) : null));
  }
  for (const u of b.unobtained) {
    parts.push(h('div', { class: 'recommendation unobtained', 'data-unobtained': u.defect },
      h('div', { class: 'field-head' }, h('span', { class: 'field-label' }, `For defect ${u.short}`),
        h('span', { class: 'confirmed is-unobtained' }, 'asked for, none obtained')),
      h('span', { class: 'muted' }, `Stored reason: ${u.reason}`)));
  }
  if (b.none) parts.push(h('p', { class: 'muted' }, b.none));
  return parts;
}

const BODIES = { 1: originBody, 2: statedBody, 3: defectsBody, 4: ratingBody, 5: coverageBody, 6: neededBody };

function stepCard(step, last) {
  const body = step.body
    ? BODIES[step.n](step.body)
    : [h('p', { class: 'step-off-note' }, h('strong', {}, `${step.stateLabel}. `), step.note)];
  if (step.body && step.note) body.unshift(h('p', { class: 'muted' }, step.note));
  return h('div', { class: `step state-${step.state}${step.attention ? ' needs-attention' : ''}`, 'data-step': step.n, 'data-state': step.state },
    h('div', { class: 'rail', 'aria-hidden': 'true' }, h('span', { class: 'num' }, String(step.n)), last ? null : h('span', { class: 'line' })),
    h('section', { class: 'card' },
      h('div', { class: 'card-head' }, h('h2', {}, h('span', { class: 'visually-hidden' }, `Step ${step.n}: `), step.title),
        sourceLine(step.source)),
      h('div', { class: 'card-body' }, body)));
}

export async function renderObligation(screen, params) {
  const detail = await getJSON(
    `/api/runs/${encodeURIComponent(params.id)}/obligations/${encodeURIComponent(params.oid)}`,
  );
  const view = format(detail);
  document.title = `${detail.obligation_id} · run ${detail.run_id.slice(0, 8)} · acceptance`;
  screen.append(head(view.header));
  const chain = h('div', { class: 'chain' });
  view.steps.forEach((s, i) => chain.append(stepCard(s, i === view.steps.length - 1)));
  screen.append(chain);
  screen.append(h('div', { class: 'chain-raw' }, rawToggle(detail, 'Everything above, as JSON')));
}

// --- the list ---------------------------------------------------------------------

const LIST_COLUMNS = 'minmax(220px, 2.4fr) 150px 170px 140px 120px';

export async function renderObligations(screen, params) {
  const listing = await getJSON(`/api/runs/${encodeURIComponent(params.id)}/obligations`);
  const view = formatList(listing);
  document.title = `obligations · run ${listing.run_id.slice(0, 8)} · acceptance`;
  screen.append(h('section', { class: 'run-head' }, h('div', { class: 'run-head-top' },
    h('div', { class: 'run-head-title' },
      h('div', { class: 'run-crumb' }, link('/runs', 'Runs'), ' / ', link(view.crumb.runHref, view.crumb.run), ' / obligations'),
      h('h1', {}, view.title),
      view.note ? h('p', { class: 'stage-purpose' }, view.note) : null))));
  const headRow = h('div', { class: 'table-row table-head', role: 'row', style: { gridTemplateColumns: LIST_COLUMNS } },
    h('span', {}, 'Obligation'), h('span', {}, 'Type'), h('span', {}, 'Rating'),
    h('span', {}, 'Killed of listed'), h('span', {}, 'Coverage'));
  const body = view.rows.map((r) => h('a', {
    class: 'table-row obligation-row', role: 'row', href: r.href, 'data-link': true, 'data-obligation': r.id,
    style: { gridTemplateColumns: LIST_COLUMNS },
  },
  h('span', { class: 'cell-stack' }, h('span', { class: 'mono cell-title' }, r.id), h('span', { class: 'cell-sub' }, rich(r.description))),
  h('span', { class: 'mono cell-sub' }, r.type),
  h('span', {}, rating(r.rating)),
  h('span', { class: 'mono' }, r.killed),
  h('span', { class: 'mono' }, r.coverage)));
  screen.append(h('section', { class: 'panel', 'data-obligations': true },
    h('div', { class: 'table-frame' }, h('div', { role: 'table', style: { minWidth: '820px' } }, headRow,
      body.length ? body : h('div', { class: 'table-empty' }, 'This run holds no obligations.')))));
  if (view.questions.length) {
    screen.append(h('section', { class: 'panel', 'data-questions': true },
      h('div', { class: 'panel-head' }, `Open questions: ${view.questions.length}`),
      h('div', { class: 'panel-body' }, h('ul', { class: 'plain-list' }, view.questions.map(questionItem)))));
  }
}
