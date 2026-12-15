// What the Stage screen says, from one `StageDetail` of the read layer
// (`acceptance.runs.StageDetail`, the structure `acceptance run <id> --stage
// <name> --json` prints). Pure functions with no DOM, so tests can run them on
// their own; `acceptance.runs_text.render_stage` prints the same sections for
// the terminal.
//
// Stored words (a step's name, a reason, a decision, a verdict's cause, an
// obligation's type) are shown as stored. A figure the record does not hold is
// left out, never estimated.

import { money } from './runs-format.js';
import { count, duration } from './run-format.js';

// --- small formats ----------------------------------------------------------

export function percent(share) {
  if (share === null || share === undefined) return null;
  return `${(share * 100).toFixed(1)}%`;
}

export function stagePath(runId, name) {
  return `/runs/${encodeURIComponent(runId)}/stages/${encodeURIComponent(name)}`;
}

export function callPath(runId, key) {
  return `/runs/${encodeURIComponent(runId)}/calls/${encodeURIComponent(key)}`;
}

function counted(c) {
  return c ? `${count(c.count)} ${c.noun}` : '';
}

// A stored control value: `null` is shown as "none", everything else as is.
function controlValue(value) {
  return value === null || value === undefined ? 'none' : String(value);
}

export function controls(c) {
  return Object.keys(c).sort().map((name) => `${name} ${controlValue(c[name])}`).join(' · ');
}

// "snake_case_name" → "snake case name", for a field label.
export function label(key) {
  return String(key).replace(/_/g, ' ');
}

// What a call was asked about, in one line: "whole mandate", or its items'
// ids, the first three and a count of the rest.
export function subjects(s) {
  if (!s) return '';
  const parts = [];
  if (s.whole) parts.push(`whole ${s.whole}`);
  const ids = (s.items || []).map((item) => item.id);
  parts.push(...ids.slice(0, 3));
  if (ids.length > 3) parts.push(`+${ids.length - 3} more`);
  return parts.join(', ');
}

// The subject filter's choices: every item a call was asked about, and every
// whole input, each with how many calls name it.
export function subjectChoices(calls) {
  const seen = new Map();
  const add = (id, text) => {
    const entry = seen.get(id) || { id, text, calls: 0 };
    entry.calls += 1;
    seen.set(id, entry);
  };
  for (const call of calls) {
    const s = call.subjects;
    if (!s) continue;
    if (s.whole) add(`whole:${s.whole}`, `whole ${s.whole}`);
    for (const item of s.items || []) add(`${item.kind}:${item.id}`, `${item.kind} ${item.id}`);
  }
  return [...seen.values()];
}

function callNames(call, id) {
  const s = call.subjects;
  if (!s) return false;
  if (s.whole && `whole:${s.whole}` === id) return true;
  return (s.items || []).some((item) => `${item.kind}:${item.id}` === id);
}

// --- the header -------------------------------------------------------------

export function header(detail) {
  const runId = detail.run_id;
  const view = detail.stage;
  const neighbour = (name, n) => (name
    ? { name, n, href: stagePath(runId, name) }
    : null);
  return {
    crumb: {
      run: `run ${runId.slice(0, 8)}`,
      runHref: `/runs/${encodeURIComponent(runId)}`,
      position: detail.position ? `step ${detail.position} of ${detail.steps}` : 'not in the run’s step record',
    },
    title: detail.name,
    purpose: detail.purpose || 'This version of the tool has no description of this step.',
    kind: view ? view.line.kind : null,
    status: view ? view.line.status : null,
    previous: neighbour(detail.previous, detail.position ? detail.position - 1 : null),
    next: neighbour(detail.next, detail.position ? detail.position + 1 : null),
    figures: figures(detail),
  };
}

