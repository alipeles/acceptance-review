// What the Obligation screen and the run's obligation list say, from the read
// layer's `ObligationView` and `ObligationList` (`acceptance run <id>
// --obligation <id> --json`, and `--obligation` with no id). Pure functions
// with no DOM, so tests can run them on their own; `acceptance.obligation_text`
// prints the same sections for the terminal.
//
// Stored values (a rating, a coverage status, a cause, a reason, a tier) are
// shown as stored. A figure the record does not hold is left out, never
// estimated. A tier is shown only where a verdict stored one.

import { count } from './run-format.js';
import { callPath, shortId, stagePath } from './stage-format.js';

// --- small formats ----------------------------------------------------------

export function obligationPath(runId, id) {
  return `/runs/${encodeURIComponent(runId)}/obligations/${encodeURIComponent(id)}`;
}

export function listPath(runId) {
  return `/runs/${encodeURIComponent(runId)}/obligations`;
}

// `acceptance.evidence_tier.EvidenceTier`, by value, as `runs.tier_name` names it.
export const TIERS = Object.freeze({
  1: 'builder-claim',
  2: 'static',
  3: 'coverage-confirmed',
  4: 'defect-killed',
  5: 'ci-confirmed',
});

export function tierName(tier) {
  if (tier === null || tier === undefined) return null;
  return typeof tier === 'number' ? TIERS[tier] || String(tier) : String(tier);
}

// What each tier means, said once beside it.
const TIER_NOTES = {
  static: 'predicted by reading the test, not by running it',
  'defect-killed': 'observed: the edit was verified and the tests were run against it',
};

const KIND_LABELS = {
  local: 'local, no model',
  model: 'model calls',
  'sandboxed tests': 'tests run in the sandbox',
};

function plural(n, one, many) {
  return n === 1 ? one : many;
}

// --- the verdict box --------------------------------------------------------

function survivors(detail) {
  return detail.defects.filter((d) => d.state === 'survived');
}

function unknowns(detail) {
  return detail.defects.filter((d) => d.state === 'unknown');
}

function inCodeCount(detail) {
  return detail.defects.filter((d) => d.state === 'in_code').length;
}

// `1 killed · 4 already in the code`: killed always, survived unless a defect
// is in the code and none survived, the rest only when present.
export function tally(states) {
  const n = (s) => states.filter((x) => x === s).length;
  const parts = [`${count(n('killed'))} killed`];
  if (n('in_code')) parts.push(`${count(n('in_code'))} already in the code`);
  if (n('survived') || !n('in_code')) parts.push(`${count(n('survived'))} survived`);
  if (n('unknown')) parts.push(`${count(n('unknown'))} unknown`);
  return parts.join(' · ');
}

// Where the mutation stage's repair edit would change the code, and the lines
// it would change; empty when it gave no repair.
function presentAt(a) {
  const r = a.repair;
  if (!r) return { reason: a.reason || '', where: '', quote: '' };
  const lines = r.start_line === r.end_line ? `line ${r.start_line}` : `lines ${r.start_line}-${r.end_line}`;
  const quote = r.original.split('\n').map((l) => l.trim()).filter(Boolean).join(' / ');
  return { reason: a.reason || '', where: `${r.path} ${lines}`, quote };
}

// The obligation's defects the delivered code already has (#524), each with
// the reason the mutation stage stored and the lines it rests on.
export function inCode(detail) {
  const traces = new Map(detail.trace.defects.map((t) => [t.defect.id, t]));
  const found = [];
  for (const d of detail.defects) {
    if (d.state !== 'in_code') continue;
    for (const a of traces.get(d.defect_id).attempts) {
      if (a.outcome !== 'already_present') continue;
      found.push({ id: d.defect_id, short: shortId(d.defect_id, detail.obligation_id), ...presentAt(a) });
    }
  }
  return found;
}

