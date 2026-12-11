// What the Report tab says, from the read layer's `ReportView`
// (`/api/runs/<id>/report`, `acceptance.runs.Runs.report`). Pure functions with
// no DOM, so tests can run them on their own.
//
// A `check` run shows its stored review, read as `report.render_report` reads
// it. Stored values (the verdict, each rating, each coverage status, each tier,
// each limitation, each rationale) are shown exactly as stored and never
// rephrased; the words `render_report` puts beside them (a rating's
// denominator, "not required — <reason>") come from the read layer, which gets
// them from `render_report`'s own functions. A positive verdict is only ever
// shown as stored (`no_material_gaps`) with its limitation beside it.
//
// A `decompose` run shows its obligation breakdown instead, with the same parts
// `acceptance decompose` prints.

import { obligationPath, TIERS } from './obligation-format.js';
import { stagePath } from './stage-format.js';

// --- the tab a run opens on ---------------------------------------------------

export const TABS = Object.freeze(['pipeline', 'graph', 'report']);

// `{run, stored}`: the run's record and the tab last chosen for runs of its
// command in this browser (or null). A run that did not complete opens on
// Pipeline whatever was chosen; otherwise the choice wins, and with none a
// check opens on Report and anything else on Pipeline.
export function openingTab({ run, stored }) {
  if (run.status !== 'completed') return 'pipeline';
  if (TABS.includes(stored)) return stored;
  return run.command === 'check' ? 'report' : 'pipeline';
}

// --- small formats ----------------------------------------------------------

function plural(n, one, many) {
  return `${n} ${n === 1 ? one : (many || `${one}s`)}`;
}

// The tiers from lowest to highest, by the names `render_report` prints.
export const TIER_ORDER = Object.freeze(Object.keys(TIERS).sort().map((k) => TIERS[k]));

export function ladder(tier) {
  const at = TIER_ORDER.indexOf(tier);
  return { label: tier || 'none', filled: TIER_ORDER.map((_, i) => at >= 0 && i <= at) };
}

// The pattern each verdict is drawn with. Only `no_material_gaps` is drawn as
// good; the uncertain verdicts get the dashed "?" pattern, never good or bad.
const VERDICT_STATES = {
  no_material_gaps: 'ok',
  incomplete: 'warn',
  needs_clarification: 'unknown',
  unable_to_determine: 'unknown',
  needs_non_code_review: 'unknown',
};

// A stored rating's badge: its pattern, and its label as stored.
export function rating(o) {
  if (!o.requires_tests) return { state: 'no-test', label: 'not required' };
  if (!o.evidence_class) return { state: 'not-rated', label: 'unclassified' };
  return { state: o.evidence_class.replace(/_/g, '-'), label: o.evidence_class };
}