// The figures under the header. Each is a field of the StageDetail; one that
// the record does not hold is left out.
export function figures(detail) {
  const view = detail.stage;
  const out = [];
  if (!view) return out;
  const line = view.line;
  const usage = view.usage;
  out.push({ key: 'wall', label: 'wall', value: duration(line.seconds) });
  const calls = usage.provider_calls + usage.replayed_calls;
  if (!calls) return out;
  const at = detail.figures.max_concurrent;
  const atOnce = at && at > 1 ? `, ${count(at)} at once` : '';
  if (line.call_seconds !== null && line.call_seconds !== undefined) {
    out.push({ key: 'calls-time', label: 'in calls', value: `${duration(line.call_seconds)}${atOnce}` });
  } else if (line.recorded_call_seconds !== null && line.recorded_call_seconds !== undefined) {
    out.push({
      key: 'calls-time',
      label: 'in calls when recorded',
      value: duration(line.recorded_call_seconds),
    });
  }
  const tokens = [`${count(usage.prompt_tokens)} in`, `${count(usage.completion_tokens)} out`];
  if (usage.reasoning_tokens !== null && usage.reasoning_tokens !== undefined) {
    tokens.push(`${count(usage.reasoning_tokens)} reasoning`);
  }
  out.push({ key: 'tokens', label: 'tokens', value: tokens.join(' · ') });
  const cached = percent(detail.figures.cached_share);
  if (cached !== null) out.push({ key: 'cached', label: 'cached', value: cached });
  const spent = money(usage.run_spend_usd);
  const recorded = money(usage.evidence_cost_usd);
  out.push({
    key: 'spent',
    label: 'spent',
    value: recorded === spent ? spent : `${spent} · ${recorded} when recorded`,
  });
  if (usage.models.length) out.push({ key: 'model', label: 'model', value: usage.models.join(' · ') });
  // The run record holds the controls each call ran under, as the provider
  // applied them; what the request asked for is only in the recordings, which
  // the Call screen shows. A control applied as none was not sent.
  const applied = detail.figures.controls.map(controls);
  if (applied.length) out.push({ key: 'controls', label: 'controls applied', value: applied.join('; ') });
  return out;
}

// --- given ------------------------------------------------------------------

export function given(detail) {
  const runId = detail.run_id;
  const line = detail.stage ? detail.stage.line : null;
  const inputs = detail.given.map((g) => ({
    stage: g.stage,
    from: g.position ? `from ${g.position} ${g.stage}` : `from ${g.stage}`,
    href: stagePath(runId, g.stage),
    what: g.skipped_because ? `did nothing: ${g.skipped_because}` : counted(g.produced),
  }));
  const readsPrior = detail.given.some((g) => g.stage === 'prior run lookup');
  let reused = null;
  if (detail.reused.length) {
    reused = {
      text: `${count(detail.reused.length)} reused from an earlier review rather than asked again`,
      items: detail.reused.map((r) => ({
        kind: r.kind,
        id: r.id,
        from: r.carried_from ? `established against ${r.carried_from}` : '',
      })),
    };
  } else if (readsPrior) {
    reused = { text: 'None reused from an earlier review: everything was produced in this run.', items: [] };
  }
  return {
    // What the step counted as given, in the panel's title; each input below
    // is one earlier step's output, so the count is not a row of its own.
    title: line && line.given ? `Given: ${counted(line.given)}` : 'Given',
    inputs,
    none: inputs.length ? '' : 'This step read no earlier step’s output.',
    reused,
    heldBack: detail.held_back.map((h) => ({ id: h.obligation_id, reason: h.reason })),
  };
}

// --- produced: the tailored views -------------------------------------------

export function viewFor(detail) {
  if (!detail.output) return 'none';
  const name = detail.name;
  if (name === 'unit classification') return 'units';
  if (name === 'synthesis') return 'obligations';
  if (name === 'defect enumeration') return 'defects';
  if (name === 'defect-to-test pair mapping') return 'pairs';
  return 'generic';
}

function flatten(text) {
  return String(text).split(/\s+/).filter(Boolean).join(' ').replace(/^- /, '');
}