// The rating in one box: its stored value, and one sentence saying what it
// rests on. `state` picks the box's pattern; each state has its own.
export function verdict(detail) {
  const o = detail.obligation;
  const rating = detail.rating ? detail.rating.evidence_class : null;
  if (detail.command === 'decompose') {
    return { state: 'not-rated', label: 'not rated', text: 'A decompose run rates nothing. A check run lists the ways it could break and rates it.' };
  }
  if (o && (o.required_evidence === 'code_only' || o.required_evidence === 'neither')) {
    return {
      state: 'no-test',
      label: 'owed no test',
      text: `Evidence owed: ${o.required_evidence}. ${o.required_evidence_reason || ''}`.trim(),
    };
  }
  if (!rating) return { state: 'not-rated', label: 'not rated', text: 'This run saved no rating for it.' };
  const n = detail.rating.enumerated_defects;
  const c = detail.rating.covered_defects;
  const s = survivors(detail).length;
  const u = unknowns(detail).length;
  const i = inCodeCount(detail);
  const recommended = detail.recommendations.length;
  let text;
  if (rating === 'strongly_supported') {
    text = `Tests catch all ${count(n)} of the defects listed for it.`;
  } else if (rating === 'partially_supported') {
    const rest = [];
    if (i) rest.push(`${count(i)} ${plural(i, 'is', 'are')} already in the code`);
    if (s) rest.push(`${count(s)} ${plural(s, 'survives', 'survive')}`);
    if (u) rest.push(`${count(u)} ${plural(u, 'is', 'are')} unknown`);
    text = `Tests catch ${count(c)} of the ${count(n)} defects listed for it. ${rest.join(' and ')}`;
    text += recommended ? `, and ${plural(recommended, 'a test is', 'tests are')} recommended.` : '.';
  } else if (rating === 'indeterminate' && u) {
    text = `None of the ${count(n)} defects listed for it is known to be caught, and ${count(u)} `
      + `${plural(u, 'was', 'were')} never answered.`;
  } else if (rating === 'unsupported') {
    text = `No test catches any of the ${count(n)} defects listed for it.`;
  } else {
    text = detail.support ? detail.support.explanation : `Stored as ${rating}.`;
  }
  return { state: rating.replace(/_/g, '-'), label: rating, text };
}

// --- the header -------------------------------------------------------------

export function header(detail) {
  const runId = detail.run_id;
  const o = detail.obligation;
  const nav = (id, side) => (id ? { id, href: obligationPath(runId, id), side } : null);
  return {
    crumb: {
      run: `${detail.command || 'run'} ${runId.slice(0, 8)}`,
      runHref: `/runs/${encodeURIComponent(runId)}`,
      list: 'obligations',
      listHref: listPath(runId),
      position: detail.position ? `obligation ${detail.position} of ${detail.total}` : 'obligation',
    },
    title: o ? o.description : detail.obligation_id,
    id: detail.obligation_id,
    verdict: verdict(detail),
    previous: nav(detail.previous, 'previous'),
    next: nav(detail.next, 'next'),
  };
}

// --- one step's source line --------------------------------------------------

function source(step, runId) {
  const calls = step.calls.map((c) => ({
    number: c.number,
    href: callPath(runId, String(c.number)),
    text: step.calls.length === 1 ? 'open the call' : `call ${c.number}`,
  }));
  return {
    stage: step.position ? `${step.position} ${step.stage}` : step.stage,
    // No link to a step the run never reached: its page would hold nothing.
    stageHref: step.position ? stagePath(runId, step.stage) : null,
    kind: KIND_LABELS[step.kind] || step.kind || '',
    calls,
  };
}

// --- the six steps ----------------------------------------------------------

function originStep(detail) {
  const o = detail.obligation;
  const where = detail.task_path || 'the task';
  if (detail.claims.length) {
    return {
      claims: detail.claims.map((c) => ({
        id: c.id,
        where: `line ${c.line} of ${where}, word for word`,
        text: c.span.text,
      })),
      spans: [],
    };
  }
  return {
    claims: [],
    spans: o ? o.source_spans.map((s) => ({ where: `characters ${s.start}–${s.end} of ${where}`, text: s.text })) : [],
  };
}