// Splits stored text into plain parts and links on each obligation id it
// names, so a rationale's ids open the Obligation screen.
export function linked(text, ids, runId) {
  if (!text) return [];
  const sorted = [...ids].sort((a, b) => b.length - a.length);
  if (!sorted.length) return [{ text }];
  const escaped = sorted.map((id) => id.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
  const pattern = new RegExp(`(?<![\\w-])(${escaped.join('|')})(?![\\w-])`, 'g');
  const parts = [];
  let last = 0;
  for (const match of text.matchAll(pattern)) {
    if (match.index > last) parts.push({ text: text.slice(last, match.index) });
    parts.push({ text: match[1], id: match[1], href: obligationPath(runId, match[1]) });
    last = match.index + match[1].length;
  }
  if (last < text.length) parts.push({ text: text.slice(last) });
  return parts;
}

// --- a check run: the review ------------------------------------------------

function tally(obligations) {
  const order = ['strongly_supported', 'partially_supported', 'nominally_supported', 'unsupported',
    'indeterminate', 'requires_other_evidence', 'no_plausible_defect', 'unclassified', 'not required'];
  const counts = new Map();
  for (const o of obligations) {
    const r = rating(o);
    counts.set(r.label, (counts.get(r.label) || { label: r.label, state: r.state, n: 0 }));
    counts.get(r.label).n += 1;
  }
  const known = order.filter((k) => counts.has(k)).map((k) => counts.get(k));
  const rest = [...counts.keys()].filter((k) => !order.includes(k)).map((k) => counts.get(k));
  const all = [...known, ...rest];
  const total = obligations.length;
  return all.map((c) => ({ ...c, pct: total ? (c.n / total) * 100 : 0, text: `${c.n} ${c.label}` }));
}

function verdictPanel(review, runId, ids) {
  const verdict = review.verdict;
  const positive = verdict === 'no_material_gaps';
  const coverage = review.mandate_coverage;
  return {
    // `render_report` prints INDETERMINATE when no verdict was stored.
    label: verdict || 'no verdict stored',
    state: verdict ? (VERDICT_STATES[verdict] || 'unknown') : 'unknown',
    positive,
    // The bound a positive result is held to, beside it: the lowest tier any
    // obligation owed a test reached.
    lowestTier: positive ? ladder(review.lowest_tier) : null,
    rationale: linked(review.rationale || '', ids, runId),
    limitations: review.limitations,
    coverage: review.mandate_coverage_lines,
    background: coverage ? coverage.background_units : 0,
    tally: tally(review.obligations),
    // Shown with the verdict when it is the reason for it.
    questions: verdict === 'needs_clarification'
      ? review.open_questions.filter((q) => !q.question.resolved).map((q) => question(q, runId))
      : [],
  };
}

function items(o) {
  const list = [];
  let n = 0;
  if (o.requires_code) for (const ref of o.coverage_refs) list.push({ n: `${o.number}.${++n}`, text: ref, kind: 'code' });
  if (o.requires_tests) for (const test of o.test_evidence) list.push({ n: `${o.number}.${++n}`, text: test, kind: 'test' });
  return list;
}

function codeEvidence(o) {
  if (!o.requires_code) return { status: null, text: o.not_required };
  const status = o.coverage_status || 'unclassified';
  let text = '';
  if (o.coverage_refs.length) text = plural(o.coverage_refs.length, 'code ref');
  else if (o.examined) text = o.examined;
  else text = '(no corresponding change)';
  return { status, text };
}

function testEvidence(o) {
  if (!o.requires_tests) return { rating: rating(o), text: o.not_required };
  let text = o.denominator;
  if (!o.test_evidence.length) text = text ? `${text}. (no mapped test)` : '(no mapped test)';
  return { rating: rating(o), text };
}

function recommendation(o, runId) {
  const r = o.recommendation;
  if (!r) return null;
  return {
    defect: r.defect_id,
    rows: [
      ['recommended test', r.criterion],
      ['inputs', r.required_inputs],
      ['detects', r.plausible_defect],
    ],
    href: obligationPath(runId, o.id),
    command: `acceptance recommendation --criterion ${r.obligation_id}`,
  };
}

function obligationRow(o, runId) {
  const notes = [];
  if (o.carried_forward_from) {
    notes.push(`carried forward from ${o.carried_forward_from.slice(0, 8)} — not re-derived for this head`);
  }
  const unknown = o.requires_tests && o.evidence_class === 'indeterminate';
  return {
    n: o.number,
    id: o.id,
    href: obligationPath(runId, o.id),
    description: o.description,
    claims: o.claims.map((c) => (c.line ? `${c.id} (line ${c.line})` : c.id)).join(', '),
    code: codeEvidence(o),
    test: testEvidence(o),
    tier: o.requires_tests ? ladder(o.achieved_evidence_tier) : null,
    items: items(o),
    recommendation: recommendation(o, runId),
    unobtained: o.unobtained
      ? { defect: o.unobtained.defect_id, text: 'NOT OBTAINED — no prescription was produced', why: o.unobtained.reason }
      : null,
    indeterminate: unknown
      ? 'Indeterminate is a result of its own, not a pass or a fail: the review could not decide '
        + `this rating. The Obligation screen shows which of its ${plural(o.enumerated_defects, 'listed defect')} were left unsettled.`
      : null,
    escalation: o.escalation_candidate,
    notes,
  };
}

const FINDING_STAGE_NOTE = 'the step that decided it';

function finding(f, runId) {
  const stored = f.finding;
  const tier = TIERS[stored.evidence_tier] || String(stored.evidence_tier);
  const drill = f.obligation_id
    ? { href: obligationPath(runId, f.obligation_id), text: `Obligation screen: ${f.obligation_id}`, kind: 'obligation' }
    : f.stage
      ? { href: stagePath(runId, f.stage), text: `${FINDING_STAGE_NOTE}: ${f.stage}`, kind: 'stage' }
      : null;
  return {
    type: stored.type,
    severity: stored.severity,
    tier,
    disposition: stored.disposition,
    risky: stored.risky === true,
    riskRationale: stored.risk_rationale,
    description: stored.description,
    refs: stored.links.map((l) => l.ref),
    action: stored.recommended_action,
    uncertainty: stored.uncertainty,
    printed: f.printed,
    printedNote: f.printed ? 'printed by check' : 'not printed by check today',
    drill,
  };
}

export function question(q, runId) {
  const stored = q.question;
  const where = q.line ? `line ${q.line} of the task file` : null;
  return {
    id: stored.id,
    state: stored.resolved ? 'resolved' : 'open',
    label: stored.resolved ? 'resolved' : 'open',
    importance: stored.importance,
    where,
    question: stored.question,
    rationale: stored.resolution_rationale || '',
    href: stagePath(runId, 'open-question judgment'),
  };
}

// Sections longer than this start folded.
export const FOLD_AT = 8;

function section(s) {
  return { ...s, folded: s.lines.length > FOLD_AT };
}

export function reviewScreen(view) {
  const runId = view.run_id;
  const review = view.review;
  const ids = review.obligations.map((o) => o.id);
  const unrequested = review.findings.filter((f) => f.finding.type === 'unrequested_change').length;
  const unprinted = review.findings.filter((f) => !f.printed).length;
  return {
    kind: 'review',
    verdict: verdictPanel(review, runId, ids),
    obligations: review.obligations.map((o) => obligationRow(o, runId)),
    findings: {
      rows: review.findings.map((f) => finding(f, runId)),
      summary: review.findings.length
        ? `${plural(review.findings.length, 'finding')}, most important first. `
          + `${plural(unrequested, 'unrequested change')}${unprinted ? `; ${unprinted} not printed by check today` : ''}.`
        : 'No findings. Unrequested changes: (none)',
    },
    questions: {
      rows: review.open_questions.map((q) => question(q, runId)),
      summary: review.open_questions.length
        ? `${review.open_questions.filter((q) => !q.question.resolved).length} open, `
          + `${review.open_questions.filter((q) => q.question.resolved).length} resolved`
        : 'none raised for this mandate',
    },
    sections: review.sections.map(section),
    printed: review.printed,
  };
}

// --- a decompose run: the breakdown ------------------------------------------

function bracket(o) {
  const parts = [`${o.type}/${o.explicit ? 'explicit' : 'entailed'}`, o.required_evidence];
  if (o.satisfied_by_absence) parts.push('satisfied by absence');
  return `[${parts.join(', ')}]`;
}

function unit(u) {
  return { id: u.id, line: u.line, heading: u.heading, text: u.text, reason: u.reason || '(none given)', decided: u.decided };
}

// The headline `acceptance decompose` prints first (`cli.render_synthesis`).
export function headline(b) {
  const merged = b.synthesized - b.obligations.length;
  return `Obligations: ${b.obligations.length} from ${b.claims.length} claim(s)`
    + (merged ? ` (${merged} merged as duplicates)` : '')
    + `; ${b.background.length} unit(s) set aside as background`;
}

export function breakdownScreen(view) {
  const runId = view.run_id;
  const b = view.breakdown;
  const claims = new Map(b.claims.map((c) => [c.id, c]));
  const uncited = b.claims.filter((c) => !c.cited_by.length).map((c) => c.id);
  return {
    kind: 'breakdown',
    headline: headline(b),
    uncitedNote: uncited.length ? `Claims cited by none: ${uncited.join(', ')}.` : 'Claims cited by none: none.',
    map: {
      claims: b.claims.map((c) => ({ id: c.id, line: c.line, text: c.text, citedBy: c.cited_by })),
      obligations: b.obligations.map((o) => ({ id: o.id, href: obligationPath(runId, o.id), claims: o.claims })),
    },
    obligations: b.obligations.map((o) => ({
      id: o.id,
      href: obligationPath(runId, o.id),
      bracket: bracket(o),
      description: o.description,
      lookFor: o.observable_behavior,
      claims: o.claims.map((id) => {
        const c = claims.get(id);
        return c ? { id, line: c.line, text: c.text } : { id, line: null, text: '(not in the saved claims)' };
      }),
    })),
    declined: b.declined.map((d) => ({ id: d.claim_id, reason: d.reason, claim: claims.get(d.claim_id) || null })),
    silent: b.silent.map((id) => ({ id, claim: claims.get(id) || null })),
    background: b.background.map(unit),
    unsure: b.unsure.map(unit),
    undecided: b.undecided.map(unit),
    sources: b.sources,
    unitsHref: stagePath(runId, 'unit classification'),
  };
}

export function screen(view) {
  if (view.review) return reviewScreen(view);
  if (view.breakdown) return breakdownScreen(view);
  return { kind: 'missing', text: view.missing || 'This run holds nothing to report.' };
}