function claimLine(claim) {
  return { id: claim.id, line: claim.line, text: flatten(claim.span.text) };
}

// Unit classification: claims, unsure units, and units set aside as
// background, each with the model's reason as stored.
export function units(output) {
  const claimsByUnit = new Map((output.claims || []).map((c) => [c.unit_id, c]));
  const item = (u) => {
    const claim = claimsByUnit.get(u.id);
    return {
      id: u.id,
      claim: claim ? claim.id : null,
      line: u.line,
      heading: u.heading || '',
      text: flatten(u.span.text),
      decision: u.decision,
      reason: u.reason,
      undecided: !u.decided,
    };
  };
  const all = output.units || [];
  const groups = [
    { key: 'feeds', title: 'Claims', note: 'Units the model said state something the change must do.' },
    {
      key: 'unsure',
      title: 'Unsure',
      note: 'Units the model could not place. They feed claims, and are the first place to look '
        + 'when a claim turns out to be noise.',
    },
    { key: 'background', title: 'Set aside as background', note: 'Units the model said the change owes nothing to.' },
  ].map((g) => {
    const items = all.filter((u) => u.decision === g.key).map(item);
    // A heading is named on the first unit under it in a group, not repeated.
    items.forEach((it, i) => { it.showHeading = i === 0 || items[i - 1].heading !== it.heading; });
    return { ...g, items };
  });
  const undecided = all.filter((u) => !u.decided).length;
  const parts = groups.map((g) => `${count(g.items.length)} ${g.title.toLowerCase()}`);
  return {
    summary: `${count(all.length)} units: ${parts.join(' · ')}`,
    undecided: undecided
      ? `${count(undecided)} unit(s) were not decided exactly once by the model, and feed claims by default.`
      : '',
    groups: groups.filter((g) => g.items.length),
  };
}

function obligationTags(o) {
  const tags = [o.type, o.explicit ? 'explicit' : 'entailed', o.required_evidence];
  if (o.satisfied_by_absence) tags.push('satisfied by absence');
  if (o.importance) tags.push(o.importance);
  return tags;
}

// Synthesis: each obligation with the claims it cites; then the claims no
// obligation cites, with and without a reason.
export function obligations(output, claims) {
  const byId = new Map(claims.map((c) => [c.id, c]));
  const items = (output.obligations || []).map((o) => ({
    id: o.id,
    tags: obligationTags(o),
    description: o.description,
    lookFor: o.observable_behavior,
    claims: (o.claims || []).map((ref) => (byId.has(ref.id)
      ? claimLine(byId.get(ref.id))
      : { id: ref.id, line: null, text: '' })),
  }));
  const cited = new Set(items.flatMap((o) => o.claims.map((c) => c.id)));
  const reasons = new Map((output.uncited || []).map((u) => [u.claim_id, u.reason]));
  const declined = [];
  for (const [id, reason] of reasons) {
    if (cited.has(id)) continue;
    const claim = byId.get(id);
    declined.push({ ...(claim ? claimLine(claim) : { id, line: null, text: '' }), reason });
  }
  const silent = claims.filter((c) => !cited.has(c.id) && !reasons.has(c.id)).map(claimLine);
  return { items, declined, silent };
}

// What later steps did to one defect, from its trace. Each verdict's own
// `kills` decides it: a test that fails on the defect killed it.
export function outcome(trace) {
  if (trace.verdicts.some((v) => v.kills)) return 'killed';
  // The mutation stage found the delivered code already has it (#524).
  if ((trace.attempts || []).some((a) => a.outcome === 'already_present')) return 'already in the code';
  if (trace.verdicts.length) return 'survived';
  return 'not judged';
}

function verdictText(v) {
  const judged = [v.judged_by ? `judged by ${v.judged_by}` : '', v.carried_from ? `carried from ${v.carried_from}` : '']
    .filter(Boolean).join(', ');
  return {
    test: v.test_id,
    result: v.kills ? 'fails on it' : 'passes with it',
    kills: v.kills,
    judged,
    reason: v.reason || '',
  };
}