function statedStep(detail) {
  const o = detail.obligation;
  if (!o) return { rows: [], alsoFrom: [], questions: [] };
  const runId = detail.run_id;
  const rows = [
    ['states', o.description, false],
    ['look for', o.observable_behavior, false],
    ['type', [o.type, o.explicit ? 'explicit' : 'entailed', o.importance].join(' · '), true],
    ['evidence owed', o.required_evidence + (o.required_evidence_reason ? `: ${o.required_evidence_reason}` : ''), false],
  ];
  if (o.satisfied_by_absence) rows.push(['satisfied by', 'absence: work not done', false]);
  const shared = detail.shared_claims.filter((s) => s.obligations.length);
  const alsoFrom = shared.map((s) => ({
    claim: s.claim_id,
    text: `${s.claim_id} supports ${count(s.obligations.length)} more ${plural(s.obligations.length, 'obligation', 'obligations')}:`,
    obligations: s.obligations.map((id) => ({ id, href: obligationPath(runId, id) })),
  }));
  return {
    rows,
    alsoFrom,
    alsoNone: shared.length ? '' : 'No other obligation cites its claims.',
    from: detail.obligation_from ? `As the run last saved it, in ${detail.obligation_from}.` : '',
    questions: detail.open_questions.map(question),
  };
}

export function question(q) {
  return {
    id: q.id,
    question: q.question,
    state: q.resolved ? 'resolved' : 'open',
    label: q.resolved ? 'open question, resolved' : 'open question, not resolved',
    rationale: q.resolved && q.resolution_rationale ? q.resolution_rationale : '',
    importance: q.importance,
  };
}

const STATE_LABELS = {
  killed: 'killed',
  in_code: 'already in the code',
  survived: 'survived',
  unknown: 'unknown',
};

export function stateLabel(state) {
  return STATE_LABELS[state] || state;
}

const STATE_NOTES = {
  killed: 'a test fails on it',
  in_code: 'the delivered code has this defect; no test could kill it',
  survived: 'no test fails on it',
  unknown: 'a pair was offered to the judge and never answered, so it is neither caught nor missed',
};

function attemptLine(a) {
  if (a.outcome === 'killed' || a.outcome === 'survived') {
    const failing = a.killing_tests.length ? `; failing: ${a.killing_tests.join(', ')}` : '';
    const ran = `${count(a.tests_run.length)} ${plural(a.tests_run.length, 'test', 'tests')} run`;
    const verified = a.verified
      ? 'the edit was verified to make the defect true'
      : 'the edit was not verified to make the defect true, so this is not counted as evidence';
    return {
      kind: 'edit',
      how: 'An edit was built and the tests run against it',
      result: a.outcome,
      text: `${ran}${failing}; ${verified}.`,
    };
  }
  if (a.outcome === 'already_present') {
    const at = presentAt(a);
    return {
      kind: 'in-code',
      how: 'The code was read and found to have it already',
      result: 'already in the code',
      text: [at.reason, at.where ? `At ${at.where}: ${at.quote}` : ''].filter(Boolean).join(' '),
    };
  }
  return {
    kind: 'no-edit',
    how: 'No edit was run against it',
    result: a.outcome,
    text: a.reason || '',
  };
}

function verdictLine(v) {
  const tier = tierName(v.tier);
  const by = [];
  if (v.judged_by) by.push(`judged by ${v.judged_by}`);
  if (v.jev_probability !== null && v.jev_probability !== undefined) by.push(`Jev's probability ${v.jev_probability}`);
  if (v.carried_from) by.push(`carried from ${v.carried_from}`);
  return {
    kind: 'verdict',
    how: tier === 'static' ? 'The test was read against it' : 'The test was run against the edit',
    test: v.test_id,
    result: v.kills ? 'fails on it' : 'passes with it',
    kills: v.kills,
    tier,
    text: [by.join(', '), v.reason].filter(Boolean).join(' · '),
  };
}

function unjudgedLine(u) {
  return {
    kind: 'unjudged',
    how: 'Paired with a test, never judged',
    test: u.test_id,
    result: `not judged: ${u.cause}`,
    cause: u.cause,
    text: u.reason || '',
  };
}

function defectsStep(detail) {
  const runId = detail.run_id;
  const traces = new Map(detail.trace.defects.map((t) => [t.defect.id, t]));
  const rows = detail.defects.map((d) => {
    const t = traces.get(d.defect_id);
    const defect = t.defect;
    const checks = [
      ...t.attempts.map(attemptLine),
      ...t.verdicts.map(verdictLine),
      ...t.unjudged.map(unjudgedLine),
    ];
    return {
      id: d.defect_id,
      short: shortId(d.defect_id, detail.obligation_id),
      type: defect.type,
      description: defect.description,
      state: d.state,
      stateLabel: stateLabel(d.state),
      stateNote: STATE_NOTES[d.state] || '',
      tier: d.tier,
      tierText: d.tier || 'no tier: no verdict was stored',
      tierNote: d.tier ? TIER_NOTES[d.tier] || '' : '',
      caughtBy: d.caught_by,
      checks,
      none: checks.length ? '' : 'No test was paired with it, and no edit was run against it.',
      calls: d.calls.map((g) => ({
        stage: g.position ? `${g.position} ${g.stage}` : g.stage,
        stageHref: stagePath(runId, g.stage),
        links: g.calls.map((c) => ({ number: c.number, href: callPath(runId, String(c.number)), text: `call ${c.number}` })),
      })),
    };
  });
  const set = detail.trace.defect_set;
  const states = detail.defects.map((d) => d.state);
  return {
    summary: `${count(rows.length)} ${plural(rows.length, 'defect', 'defects')} listed: ${tally(states)}`,
    empty: set && !set.defects.length ? `None listed. The reason stored: ${set.reason}` : '',
    carried: set && set.carried_from ? `Reused from an earlier review, established against ${set.carried_from}.` : '',
    execution: detail.execution
      ? `Execution tier (${detail.execution.run ? 'tests run' : 'tests not run'}), stored reason: ${detail.execution.reason}`
      : '',
    rows,
  };
}

function ratingStep(detail) {
  const s = detail.support;
  const o = detail.obligation;
  const rating = detail.rating ? detail.rating.evidence_class : null;
  const out = {
    rating,
    counts: '',
    explanation: s ? s.explanation : '',
    rules: detail.rules.map((r) => ({ when: r.when, gives: r.gives, applies: r.applies })),
    gap: '',
    tier: detail.rating && detail.rating.achieved_evidence_tier ? detail.rating.achieved_evidence_tier : '',
    tierNote: '',
    prior: '',
    priorState: '',
    mismatch: '',
  };
  if (out.tier) out.tierNote = TIER_NOTES[out.tier] || '';
  if (s && s.enumerated) {
    const parts = [`${count(s.covered)} of ${count(s.enumerated)} killed`];
    if (s.unknown) parts.push(`${count(s.unknown)} unknown`);
    out.counts = parts.join(', ');
  } else if (detail.rating && detail.rating.enumerated_defects) {
    out.counts = `${count(detail.rating.covered_defects)} of ${count(detail.rating.enumerated_defects)} killed`;
  }
  const open = detail.defects.filter((d) => d.state !== 'killed');
  if (rating && rating !== 'strongly_supported' && open.length) {
    const names = open.map((d) => `${shortId(d.defect_id, detail.obligation_id)} (${stateLabel(d.state)})`);
    out.gap = `strongly_supported needs every listed defect killed. Not killed: ${names.join(', ')}.`;
  }
  if (s && o && o.evidence_class && s.evidence_class !== o.evidence_class) {
    out.mismatch = `Support derivation gave ${s.evidence_class}; the run's last copy of the obligation holds ${o.evidence_class}. A later step changed it.`;
  }
  const p = detail.prior;
  if (p) {
    if (!p.found) {
      out.priorState = 'unknown';
      out.prior = `Not compared: this run continues ${p.run_id}, which is not in this runs folder or holds no obligation with this id.`;
    } else if (p.changed) {
      out.priorState = 'changed';
      out.prior = `Changed. In the continued run ${p.run_id} it was ${p.evidence_class || 'not rated'}`
        + `${p.enumerated_defects ? ` (${count(p.covered_defects)} of ${count(p.enumerated_defects)} killed)` : ''}.`;
    } else {
      out.priorState = 'same';
      out.prior = `The same as in the continued run ${p.run_id}: ${p.evidence_class || 'not rated'}.`;
    }
  }
  return out;
}

function coverageStep(detail) {
  const c = detail.coverage;
  if (!c) return { rows: [] };
  const rows = [['status', c.status, true]];
  if (c.diff_refs.length) rows.push(['cites', c.diff_refs.map((r) => `${r.file} ${r.hunk_header}`).join('\n'), true]);
  if (c.scope_examined.length) {
    rows.push(['scope examined', c.scope_examined.map((r) => `${r.file} ${r.hunk_header}`).join('\n'), true]);
  }
  rows.push(['reason', c.rationale, false]);
  return {
    rows,
    inCodeTitle: 'Defects the delivered code already has (step 3)',
    inCode: inCode(detail),
  };
}