// Defect enumeration: defects by obligation, each with what later steps did
// to it. An obligation with a survived defect is open by default.
export function defects(output, traces) {
  const byObligation = new Map(traces.map((t) => [t.obligation_id, t]));
  const rows = (output.defect_sets || []).map((set) => {
    const trace = byObligation.get(set.obligation_id);
    const traced = new Map((trace ? trace.defects : []).map((d) => [d.defect.id, d]));
    const items = set.defects.map((d) => {
      const t = traced.get(d.id) || { verdicts: [], unjudged: [], attempts: [], recommendations: [] };
      return {
        id: d.id,
        short: shortId(d.id, set.obligation_id),
        type: d.type,
        description: d.description,
        outcome: outcome(t),
        verdicts: t.verdicts.map(verdictText),
        unjudged: t.unjudged.map((u) => ({ test: u.test_id, cause: u.cause, reason: u.reason })),
        mutation: t.attempts.map((a) => a.outcome),
        recommended: t.recommendations.length,
      };
    });
    const tally = (o) => items.filter((i) => i.outcome === o).length;
    return {
      obligation: set.obligation_id,
      reason: set.reason || '',
      carried: set.carried_from || '',
      defects: items.length,
      killed: tally('killed'),
      inCode: tally('already in the code'),
      survived: tally('survived'),
      notJudged: tally('not judged'),
      open: false,
      items,
    };
  });
  // The first obligation with a survived defect is open: the thing to look at.
  const first = rows.find((r) => r.survived > 0);
  if (first) first.open = true;
  return { rows, total: rows.reduce((n, r) => n + r.defects, 0) };
}

// Pair judgement and pair mapping: the verdicts by defect and test, then the
// pairs left unjudged with their stored cause, then unusable answers.
export function pairs(output, traces) {
  const defectInfo = new Map();
  for (const t of traces) {
    for (const d of t.defects) defectInfo.set(d.defect.id, { obligation: t.obligation_id, description: d.defect.description });
  }
  const groups = new Map();
  const group = (id) => {
    if (!groups.has(id)) {
      const info = defectInfo.get(id) || { obligation: '', description: '' };
      groups.set(id, { defect: id, ...info, verdicts: [], unjudged: [] });
    }
    return groups.get(id);
  };
  for (const v of output.verdicts || []) group(v.defect_id).verdicts.push(verdictText(v));
  for (const u of output.unjudged || []) group(u.defect_id).unjudged.push({ test: u.test_id, cause: u.cause, reason: u.reason });
  const rows = [...groups.values()].map((g) => ({
    ...g,
    short: shortId(g.defect, g.obligation),
    fails: g.verdicts.filter((v) => v.kills).length,
    passes: g.verdicts.filter((v) => !v.kills).length,
  }));
  // The defects under the obligation each belongs to, in the order first seen.
  const byObligation = new Map();
  for (const row of rows) {
    if (!byObligation.has(row.obligation)) byObligation.set(row.obligation, []);
    byObligation.get(row.obligation).push(row);
  }
  const verdicts = (output.verdicts || []).length;
  const fails = (output.verdicts || []).filter((v) => v.kills).length;
  const unjudged = (output.unjudged || []).length;
  return {
    summary: `${count(verdicts)} pair verdicts: ${count(fails)} fail on their defect, `
      + `${count(verdicts - fails)} pass · ${count(unjudged)} pairs not judged`,
    rows,
    groups: [...byObligation.entries()].map(([obligation, defects]) => ({ obligation, defects })),
    unusable: (output.unusable_answers || []).map((u) => JSON.stringify(u)),
  };
}