function neededStep(detail) {
  const items = detail.recommendations.map((r) => {
    const rec = r.recommendation;
    const rows = [
      ['inputs', rec.required_inputs],
      ['boundary', rec.boundary_conditions],
      ['expect', rec.expected_output],
    ];
    if (rec.required_assertions.length) rows.push(['assert', rec.required_assertions.join('; ')]);
    rows.push(['conventions', rec.repo_conventions]);
    return {
      defect: rec.defect_id,
      short: shortId(rec.defect_id, detail.obligation_id),
      plausible: rec.plausible_defect,
      rows,
      carried: r.carried ? 'Carried from the prior review rather than asked for in this run.' : '',
      confirmed: r.confirmed
        ? 'Confirmed: the recommended test was run against the defect and caught it.'
        : 'Not confirmed. Nothing in this run has run the recommended test against the defect.',
      isConfirmed: r.confirmed,
    };
  });
  const unobtained = detail.unobtained.map((u) => ({
    defect: u.defect_id,
    short: shortId(u.defect_id, detail.obligation_id),
    reason: u.reason,
  }));
  let none = '';
  if (!items.length && !unobtained.length) {
    none = detail.defects.length && detail.defects.every((d) => d.state === 'killed')
      ? 'Nothing: a test catches every listed defect.'
      : 'No recommendation was saved for this obligation.';
  }
  return { items, unobtained, none };
}

const BODIES = {
  1: originStep,
  2: statedStep,
  3: defectsStep,
  4: ratingStep,
  5: coverageStep,
  6: neededStep,
};

export function steps(detail) {
  return detail.steps.map((step) => {
    const shown = step.state === 'shown';
    return {
      n: step.n,
      title: step.title,
      state: step.state.replace(/ /g, '-'),
      stateLabel: step.state === 'not applicable' ? 'Does not apply' : step.state === 'not in record' ? 'Not in this run’s record' : '',
      note: step.note || '',
      source: source(step, detail.run_id),
      body: shown ? BODIES[step.n](detail) : null,
      // The step that needs attention: a survived or unknown defect, or a
      // recommendation still to act on.
      attention: shown && ((step.n === 3 && detail.defects.some((d) => d.state !== 'killed'))
        || (step.n === 6 && (detail.recommendations.length > 0 || detail.unobtained.length > 0))),
    };
  });
}

export function screen(detail) {
  return { header: header(detail), steps: steps(detail) };
}

// --- the run's obligation list ----------------------------------------------

export function listRow(line, runId, command) {
  let rating;
  if (command === 'decompose') rating = { state: 'not-rated', label: 'not rated' };
  else if (line.required_evidence === 'code_only' || line.required_evidence === 'neither') {
    rating = { state: 'no-test', label: 'owed no test' };
  } else if (line.evidence_class) rating = { state: line.evidence_class.replace(/_/g, '-'), label: line.evidence_class };
  else rating = { state: 'not-rated', label: 'not rated' };
  const killed = line.enumerated_defects
    ? `${count(line.covered_defects)} of ${count(line.enumerated_defects)}`
      + (line.unknown_defects ? ` · ${count(line.unknown_defects)} unknown` : '')
    : '—';
  return {
    id: line.id,
    href: obligationPath(runId, line.id),
    description: line.description,
    type: line.type,
    rating,
    killed,
    coverage: line.coverage_status || '—',
  };
}

export function list(listing) {
  const runId = listing.run_id;
  return {
    crumb: {
      run: `${listing.command} ${runId.slice(0, 8)}`,
      runHref: `/runs/${encodeURIComponent(runId)}`,
    },
    title: `${count(listing.obligations.length)} ${plural(listing.obligations.length, 'obligation', 'obligations')}`,
    note: listing.command === 'decompose'
      ? 'A decompose run states obligations and stops: none is rated, and no code is read.'
      : '',
    rows: listing.obligations.map((line) => listRow(line, runId, listing.command)),
    questions: listing.open_questions.map(question),
  };
}