// A defect's id without its obligation's prefix ("usage-table/d1" → "d1"),
// for display under that obligation; the full id stays on the item.
export function shortId(id, obligation) {
  return obligation && id.startsWith(`${obligation}/`) ? id.slice(obligation.length + 1) : id;
}

// How many of a list are drawn before the rest is folded away.
export const SHOWN = 3;

// --- produced: the generic viewer ------------------------------------------

// The fields that name an item, in the order one is chosen as its title.
const TITLE_KEYS = ['id', 'name', 'obligation_id', 'defect_id', 'test_id', 'claim_id', 'path', 'identifier', 'stage', 'label'];

export function itemTitle(value) {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return '';
  const key = TITLE_KEYS.find((k) => typeof value[k] === 'string' && value[k]);
  return key ? value[key] : '';
}

// A typed value as a tree the screen draws: {kind: 'text'|'empty'|'list'|
// 'fields', ...}. Every field is kept; an empty one says so.
export function tree(value, skip = null) {
  if (value === null || value === undefined) return { kind: 'empty', text: 'none' };
  if (Array.isArray(value)) {
    if (!value.length) return { kind: 'empty', text: 'none' };
    if (value.every((v) => v === null || typeof v !== 'object')) {
      return { kind: 'text', text: value.map((v) => (v === null ? 'none' : String(v))).join(', ') };
    }
    return {
      kind: 'list',
      items: value.map((v) => {
        const title = itemTitle(v);
        // The field shown as the item's title is not repeated among its fields.
        const key = title ? TITLE_KEYS.find((k) => v[k] === title) : null;
        return { title, value: tree(v, key) };
      }),
    };
  }
  if (typeof value === 'object') {
    const keys = Object.keys(value).filter((k) => k !== skip);
    if (!keys.length) return { kind: 'empty', text: 'none' };
    return { kind: 'fields', fields: keys.map((k) => ({ key: k, label: label(k), value: tree(value[k]) })) };
  }
  if (typeof value === 'boolean') return { kind: 'text', text: value ? 'yes' : 'no' };
  if (value === '') return { kind: 'empty', text: 'empty' };
  return { kind: 'text', text: String(value), long: String(value).includes('\n') };
}

// True when a tree holds nothing but empty fields.
export function isEmpty(node) {
  if (node.kind === 'empty') return true;
  if (node.kind === 'fields') return node.fields.every((f) => isEmpty(f.value));
  return false;
}

// --- produced ---------------------------------------------------------------

export function produced(detail) {
  const line = detail.stage ? detail.stage.line : null;
  const view = viewFor(detail);
  const title = line && line.produced ? `Produced: ${counted(line.produced)}` : 'Produced';
  const out = { view, title };
  if (view === 'none') {
    out.none = 'This step saved no output.';
    return out;
  }
  const output = detail.output.output;
  if (view === 'units') out.units = units(output);
  else if (view === 'obligations') out.obligations = obligations(output, detail.claims);
  else if (view === 'defects') out.defects = defects(output, detail.traces);
  else if (view === 'pairs') out.pairs = pairs(output, detail.traces);
  else out.tree = tree(output);
  out.empty = view === 'generic' ? isEmpty(out.tree) : false;
  const observed = [...(detail.output.partitions || []), ...(detail.output.prefilters || [])];
  out.observed = observed.length ? tree({ partitions: detail.output.partitions, prefilters: detail.output.prefilters }) : null;
  return out;
}

// --- calls ------------------------------------------------------------------

export const PAGE = 50;

function tokens(call, name) {
  const v = call.usage ? call.usage[name] : undefined;
  return typeof v === 'number' ? v : null;
}

// One call as the table draws it, with the raw numbers kept for sorting.
export function callRow(call, runId) {
  const live = call.served_from === 'provider';
  const time = live ? call.seconds : call.recorded_seconds;
  const prompt = tokens(call, 'prompt_tokens');
  const cached = tokens(call, 'cached_tokens');
  return {
    // Calls are numbered from 1 in the run's order (`index` counts from 0).
    n: call.index + 1,
    key: call.key,
    about: subjects(call.subjects),
    label: call.stage,
    live,
    answered: live ? 'live' : 'replayed',
    tokensIn: prompt,
    tokensOut: tokens(call, 'completion_tokens'),
    cached: cached === null || !prompt ? null : cached / prompt,
    time: time === null || time === undefined ? null : time,
    timeNote: live ? '' : 'when recorded',
    spend: tokens(call, 'cost_usd'),
    href: callPath(runId, call.key),
  };
}

export const SORTS = {
  order: { label: 'call order', value: (r) => r.n },
  time: { label: 'time', value: (r) => r.time ?? -1 },
  in: { label: 'tokens in', value: (r) => r.tokensIn ?? -1 },
  out: { label: 'tokens out', value: (r) => r.tokensOut ?? -1 },
  spend: { label: 'spend', value: (r) => r.spend ?? -1 },
};

// The rows on one page, after filtering and sorting. `state` is
// { answered: 'all'|'live'|'replayed', subject: id|'', sort, descending, page }.
export function callPage(detail, state) {
  const rows = detail.calls
    .filter((c) => state.answered === 'all'
      || (state.answered === 'live') === (c.served_from === 'provider'))
    .filter((c) => !state.subject || callNames(c, state.subject))
    .map((c) => callRow(c, detail.run_id));
  const sort = SORTS[state.sort] || SORTS.order;
  const sign = state.descending ? -1 : 1;
  rows.sort((a, b) => sign * (sort.value(a) - sort.value(b)) || a.n - b.n);
  const pages = Math.max(1, Math.ceil(rows.length / PAGE));
  const page = Math.min(Math.max(0, state.page || 0), pages - 1);
  const shown = rows.slice(page * PAGE, page * PAGE + PAGE);
  const longest = Math.max(0, ...rows.map((r) => r.time || 0));
  return {
    total: rows.length,
    page,
    pages,
    range: rows.length ? `${count(page * PAGE + 1)}–${count(page * PAGE + shown.length)} of ${count(rows.length)}` : 'none',
    rows: shown.map((r) => ({
      ...r,
      tokensInText: r.tokensIn === null ? '—' : count(r.tokensIn),
      tokensOutText: r.tokensOut === null ? '—' : count(r.tokensOut),
      cachedText: percent(r.cached) ?? '—',
      timeText: duration(r.time),
      timePct: longest ? (100 * (r.time || 0)) / longest : 0,
      spendText: r.spend === null ? '—' : money(r.spend),
      keyText: `${r.key.slice(0, 8)}…`,
    })),
  };
}

export function calls(detail) {
  const all = detail.calls;
  if (!all.length) return null;
  const live = all.filter((c) => c.served_from === 'provider').length;
  return {
    title: `Model calls: ${count(all.length)}`,
    sub: `${count(live)} live · ${count(all.length - live)} replayed`,
    subjects: subjectChoices(all),
    labels: [...new Set(all.map((c) => c.stage))],
  };
}

// --- the screen -------------------------------------------------------------

export function screen(detail) {
  const line = detail.stage ? detail.stage.line : null;
  const skipped = line && line.skipped_because ? line.skipped_because : '';
  return {
    header: header(detail),
    skipped,
    notInRecord: line ? '' : 'The run’s step record has no line for this step: it never ran in this run, '
      + 'or the run was recorded before steps were timed.',
    given: given(detail),
    produced: produced(detail),
    calls: calls(detail),
  };
}

// Stored prose split into plain runs and `code` runs. A code run's text is
// what sits between its two backticks: the marks only say "set in code".
export function spans(text) {
  return String(text).split(/(`[^`\n]+`)/).filter(Boolean).map((part) => (
    part.length > 2 && part.startsWith('`') && part.endsWith('`')
      ? { code: true, text: part.slice(1, -1) }
      : { code: false, text: part }));
}
