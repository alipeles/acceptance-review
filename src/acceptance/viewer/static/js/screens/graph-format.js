// What the Graph tab draws, from the read layer's `RunGraph`
// (`/api/runs/<id>/graph`, `acceptance.runs.Runs.graph`). Pure functions with
// no DOM, so tests can run them under Node.
//
// Every node and line comes from the graph as returned. This module computes
// where each one goes, which colour each line takes, and what the bottom panel
// says about a node; it decides no status of its own. Positions depend on the
// graph alone, so the same run always draws the same picture.
//
// Statuses, each with a colour, a second cue that survives greyscale, and
// words on the node (#451's decision 5):
//   supported            plain white, thin border       tone `plain`
//   weak evidence        amber, hatched                 tone `weak`
//   not addressed        red, thick solid border        tone `missing`
//   needs a person or    dashed outline                 tone `undecided`
//   undecided
// A defect is caught (plain), survives (amber, hatched) or was not judged
// (dashed). A line from a shortfall back to the task text takes the
// shortfall's colour; where two meet, red wins over amber and amber over
// dashed. The line from an obligation to a defect that survives is amber.

import { callPath } from './call-format.js';
import { obligationPath } from './obligation-format.js';
import { stagePath } from './stage-format.js';

// `open`: the keys of the gaps whose steps are unhidden (#488), kept in the URL
// beside the pin so an opened view can be linked and reloaded.
// `unfold`: the obligations whose defects are unfolded, also in the URL.
// `hidden`: whether the task text unit classification read as background is
// hidden (#511), kept as `?background=hidden`.
export function graphPath(runId, pin = null, open = [], unfold = [], hidden = false) {
  const base = `/runs/${encodeURIComponent(runId)}/graph`;
  const query = [];
  if (open.length) query.push(`open=${open.map(encodeURIComponent).join(',')}`);
  if (unfold.length) query.push(`unfold=${unfold.map(encodeURIComponent).join(',')}`);
  if (hidden) query.push('background=hidden');
  if (pin) query.push(`pin=${encodeURIComponent(pin)}`);
  return query.length ? `${base}?${query.join('&')}` : base;
}

// Whether a `?background=` value hides the background task text.
export function backgroundHidden(value) {
  return value === 'hidden';
}

// --- the heading and the decision on each task text box (#511) -----------------
//
// Each piece of task text sits under the nearest heading above it
// (`MandateUnit.heading`), and unit classification decided whether it feeds a
// claim or is background. Both are on the box, the decision first because its
// words are short and the heading can be long: "background · Context · line 7".
//
// A piece whose heading is Context is marked: a violet bar down its left edge,
// and "Context" in its words. A claim built from such a piece carries the same
// bar and starts "from Context", so a Context sentence can be followed into an
// obligation. Context is the heading the task file parser reads as background
// (`task_file.py::_CONTEXT`); unit classification reads every piece anyway, so
// a Context sentence can still feed a claim, which is what the mark shows.
//
// The heading saved is the nearest one only, with no level, so a piece under a
// sub-heading inside Context (`### Measured`) is not marked.

const CONTEXT_HEADINGS = new Set(['context']);

export function underContext(heading) {
  return typeof heading === 'string' && CONTEXT_HEADINGS.has(heading.trim().toLowerCase());
}

// Short, so the heading after them still fits on the box.
const BOX_DECISION_WORDS = { feeds: 'feeds a claim', unsure: 'unsure', background: 'background' };

function boxDecision(u) {
  if (!u.decided) return 'feeds, by default';
  return BOX_DECISION_WORDS[u.decision] || u.decision;
}

// Unit classification's decision on each task text node, by node id.
function unitsByNode(graph) {
  return Object.fromEntries((graph.steps.task_text_to_claims || []).map((u) => [u.node_id, u]));
}

// The ids of the task text nodes under Context, and of the claims built from them.
export function contextIds(graph) {
  const ids = new Set(graph.nodes.filter((n) => n.kind === 'task_text' && underContext(n.heading)).map((n) => n.id));
  for (const e of graph.edges) if (e.field === 'Claim.unit_id' && ids.has(e.source)) ids.add(e.target);
  return ids;
}

// The task text nodes unit classification read as background.
export function backgroundIds(graph) {
  const units = unitsByNode(graph);
  return graph.nodes.filter((n) => n.kind === 'task_text' && units[n.id] && units[n.id].decision === 'background')
    .map((n) => n.id);
}

// The graph with the background task text left out, and any line to it.
function withoutBackground(graph) {
  const gone = new Set(backgroundIds(graph));
  if (!gone.size) return graph;
  return {
    ...graph,
    nodes: graph.nodes.filter((n) => !gone.has(n.id)),
    edges: graph.edges.filter((e) => !gone.has(e.source) && !gone.has(e.target)),
  };
}

// Node size and spacing, in CSS pixels. GAP leaves room between two columns
// for the button that unhides the steps there (#488).
export const SIZE = Object.freeze({ width: 184, height: 46, rowGap: 10, gap: 92 });

// --- the steps between two columns (#488) -------------------------------------
//
// Steps are grouped by the gap they sit in, not by the code's phases
// (`stages.py::PHASES`): the "requirement" phase spans the first two gaps, and
// "coverage and scope" sits between no two columns, because those steps only
// decide an obligation's status, which is the node's colour.
//
// A gap's button counts the columns pressing it inserts, one per step drawn.
//
// Decision 1 of #488, open-question resolution. It is the third step between
// claims and obligations, but its output is the final Obligations column
// itself, so it gets no column of its own: the button says "+ 2 steps" and
// inserts synthesis and obligation linking. While that gap is open, an
// obligation open-question judgment added (`from_open_questions`) is marked in
// the Obligations column, and its claims join it directly, since no draft or
// linked obligation stands between them. A column of its own would repeat
// every added obligation beside itself and say nothing more. Task file parsing
// is the same case in the first gap: its output is the task text column, so
// the first gap inserts one column, unit classification.
//
// Decision 2 of #488, defects to tests. Decided on the 22 real `check` runs in
// sample-invoice, of which the largest (0e2281b9e5f37289) has 31 defects, 7
// tests found and 167 pairs judged, 25 of them catching. Only the pair
// judgement is drawn, as one node per pair judged to catch:
// - test discovery's output is every test found, which is the Tests column
//   itself (joined tests plus the three grouped nodes), so a column of it
//   would repeat the Tests column;
// - the sandboxed test runs saved no verdict and set no test aside in any of
//   the 22 runs, and what they set aside is already the Tests column's
//   "set aside" group; their observed catches, when there are any, are drawn
//   in the pair judgement column, marked as observed;
// - a node per judged pair would be 167 nodes for that run. A pair judged not
//   to catch draws no line, so only the catches (25) are drawn, and the column
//   heading counts the rest.
export const GAPS = Object.freeze([
  {
    key: 'text-claims',
    between: ['task_text', 'claim'],
    title: 'Task text to claims',
    steps: [{ key: 'unit', stage: 'unit classification', title: 'Unit classification' }],
  },
  {
    key: 'claims-obligations',
    between: ['claim', 'obligation'],
    title: 'Claims to obligations',
    steps: [
      { key: 'draft', stage: 'synthesis', title: 'Synthesis' },
      { key: 'linked', stage: 'obligation linking', title: 'Obligation linking' },
    ],
  },
  {
    key: 'obligations-defects',
    between: ['obligation', 'defect'],
    title: 'Obligations to defects',
    steps: [],
    stage: 'defect enumeration',
    about: 'One step sits here, defect enumeration. It turns each obligation into the defects '
      + 'a test ought to catch, and its output is the Defects column itself, so there is '
      + 'nothing to unhide.',
  },
  {
    key: 'defects-tests',
    between: ['defect', 'test'],
    title: 'Defects to tests',
    steps: [{ key: 'catch', stage: 'defect-to-test pair mapping', title: 'Pair judgement' }],
    note: 'Test discovery and the sandboxed test runs are not drawn as columns: what test '
      + 'discovery found is the Tests column, and the tests the sandboxed runs set aside are '
      + 'its "set aside" group.',
  },
]);

const STEP_DATA = {
  'text-claims': (g) => g.steps.task_text_to_claims,
  'claims-obligations': (g) => g.steps.claims_to_obligations,
  'defects-tests': (g) => g.steps.defects_to_tests,
};

// What a gap offers on this run: `toggle` (a button that unhides its steps),
// `about` (a button that says in the panel why nothing is hidden), `missing`
// (the run saved no output for its steps) or `none` (the gap does not apply,
// as the last two do not on a `decompose` run).
export function gapOffer(graph, key) {
  const gap = GAPS.find((g) => g.key === key);
  if (!gap) return 'none';
  const applies = graph.command === 'check' || COLUMN_INDEX[gap.between[1]] < 3;
  if (!applies || !graph.nodes.length) return 'none';
  if (!gap.steps.length) return 'about';
  const data = STEP_DATA[key](graph);
  return data === null || data === undefined ? 'missing' : 'toggle';
}

// The open gaps named in a `?open=` value that this run can open, in order.
export function openGaps(graph, value) {
  const named = new Set(String(value || '').split(',').map((s) => s.trim()).filter(Boolean));
  return GAPS.filter((g) => named.has(g.key) && gapOffer(graph, g.key) === 'toggle').map((g) => g.key);
}

export function gapId(key) {
  return `gap:${key}`;
}

export const COLUMNS = Object.freeze([
  { key: 'task_text', title: 'Task text' },
  { key: 'claim', title: 'Claims' },
  { key: 'obligation', title: 'Obligations' },
  { key: 'defect', title: 'Defects' },
  { key: 'test', title: 'Tests' },
]);

const COLUMN_INDEX = Object.fromEntries(COLUMNS.map((c, i) => [c.key, i]));

const OBLIGATION_TONES = {
  supported: 'plain',
  weak_evidence: 'weak',
  not_addressed: 'missing',
  needs_person_or_undecided: 'undecided',
};

export const OBLIGATION_WORDS = Object.freeze({
  supported: 'supported',
  weak_evidence: 'weak evidence',
  not_addressed: 'not addressed',
  needs_person_or_undecided: 'needs a person or undecided',
});

const DEFECT_TONES = { caught: 'plain', survives: 'weak', not_judged: 'undecided' };

// Where two shortfalls' colours meet on one line, the higher rank wins.
const RANK = { plain: 0, undecided: 1, weak: 2, missing: 3 };

const GROUPS = {
  judged_catches_none: {
    tone: 'plain',
    label: (n) => `${plural(n, 'test catches', 'tests catch')} no defect`,
    sub: 'judged, and catch nothing',
    about: 'Test discovery found these tests, and each was judged against the defects. '
      + 'None was judged to catch any of them. On its own that is not a shortfall in an obligation.',
  },
  set_aside: {
    tone: 'undecided',
    label: (n) => `${plural(n, 'test', 'tests')} set aside`,
    sub: 'failed as delivered, or could not run',
    about: 'These tests failed against the code as delivered, or could not be run in the sandbox, '
      + 'so no conclusion rests on them.',
  },
  never_judged: {
    tone: 'undecided',
    label: (n) => `${plural(n, 'test', 'tests')} never judged`,
    sub: 'not judged against any defect',
    about: 'These tests were found but never judged against a defect, so nothing is known about what '
      + 'they catch. This is undecided: not a pass and not a failure.',
  },
};

function plural(n, one, many) {
  return `${n} ${n === 1 ? one : many}`;
}

function testFile(testId) {
  const at = testId.indexOf('::');
  return at >= 0 ? testId.slice(0, at) : '';
}

function edgeId(e) {
  return `${e.source}>${e.target}`;
}

export function groupId(kind) {
  return `group:${kind}`;
}

// --- the tones -------------------------------------------------------------

export function nodeTone(node) {
  // A step's own output is tinted so it reads as intermediate; a merge is
  // marked in a stronger tint of the same colour.
  if (node.kind === 'step') return node.merged ? 'merge' : 'step';
  if (node.kind === 'obligation' && node.status) return OBLIGATION_TONES[node.status] || 'plain';
  if ((node.kind === 'defect' || node.kind === 'fold') && node.status) return DEFECT_TONES[node.status] || 'plain';
  return 'plain';
}

// Each line's tone. A shortfall colours every line upstream of it, back to the
// task text; the line from an obligation to a defect that survives is amber.
export function edgeTones(graph) {
  const byId = Object.fromEntries(graph.nodes.map((n) => [n.id, n]));
  const into = {};
  for (const e of graph.edges) (into[e.target] = into[e.target] || []).push(e);
  const tones = {};
  const raise = (e, tone) => {
    const id = edgeId(e);
    if (!tones[id] || RANK[tone] > RANK[tones[id]]) tones[id] = tone;
  };
  for (const node of graph.nodes) {
    if (node.kind !== 'obligation') continue;
    const tone = nodeTone(node);
    if (tone === 'plain') continue;
    const seen = new Set([node.id]);
    const queue = [node.id];
    while (queue.length) {
      const at = queue.pop();
      for (const e of into[at] || []) {
        raise(e, tone);
        if (!seen.has(e.source)) { seen.add(e.source); queue.push(e.source); }
      }
    }
  }
  for (const e of graph.edges) {
    const source = byId[e.source];
    const target = byId[e.target];
    if (source && target && source.kind === 'obligation' && (target.kind === 'defect' || target.kind === 'fold')
      && target.status === 'survives') raise(e, 'weak');
  }
  for (const e of graph.edges) if (!tones[edgeId(e)]) tones[edgeId(e)] = 'plain';
  return tones;
}

// --- what each node says ---------------------------------------------------

// `info`: `units`, unit classification's decision by node id, and `context`,
// the ids marked as from Context (#511).
function nodeText(node, graph, info) {
  const out = graph.edges.filter((e) => e.source === node.id).length;
  const into = graph.edges.filter((e) => e.target === node.id).length;
  switch (node.kind) {
    case 'task_text': {
      const u = info.units[node.id];
      const parts = [
        ...(u ? [boxDecision(u)] : []),
        node.heading || 'no heading',
        ...(node.line ? [`line ${node.line}`] : []),
      ];
      return { sub: parts.join(' · '), mono: false };
    }
    case 'claim': {
      const sub = node.line ? `${node.ref} · line ${node.line}` : node.ref;
      return { sub: info.context.has(node.id) ? `from Context · ${sub}` : sub, mono: false };
    }
    case 'obligation':
      return {
        sub: node.status ? OBLIGATION_WORDS[node.status] || node.status : `cites ${plural(into, 'claim', 'claims')}`,
        mono: true,
      };
    case 'defect':
      if (node.status === 'caught') return { sub: `caught by ${plural(out, 'test', 'tests')}`, mono: false };
      if (node.status === 'survives') return { sub: 'survives, no test catches it', mono: false };
      return { sub: 'not judged', mono: false };
    case 'test':
      return {
        sub: node.set_aside_reason ? `set aside: ${node.set_aside_reason}` : testFile(node.ref) || 'test',
        mono: true,
      };
    case 'step':
    case 'fold':
      return { sub: node.sub, mono: !!node.mono };
    default:
      return { sub: '', mono: false };
  }
}

const KIND_WORDS = {
  task_text: 'task text',
  claim: 'claim',
  obligation: 'obligation',
  defect: 'defect',
  test: 'test',
  group: 'tests, grouped',
  step: 'step output',
  fold: 'defects, folded',
};

// --- unhiding the steps (#488) -------------------------------------------------

const DECISION_WORDS = { feeds: 'feeds a claim', unsure: 'unsure, feeds a claim', background: 'background' };

export function stepColumn(stepKey) {
  return `step:${stepKey}`;
}

function stepNode(stepKey, ref, fields) {
  return {
    id: `step:${stepKey}:${ref}`,
    kind: 'step',
    step: stepKey,
    column: stepColumn(stepKey),
    ref,
    mono: false,
    merged: false,
    ...fields,
  };
}

function edge(source, target, field, stage) {
  return { source, target, field, stage };
}

// Unit classification: one node per piece that feeds a claim, with its
// decision and reason, and one node for every piece read as background.
function unitStep(graph, nodes, edges, stage) {
  const units = graph.steps.task_text_to_claims;
  const has = new Set(nodes.map((n) => n.id));
  const background = units.filter((u) => u.decision === 'background');
  const added = [];
  const lines = [];
  for (const u of units) {
    if (u.decision === 'background') continue;
    const words = DECISION_WORDS[u.decision] || u.decision;
    const node = stepNode('unit', u.unit_id, {
      label: u.reason ? short(u.reason) : words,
      text: u.reason || words,
      sub: u.decided ? `${words} · line ${u.line}` : `${words}, by default · line ${u.line}`,
      stage,
      unit: u,
    });
    added.push(node);
    if (has.has(u.node_id)) lines.push(edge(u.node_id, node.id, 'UnitDecision', stage));
    for (const e of edges) {
      if (e.field === 'Claim.unit_id' && e.source === u.node_id) lines.push(edge(node.id, e.target, 'Claim.unit_id', stage));
    }
  }
  // Left out while the background task text is hidden (#511).
  if (background.some((u) => has.has(u.node_id))) {
    const first = background[0].line;
    const last = background[background.length - 1].line;
    const node = stepNode('unit', 'background', {
      label: `${plural(background.length, 'background piece', 'background pieces')}`,
      text: 'Each of these pieces was read as background: it states no requirement, so no claim was taken from it.',
      sub: first === last ? `line ${first}, no claim taken` : `lines ${first} to ${last}, no claim taken`,
      stage,
      units: background,
    });
    added.push(node);
    for (const u of background) if (has.has(u.node_id)) lines.push(edge(u.node_id, node.id, 'UnitDecision', stage));
  }
  return {
    nodes: added,
    drop: (e) => e.field === 'Claim.unit_id',
    edges: lines,
  };
}

// Synthesis and obligation linking: a node per draft joined to the claims it
// cites, and a node per obligation linking kept joined to the drafts it came
// from, so a merge is two lines meeting at one node.
function claimsStep(graph, nodes, stages) {
  const step = graph.steps.claims_to_obligations;
  const has = new Set(nodes.map((n) => n.id));
  const [synthesis, linking] = stages;
  const drafts = step.drafts.map((d) => stepNode('draft', d.id, {
    label: d.id,
    mono: true,
    text: d.description,
    sub: d.absorbed
      ? (d.became ? `draft, merged into ${d.became}` : 'draft, absorbed')
      : `draft, cites ${plural(d.claims.length, 'claim', 'claims')}`,
    stage: synthesis,
    draft: d,
  }));
  const linked = step.linked.map((l) => stepNode('linked', l.id, {
    label: l.id,
    mono: true,
    text: l.description,
    sub: l.merged ? `merged from ${plural(l.from_drafts.length, 'draft', 'drafts')}` : 'kept as it was',
    stage: linking,
    merged: l.merged,
    linked: l,
  }));
  const lines = [];
  for (const d of step.drafts) {
    for (const c of d.claims) {
      const claim = `claim:${c}`;
      if (has.has(claim)) lines.push(edge(claim, `step:draft:${d.id}`, 'Obligation.claims', synthesis));
    }
    if (d.became && step.linked.some((l) => l.id === d.became)) {
      lines.push(edge(`step:draft:${d.id}`, `step:linked:${d.became}`, 'DraftObligation.became', linking));
    }
  }
  const through = new Set();
  for (const l of step.linked) {
    const obligation = `obligation:${l.id}`;
    if (has.has(obligation)) {
      lines.push(edge(`step:linked:${l.id}`, obligation, 'LinkedObligation.id', linking));
      through.add(obligation);
    }
  }
  return {
    nodes: [...drafts, ...linked],
    // A final obligation linking produced is now reached through its drafts;
    // one it did not (open-question judgment added it) keeps its claims.
    drop: (e) => e.field === 'Obligation.claims' && through.has(e.target),
    edges: lines,
    added: new Set(step.from_open_questions.map((id) => `obligation:${id}`)),
  };
}

// Pair judgement: one node per pair judged to catch, between the defect and
// the test. A pair judged not to catch draws no line, so it has no node.
function pairStep(graph, nodes, stage) {
  const step = graph.steps.defects_to_tests;
  const has = new Set(nodes.map((n) => n.id));
  const added = [];
  const lines = [];
  // A folded defect's catches start from its obligation's box.
  // `foldedInto` is set by `fold`, never sent by the API.
  const into = 'foldedInto' in graph ? graph.foldedInto : {};
  for (const c of step.catches) {
    const defect = into[`defect:${c.defect_id}`] || `defect:${c.defect_id}`;
    const test = `test:${c.test_id}`;
    if (!has.has(defect) || !has.has(test)) continue;
    const observed = c.tier === 'defect-killed';
    // Labelled with the test, because a stored reason is often empty: none of
    // the 821 verdicts in the real sample-invoice runs has one.
    const at = c.test_id.indexOf('::');
    const node = stepNode('catch', `${c.defect_id}|${c.test_id}`, {
      label: at >= 0 ? c.test_id.slice(at + 2) : c.test_id,
      mono: true,
      text: c.reason || 'The verdict stored no reason.',
      sub: observed ? 'catches it, observed when run' : 'catches it, judged by reading',
      stage: c.stage,
      verdict: c,
      calls: c.calls,
    });
    added.push(node);
    lines.push(edge(defect, node.id, 'PairVerdict.defect_id', c.stage));
    lines.push(edge(node.id, test, 'PairVerdict.test_id', c.stage));
  }
  // Every line from a defect to a test is a catch, now drawn through its node.
  return {
    nodes: added,
    drop: (e) => (e.source.startsWith('defect:') || e.source.startsWith('fold:')) && e.target.startsWith('test:'),
    edges: lines,
  };
}

function short(text, length = 60) {
  const flat = String(text).split(/\s+/).filter(Boolean).join(' ');
  if (flat.length <= length) return flat;
  const cut = flat.slice(0, length).replace(/\s+\S*$/, '') || flat.slice(0, length);
  return `${cut.replace(/[ ,;:.]+$/, '')}…`;
}

// The graph with the open gaps' steps drawn in: the step nodes, the lines
// through them in place of the direct lines they stand between, and the
// columns in order. With no gap open it is the graph as returned.
export function expand(graph, open = []) {
  let nodes = [...graph.nodes];
  let edges = [...graph.edges];
  let added = new Set();
  const columns = [];
  for (const [i, c] of COLUMNS.entries()) {
    columns.push({ key: c.key, base: true });
    const gap = GAPS.find((g) => g.between[0] === c.key);
    if (!gap || i === COLUMNS.length - 1 || !open.includes(gap.key)) continue;
    if (gapOffer(graph, gap.key) !== 'toggle') continue;
    const stages = gap.steps.map((s) => s.stage);
    let made;
    if (gap.key === 'text-claims') made = unitStep(graph, nodes, edges, stages[0]);
    else if (gap.key === 'claims-obligations') made = claimsStep(graph, nodes, stages);
    else made = pairStep(graph, nodes, stages[0]);
    nodes = [...nodes, ...made.nodes];
    edges = [...edges.filter((e) => !made.drop(e)), ...made.edges];
    if (made.added) added = made.added;
    for (const s of gap.steps) columns.push({ key: stepColumn(s.key), base: false, gap: gap.key, step: s });
  }
  return { ...graph, nodes, edges, columns, added };
}

// --- folding the defects -------------------------------------------------------
//
// Defect enumeration can list many defects per obligation (one real run went
// from 1 to 25), so each obligation's defects start folded into one box that
// reads "[n] defects". The box carries the worst status of its defects, so a
// surviving defect still shows amber, and its lines to tests are its defects'
// lines, one per test. Clicking the box unfolds that obligation's defects in
// place, and the box stays above them as their heading; clicking it again
// folds them. The unfolded obligations are kept in the URL (`?unfold=`).
//
// Default: everything is folded, except that an obligation with a single
// defect shows it directly. A box reading "1 defect" would take the same room
// as the defect, hide its text and status, and cost a click to read it.
//
// Every defect names one obligation (`Defect.obligation_id`, one field), and in
// the 36 real sample-invoice check runs every defect is drawn under exactly one
// obligation. Defects whose obligation is not drawn fold under one extra box,
// "[n] defects, obligation not saved". Only the fixture run a41c09e77d2b5f10
// (`CHECK_RUN` in tests/viewer_runs.py), which saved defect enumeration but no
// obligations, hits this; no real run does.

// The key of the box for defects whose obligation is not drawn. An obligation
// id is a slug, so it never starts with "~".
export const UNSAVED = '~unsaved';

const DEFECT_RANK = { caught: 0, not_judged: 1, survives: 2 };

export function foldId(key) {
  return `fold:${key}`;
}

// Each obligation's defects, in the graph's order, keyed by obligation id, or
// by UNSAVED for defects no drawn obligation has.
function defectGroups(graph) {
  const byId = Object.fromEntries(graph.nodes.map((n) => [n.id, n]));
  const owner = {};
  for (const e of graph.edges) {
    const s = byId[e.source];
    const t = byId[e.target];
    if (s && t && s.kind === 'obligation' && t.kind === 'defect' && !(t.id in owner)) owner[t.id] = s.ref;
  }
  const groups = new Map();
  for (const n of graph.nodes) {
    if (n.kind !== 'defect') continue;
    const key = owner[n.id] === undefined ? UNSAVED : owner[n.id];
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(n);
  }
  return groups;
}

// The keys of the boxes this run draws: every group of two or more defects.
export function foldKeys(graph) {
  return [...defectGroups(graph)].filter(([, list]) => list.length > 1).map(([key]) => key);
}

// The unfolded obligations named in an `?unfold=` value that this run has, in
// the graph's order.
export function unfoldKeys(graph, value) {
  const named = new Set(String(value || '').split(',').map((s) => s.trim()).filter(Boolean));
  return foldKeys(graph).filter((key) => named.has(key));
}

// The box keys a pin must unfold so the pinned node is drawn: a defect's own
// obligation, or every obligation of the defects a test catches.
function unfoldFor(graph, pin) {
  if (!pin) return [];
  const multi = new Set(foldKeys(graph));
  const groups = defectGroups(graph);
  const keyOf = {};
  for (const [key, list] of groups) for (const n of list) keyOf[n.id] = key;
  let defects = [];
  if (pin.startsWith('defect:')) defects = [pin];
  else if (pin.startsWith('test:')) defects = graph.edges.filter((e) => e.target === pin && e.source in keyOf).map((e) => e.source);
  return [...new Set(defects.map((d) => keyOf[d]).filter((k) => multi.has(k)))];
}

function defectCounts(list) {
  const n = { survives: 0, caught: 0, not_judged: 0 };
  for (const d of list) if (d.status in n) n[d.status] += 1;
  return [
    n.survives ? `${n.survives} survive${n.survives === 1 ? 's' : ''}` : '',
    n.caught ? `${n.caught} caught` : '',
    n.not_judged ? `${n.not_judged} not judged` : '',
  ].filter(Boolean).join(' · ');
}

// The graph with the folded obligations' defects replaced by their box. A
// box's lines are its defects' lines: one from the obligation, and one to each
// test any of its defects is caught by. An unfolded obligation keeps its
// defects and their lines, and its box stands above them with no line.
export function fold(graph, unfold = []) {
  const folded = new Set();
  const boxOf = {};
  const boxes = {};
  for (const [key, list] of defectGroups(graph)) {
    if (list.length < 2) continue;
    const worst = list.reduce((w, d) => (DEFECT_RANK[d.status] > DEFECT_RANK[w] ? d.status : w), list[0].status);
    const open = unfold.includes(key);
    const counted = plural(list.length, 'defect', 'defects');
    boxes[list[0].id] = {
      id: foldId(key),
      kind: 'fold',
      ref: key,
      obligation: key === UNSAVED ? null : key,
      label: key === UNSAVED ? `${counted}, obligation not saved` : counted,
      text: key === UNSAVED
        ? 'Defect enumeration listed these defects under obligations this run did not save, so no obligation is drawn for them.'
        : `The defects a test ought to catch for ${key}.`,
      sub: open ? `${defectCounts(list)} · click to fold` : defectCounts(list),
      stage: 'defect enumeration',
      status: worst,
      open,
      defects: list,
    };
    if (open) continue;
    for (const d of list) { folded.add(d.id); boxOf[d.id] = foldId(key); }
  }
  const nodes = [];
  for (const n of graph.nodes) {
    if (boxes[n.id]) nodes.push(boxes[n.id]);
    if (!folded.has(n.id)) nodes.push(n);
  }
  const edges = [];
  const seen = new Set();
  for (const e of graph.edges) {
    const source = boxOf[e.source] || e.source;
    const target = boxOf[e.target] || e.target;
    const id = `${source}>${target}`;
    if (seen.has(id)) continue;
    seen.add(id);
    edges.push(source === e.source && target === e.target ? e : { ...e, source, target });
  }
  return { ...graph, nodes, edges, foldedInto: boxOf };
}

// --- the layout --------------------------------------------------------------

// The Task text heading's button that hides or shows the background (#511),
// or null when unit classification read nothing as background.
function backgroundToggle(graph, hidden) {
  const n = backgroundIds(graph).length;
  if (!n) return null;
  const pieces = plural(n, 'background piece', 'background pieces');
  return {
    hidden,
    label: hidden ? `show ${pieces}` : `hide ${pieces}`,
    aria: hidden
      ? `Show the ${pieces} unit classification read as background`
      : `Hide the ${pieces} unit classification read as background; no claim was taken from them`,
  };
}

// `graph` is the whole graph, background included, so the counts do not move
// when it is hidden.
function columnHeads(graph, perColumn, hidden = false) {
  const check = graph.command === 'check';
  const count = (key) => perColumn[key].filter((n) => n.kind !== 'group').length;
  const units = graph.nodes.filter((n) => n.kind === 'task_text');
  const feeding = units.filter((u) => graph.edges.some((e) => e.source === u.id)).length;
  const obligations = graph.nodes.filter((n) => n.kind === 'obligation');
  const short = obligations.filter((n) => n.status && n.status !== 'supported').length;
  const defects = graph.nodes.filter((n) => n.kind === 'defect');
  const survive = defects.filter((n) => n.status === 'survives').length;
  const subs = {
    task_text: `${plural(units.length, 'piece', 'pieces')}, ${feeding} feed claims`,
    claim: plural(count('claim'), 'claim', 'claims'),
    obligation: check
      ? `${plural(obligations.length, 'obligation', 'obligations')}, ${short} not supported`
      : plural(obligations.length, 'obligation', 'obligations'),
    defect: `${defects.length} enumerated, ${survive} survive`,
    test: graph.tests
      ? (graph.tests.discovery_saved
        ? `${graph.tests.found} found, ${graph.tests.joined} catch a defect`
        : 'test discovery saved no output')
      : '',
  };
  const notes = {
    defect: 'Does not apply: a decompose run enumerates no defects.',
    test: 'Does not apply: a decompose run judges no tests.',
  };
  return COLUMNS.map((c, i) => {
    const applies = check || i < 3;
    const head = {
      key: c.key,
      title: c.title,
      applies,
      sub: applies ? subs[c.key] : '',
      note: applies ? '' : notes[c.key],
    };
    if (c.key === 'task_text') head.background = backgroundToggle(graph, hidden);
    return head;
  });
}

// A step column's heading: the step, what it produced, and its Stage screen.
function stepHead(graph, col, list) {
  const { step } = col;
  let sub = '';
  if (step.key === 'unit') {
    const units = graph.steps.task_text_to_claims;
    const background = units.filter((u) => u.decision === 'background').length;
    sub = `${units.length - background} feed claims, ${background} background`;
  } else if (step.key === 'draft') {
    sub = plural(list.length, 'draft obligation', 'draft obligations');
  } else if (step.key === 'linked') {
    const merges = list.filter((n) => n.merged).length;
    sub = `${list.length} kept, ${plural(merges, 'merge', 'merges')}`;
  } else if (step.key === 'catch') {
    const d = graph.steps.defects_to_tests;
    sub = `${plural(d.judged, 'pair', 'pairs')} judged, ${d.catching} catch`;
  }
  const gap = GAPS.find((g) => g.key === col.gap);
  return {
    key: col.key,
    title: step.title,
    applies: true,
    step: true,
    stage: step.stage,
    sub,
    note: gap && gap.note ? gap.note : '',
    link: stagePath(graph.run_id, step.stage),
  };
}

function stepCount(gap) {
  return plural(gap.steps.length, 'step', 'steps');
}

// The button in one gap between two of the five columns.
function gapButton(graph, gap, x, open) {
  const offer = gapOffer(graph, gap.key);
  const isOpen = offer === 'toggle' && open.includes(gap.key);
  const words = {
    toggle: isOpen ? 'hide steps' : `+ ${stepCount(gap)}`,
    about: '1 step',
    missing: 'not saved',
    none: '',
  };
  const aria = {
    toggle: `${isOpen ? 'Hide' : 'Show'} the ${stepCount(gap)} between ${gap.title.toLowerCase().replace(' to ', ' and ')}`
      + (gap.note ? `. ${gap.note}` : ''),
    about: `About the step between ${gap.title.toLowerCase().replace(' to ', ' and ')}`,
    missing: `This run saved no output for the steps between ${gap.title.toLowerCase().replace(' to ', ' and ')}`,
    none: '',
  };
  return {
    key: gap.key,
    id: gapId(gap.key),
    between: gap.between,
    x,
    width: SIZE.gap,
    offer,
    open: isOpen,
    label: words[offer],
    aria: aria[offer],
  };
}

// Defects follow their obligation's place, tests the first defect they catch,
// so lines cross as little as the order allows. Ties keep the graph's order.
function ordered(nodes, key) {
  return nodes.map((n, i) => ({ n, i, k: key(n) }))
    .sort((a, b) => (a.k - b.k) || (a.i - b.i))
    .map((x) => x.n);
}

function columnOf(node) {
  if (node.kind === 'step') return node.column;
  if (node.kind === 'fold') return 'defect';
  return node.kind;
}

// `open`: the gaps whose steps are unhidden. `unfold`: the obligations whose
// defects are unfolded (box keys, see `fold`). `hidden`: whether the
// background task text is hidden (#511).
export function layout(whole, open = [], unfold = [], hidden = false) {
  const source = hidden ? withoutBackground(whole) : whole;
  const info = { units: unitsByNode(whole), context: contextIds(whole) };
  const folded = fold(source, unfold);
  const graph = expand(folded, open);
  const perColumn = Object.fromEntries(graph.columns.map((c) => [c.key, []]));
  for (const node of graph.nodes) {
    const key = columnOf(node);
    if (perColumn[key]) perColumn[key].push(node);
  }

  // Ordered by the graph before any step is unhidden, so unhiding a step
  // reorders nothing. A box sits just above its obligation's defects.
  const place = {};
  perColumn.obligation.forEach((n, i) => { place[n.id] = i; });
  const parent = (n) => {
    const from = folded.edges.filter((e) => e.target === n.id).map((e) => place[e.source])
      .filter((v) => v !== undefined);
    return from.length ? Math.min(...from) : 1e6;
  };
  const owner = (n) => {
    if (n.kind !== 'fold') return parent(n) * 2 + 1;
    const at = n.obligation === null ? undefined : place[`obligation:${n.obligation}`];
    return (at === undefined ? 1e6 : at) * 2;
  };
  perColumn.defect = ordered(perColumn.defect, owner);
  perColumn.defect.forEach((n, i) => { place[n.id] = i; });
  perColumn.test = ordered(perColumn.test, (n) => parent(n));
  perColumn.test.forEach((n, i) => { place[n.id] = i; });
  if (perColumn[stepColumn('catch')]) {
    const at = (id) => (place[id] === undefined ? 99999 : place[id]);
    const into = folded.foldedInto;
    const from = (id) => into[id] || id;
    perColumn[stepColumn('catch')] = ordered(perColumn[stepColumn('catch')],
      (n) => at(from(`defect:${n.verdict.defect_id}`)) * 100000 + at(`test:${n.verdict.test_id}`));
  }

  const groups = graph.tests
    ? graph.tests.groups.filter((g) => g.tests.length).map((g) => ({
      id: groupId(g.kind),
      kind: 'group',
      group: g.kind,
      ref: g.kind,
      stage: g.stage,
      tests: g.tests,
    }))
    : [];
  perColumn.test = [...perColumn.test, ...groups];

  // The five columns are centred on the tallest of them as drawn with every
  // obligation folded, whatever is open or unfolded, so neither unhiding a step
  // nor unfolding an obligation moves the others up or down. A column taller
  // than that line (a step, or the Defects column unfolded) starts at the top.
  const spanOf = (n) => n * SIZE.height + Math.max(0, n - 1) * SIZE.rowGap;
  const allFolded = fold(source, []).nodes.filter((n) => n.kind === 'defect' || n.kind === 'fold').length;
  const tallest = Math.max(1, ...COLUMNS.map((c) => (c.key === 'defect' ? allFolded : perColumn[c.key].length)));
  const baseHeight = spanOf(tallest);
  const height = Math.max(baseHeight, ...graph.columns.map((c) => spanOf(perColumn[c.key].length)));
  const heads = Object.fromEntries(columnHeads(whole, perColumn, hidden).map((h) => [h.key, h]));
  const columns = graph.columns.map((c, i) => ({
    ...(c.base ? heads[c.key] : stepHead(graph, c, perColumn[c.key])),
    x: i * (SIZE.width + SIZE.gap),
  }));
  const added = graph.added;
  const position = {};
  const nodes = [];
  columns.forEach((col) => {
    const list = perColumn[col.key];
    const span = spanOf(list.length);
    const top = Math.max(0, Math.round((baseHeight - span) / 2));
    list.forEach((n, j) => {
      const x = col.x;
      const y = top + j * (SIZE.height + SIZE.rowGap);
      position[n.id] = { x, y };
      if (n.kind === 'group') {
        const g = GROUPS[n.group];
        const label = g ? g.label(n.tests.length) : n.group;
        const sub = g ? g.sub : '';
        nodes.push({
          id: n.id, kind: 'group', column: col.key, x, y, label, sub, mono: false,
          tone: g ? g.tone : 'plain', aria: `tests, grouped: ${label}, ${sub}`,
        });
        return;
      }
      const text = nodeText(n, source, info);
      const mono = text.mono;
      let { sub } = text;
      const node = {
        id: n.id, kind: n.kind, column: col.key, x, y, label: n.label, sub, mono, tone: nodeTone(n),
      };
      // #511: from Context. A unit classification step node is its piece's decision.
      if (info.context.has(n.id)) node.context = true;
      if (n.kind === 'step' && n.unit && underContext(n.unit.heading)) {
        sub = `Context · ${sub}`;
        Object.assign(node, { sub, context: true });
      }
      if (added.has(n.id)) {
        // #488 decision 1: open-question judgment added this obligation.
        sub = `added by open questions · ${sub}`;
        Object.assign(node, { sub, added: true });
      }
      let kind = KIND_WORDS[n.kind];
      if (n.kind === 'step') kind = `step output, ${col.title.toLowerCase()}`;
      if (n.kind === 'fold' && n.open) kind = 'defects, unfolded';
      node.aria = `${kind}: ${n.label}, ${sub}`;
      if (n.kind === 'step') node.step = n.step;
      if (n.kind === 'fold') Object.assign(node, { fold: n.ref, open: n.open });
      nodes.push(node);
    });
  });

  const tones = edgeTones(graph);
  const edges = [];
  for (const e of graph.edges) {
    const a = position[e.source];
    const b = position[e.target];
    if (!a || !b) continue;
    const x1 = a.x + SIZE.width;
    const y1 = a.y + SIZE.height / 2;
    const x2 = b.x;
    const y2 = b.y + SIZE.height / 2;
    const bend = (x2 - x1) / 2;
    edges.push({
      id: edgeId(e),
      source: e.source,
      target: e.target,
      tone: tones[edgeId(e)],
      d: `M${x1} ${y1} C${x1 + bend} ${y1} ${x2 - bend} ${y2} ${x2} ${y2}`,
    });
  }

  // #488's buttons: one in each gap between two of the five columns, just to
  // the right of the gap's left column, so it stays put when its steps open.
  const xOf = Object.fromEntries(columns.map((c) => [c.key, c.x]));
  const gaps = GAPS.map((gap) => gapButton(source, gap, xOf[gap.between[0]] + SIZE.width, open));

  const width = columns[columns.length - 1].x + SIZE.width;
  const opened = [...new Set(graph.columns.filter((c) => !c.base).map((c) => c.gap))];
  const unfolded = foldKeys(source).filter((key) => unfold.includes(key));
  const background = !!heads.task_text.background;
  // Whether any drawn node carries the Context mark, for the legend.
  const context = nodes.some((n) => n.context);
  return {
    width, height, columns, gaps, nodes, edges, open: opened, unfold: unfolded,
    hidden: background && hidden, context,
  };
}

// --- pinning ---------------------------------------------------------------

// Everything upstream and downstream of `id`, and the lines between them.
export function related(graph, id) {
  const up = {};
  const down = {};
  for (const e of graph.edges) {
    (up[e.target] = up[e.target] || []).push(e.source);
    (down[e.source] = down[e.source] || []).push(e.target);
  }
  const reach = (map) => {
    const seen = new Set();
    const queue = [id];
    while (queue.length) {
      for (const next of map[queue.pop()] || []) {
        if (!seen.has(next)) { seen.add(next); queue.push(next); }
      }
    }
    return seen;
  };
  const ancestors = reach(up);
  const descendants = reach(down);
  const inUp = (x) => x === id || ancestors.has(x);
  const inDown = (x) => x === id || descendants.has(x);
  const nodes = [id, ...ancestors, ...descendants];
  const edges = graph.edges
    .filter((e) => (inUp(e.source) && inUp(e.target)) || (inDown(e.source) && inDown(e.target)))
    .map(edgeId);
  return { nodes: [...new Set(nodes)].sort(), edges: edges.sort() };
}

// --- the bottom panel --------------------------------------------------------

function joined(list, empty) {
  return list.length ? list.join(', ') : empty;
}

function statusFrom(basis) {
  return Object.keys(basis || {}).sort()
    .map((k) => `${k} ${basis[k] === null || basis[k] === undefined ? 'none' : basis[k]}`)
    .join(' · ');
}

function groupedTest(t, kind) {
  if (kind === 'set_aside') {
    const how = [t.kind, t.error_type].filter(Boolean).join(', ');
    return { name: t.name, id: t.test_id, reason: how ? `${t.reason} (${how})` : t.reason || '' };
  }
  if (kind === 'never_judged') {
    const why = t.reasons.join('; ');
    return { name: t.name, id: t.test_id, reason: t.cause_scope === 'run' ? `${why} (true of the whole run)` : why };
  }
  return { name: t.name, id: t.test_id, reason: `judged against ${plural(t.defects_judged, 'defect', 'defects')}, catches none` };
}

function callLink(runId, node, fallbackStage, which = 'which judged this pair') {
  if (node.calls && node.calls.length) {
    return { href: callPath(runId, String(node.calls[0])), text: `Open call ${node.calls[0]}, ${which}` };
  }
  return {
    href: stagePath(runId, fallbackStage),
    text: `No model call names this pair. Open the ${fallbackStage} step`,
  };
}

const TIER_WORDS = {
  static: 'judged by reading the test and the code',
  'defect-killed': 'observed: the test failed when the defect was put into the code',
};

// What the bottom panel says about a step's own output (#488).
function stepDetail(graph, node) {
  const runId = graph.run_id;
  const kind = `Step output, ${node.stage}`;
  const stageLink = { href: stagePath(runId, node.stage), text: `Open the ${node.stage} step` };
  const out = (id) => graph.edges.filter((e) => e.source === id).map((e) => e.target);
  const ref = (id) => id.slice(id.indexOf(':') + 1);
  if (node.step === 'unit' && node.units) {
    return {
      id: node.id,
      kind,
      title: node.label,
      mono: false,
      body: node.text,
      meta: [{ k: 'Decision', v: 'background' }],
      tests: node.units.map((u) => ({ name: `line ${u.line}`, id: u.unit_id, reason: u.reason })),
      link: stageLink,
    };
  }
  if (node.step === 'unit') {
    const u = node.unit;
    const meta = [
      { k: 'Decision', v: DECISION_WORDS[u.decision] || u.decision },
      { k: 'Piece', v: u.heading ? `${u.unit_id}, line ${u.line}, under “${u.heading}”` : `${u.unit_id}, line ${u.line}` },
      { k: 'Claims', v: joined(out(node.id).map(ref), 'none taken from it') },
    ];
    if (!u.decided) meta.push({ k: 'Note', v: 'The model did not decide this piece exactly once, so it feeds claims by default.' });
    // The box's label is the reason cut short; the body carries it whole (#513).
    return { id: node.id, kind, title: u.unit_id, mono: true, body: node.text, meta, tests: [], link: stageLink };
  }
  if (node.step === 'draft') {
    const d = node.draft;
    let became = d.became || 'absorbed, and no merge decision names what it was absorbed into';
    if (d.became && d.became !== d.id) became = `merged into ${d.became}`;
    else if (d.became) became = 'kept under its own id';
    return {
      id: node.id,
      kind,
      title: d.id,
      mono: true,
      body: d.description,
      meta: [{ k: 'Cites', v: joined(d.claims, 'no claim') }, { k: 'Then', v: became }],
      tests: [],
      link: stageLink,
    };
  }
  if (node.step === 'linked') {
    const l = node.linked;
    const meta = [{ k: 'From drafts', v: joined(l.from_drafts, 'none') }];
    const others = l.from_drafts.filter((d) => d !== l.id);
    meta.push({ k: 'Decision', v: l.merged ? `merge: the same requirement as ${others.join(', ')}` : 'kept as it was' });
    meta.push({ k: 'Cites', v: joined(l.claims, 'no claim') });
    return { id: node.id, kind, title: l.id, mono: true, body: l.description, meta, tests: [], link: stageLink };
  }
  const c = node.verdict;
  return {
    id: node.id,
    kind,
    title: `${c.test_id.slice(c.test_id.indexOf('::') + 2)} catches ${c.defect_id}`,
    mono: true,
    body: node.text,
    meta: [
      { k: 'Defect', v: c.defect_id },
      { k: 'Test', v: c.test_id },
      { k: 'How known', v: TIER_WORDS[c.tier] || c.tier },
    ],
    tests: [],
    link: callLink(runId, node, node.stage),
  };
}

const DEFECT_WORDS = { caught: 'caught', survives: 'survives', not_judged: 'not judged' };

// What the bottom panel says about an obligation's box of defects.
function foldDetail(graph, box) {
  const link = box.obligation === null
    ? { href: stagePath(graph.run_id, box.stage), text: `Open the ${box.stage} step, which listed them` }
    : { href: obligationPath(graph.run_id, box.obligation), text: 'Open the Obligation screen' };
  return {
    id: box.id,
    kind: box.open ? 'Defects, unfolded' : 'Defects, folded',
    title: box.label,
    mono: false,
    body: `${box.text} ${box.open ? 'Click the box to fold them.' : 'Click the box to show them here.'}`,
    meta: [
      { k: 'Obligation', v: box.obligation === null ? 'not saved by this run' : box.obligation },
      { k: 'Worst', v: DEFECT_WORDS[box.status] || box.status || 'none' },
      { k: 'Defects', v: defectCounts(box.defects) || String(box.defects.length) },
    ],
    // Each defect by its id, then its whole description: its box's label is
    // the description cut short (#513).
    tests: box.defects.map((d) => ({
      name: d.ref,
      id: d.ref,
      reason: [DEFECT_WORDS[d.status] || d.status, d.text].filter(Boolean).join(': '),
    })),
    link,
  };
}

function gapDetail(graph, key) {
  const gap = GAPS.find((g) => g.key === key);
  if (!gap || gapOffer(graph, key) !== 'about') return null;
  return {
    id: gapId(key),
    kind: 'Hidden step',
    title: gap.title,
    mono: false,
    body: gap.about,
    meta: [{ k: 'Step', v: gap.stage }],
    tests: [],
    link: { href: stagePath(graph.run_id, gap.stage), text: `Open the ${gap.stage} step` },
  };
}

// What the bottom panel says about one node, or null for an id not drawn.
// `open`: the gaps whose steps are unhidden, which a step node needs.
export function detail(graph, id, open = [], unfold = []) {
  const runId = graph.run_id;
  if (id && id.startsWith('gap:')) return gapDetail(graph, id.slice('gap:'.length));
  if (id && id.startsWith('fold:')) {
    const box = fold(graph, unfold).nodes.find((n) => n.id === id);
    return box ? foldDetail(graph, box) : null;
  }
  if (id && id.startsWith('step:')) {
    const expanded = expand(fold(graph, unfold), open);
    const node = expanded.nodes.find((n) => n.id === id);
    return node ? stepDetail(expanded, node) : null;
  }
  if (id && id.startsWith('group:')) {
    const kind = id.slice('group:'.length);
    const group = graph.tests && graph.tests.groups.find((g) => g.kind === kind && g.tests.length);
    if (!group) return null;
    const g = GROUPS[kind];
    return {
      id,
      kind: 'Tests, grouped',
      title: g ? g.label(group.tests.length) : kind,
      mono: false,
      body: g ? g.about : '',
      meta: [{ k: 'Listed by', v: group.stage }],
      tests: group.tests.map((t) => groupedTest(t, kind)),
      link: { href: stagePath(runId, group.stage), text: `Open the ${group.stage} step, which produced this list` },
    };
  }
  const node = graph.nodes.find((n) => n.id === id);
  if (!node) return null;
  const byId = Object.fromEntries(graph.nodes.map((n) => [n.id, n]));
  const sources = graph.edges.filter((e) => e.target === id);
  const targets = graph.edges.filter((e) => e.source === id);
  const refs = (list, end) => list.map((e) => byId[e[end]]).filter(Boolean).map((n) => n.ref);
  // Headed by the node's id, never its label: a task sentence's, a claim's
  // and a defect's label is its text cut short, and the body carries it whole
  // (#513). A test's label is its name, which the test case keeps.
  const base = { id, title: node.ref, mono: true, body: node.text, tests: [] };
  switch (node.kind) {
    case 'task_text': {
      const decision = (graph.steps.task_text_to_claims || []).find((u) => u.node_id === id);
      const meta = [{ k: 'Where', v: node.heading ? `line ${node.line}, under “${node.heading}”` : `line ${node.line}` }];
      if (decision) meta.push({ k: 'Read as', v: decision.reason ? `${decision.decision}: ${decision.reason}` : decision.decision });
      meta.push({ k: 'Claims', v: joined(refs(targets, 'target'), 'none taken from it') });
      return { ...base, kind: 'Task text', meta, link: { href: stagePath(runId, node.stage), text: `Open the ${node.stage} step, which read it` } };
    }
    case 'claim': {
      // #511: the heading of the piece the claim was built from.
      const piece = sources.map((e) => byId[e.source]).find((n) => n && n.kind === 'task_text');
      let under = [];
      if (piece && piece.heading) {
        under = [{
          k: 'Under',
          v: underContext(piece.heading)
            ? `“${piece.heading}”: built from a sentence in the task’s Context section`
            : `“${piece.heading}”`,
        }];
      }
      return {
        ...base,
        kind: 'Claim',
        meta: [
          { k: 'Id', v: node.ref },
          ...(node.line ? [{ k: 'Where', v: `line ${node.line}` }] : []),
          ...under,
          { k: 'Cited by', v: joined(refs(targets, 'target'), 'no obligation') },
        ],
        link: { href: stagePath(runId, node.stage), text: `Open the ${node.stage} step, which took this claim` },
      };
    }
    case 'obligation': {
      const meta = [];
      if (node.status) meta.push({ k: 'Status', v: OBLIGATION_WORDS[node.status] || node.status });
      if (node.status_from && Object.keys(node.status_from).length) meta.push({ k: 'Read from', v: statusFrom(node.status_from) });
      meta.push({ k: 'Cites', v: joined(refs(sources, 'source'), 'no claim') });
      if (node.open_questions.length) meta.push({ k: 'Open questions', v: node.open_questions.join(', ') });
      if (graph.command === 'check') meta.push({ k: 'Defects', v: String(targets.length) });
      if (expand(graph, open).added.has(id)) {
        meta.push({ k: 'Added by', v: 'open-question judgment, after linking; no draft stands behind it' });
      }
      return { ...base, title: node.ref, mono: true, kind: 'Obligation', meta, link: { href: obligationPath(runId, node.ref), text: 'Open the Obligation screen' } };
    }
    case 'defect': {
      const s = node.status_from || {};
      const words = { caught: 'caught', survives: 'survives', not_judged: 'not judged' };
      const kill = targets[0];
      return {
        ...base,
        kind: 'Defect',
        title: node.ref,
        mono: true,
        meta: [
          { k: 'Obligation', v: joined(refs(sources, 'source'), 'none') },
          { k: 'Status', v: words[node.status] || node.status || 'none' },
          { k: 'Verdicts', v: `${s.verdicts ?? 0} stored, ${s.catching ?? 0} catch it, ${plural(Number(s.unjudged ?? 0), 'pair', 'pairs')} not judged` },
          { k: 'Caught by', v: joined(targets.map((e) => byId[e.target]).filter(Boolean).map((n) => n.label), 'no test') },
        ],
        link: callLink(runId, node, kill ? kill.stage : 'defect-to-test pair mapping',
          kill ? 'which judged this pair' : 'which judged it against a test'),
      };
    }
    case 'test': {
      const meta = [
        { k: 'Test', v: node.text },
        { k: 'Catches', v: joined(refs(sources, 'source'), 'nothing') },
      ];
      if (node.set_aside_reason) meta.push({ k: 'Set aside', v: node.set_aside_reason });
      return { ...base, title: node.label, kind: 'Test', mono: true, meta, link: callLink(runId, node, node.stage) };
    }
    default:
      return { ...base, kind: node.kind, meta: [], link: null };
  }
}

// --- the whole screen --------------------------------------------------------

// `pin`: the pinned node's id, or null. Each node and line is marked dim when
// a node is pinned and it is neither upstream nor downstream of it.
// `open`: the gaps whose steps are unhidden (#488); a gap this run cannot open
// is left out. A pin on a gap's own button (the one with nothing to unhide)
// shows it in the panel and dims nothing.
//
// `unfold`: the obligations whose defects are unfolded. Pinning a defect, or a
// test, whose defects are folded unfolds their obligation, and the returned
// `unfold` says so, for the URL.
//
// `hidden`: whether the task text unit classification read as background is
// hidden (#511). Shown by default, so nothing the run saved is out of sight
// until someone asks; a pin on a hidden piece lets go.
export function screen(graph, pin = null, open = [], unfold = [], hidden = false) {
  const opened = GAPS.filter((g) => open.includes(g.key) && gapOffer(graph, g.key) === 'toggle')
    .map((g) => g.key);
  const keys = foldKeys(graph);
  const wanted = new Set([...unfold, ...unfoldFor(graph, pin)]);
  const unfolded = keys.filter((key) => wanted.has(key));
  const drawn = layout(graph, opened, unfolded, hidden);
  const shown = drawn.hidden ? withoutBackground(graph) : graph;
  const kind = graph.nodes.length ? graph.command : 'empty';
  const onGap = !!pin && drawn.gaps.some((g) => g.id === pin && g.offer === 'about');
  const pinned = pin && (onGap || drawn.nodes.some((n) => n.id === pin)) ? pin : null;
  const near = pinned && !onGap ? related(expand(fold(shown, unfolded), opened), pinned) : null;
  const nodeSet = near ? new Set(near.nodes) : null;
  const edgeSet = near ? new Set(near.edges) : null;
  return {
    kind,
    empty: graph.nodes.length ? '' : 'This run saved no task text, claims or obligations, so there is nothing to draw.',
    ...drawn,
    nodes: drawn.nodes.map((n) => ({ ...n, dim: !!nodeSet && !nodeSet.has(n.id), pinned: n.id === pinned })),
    edges: drawn.edges.map((e) => ({ ...e, dim: !!edgeSet && !edgeSet.has(e.id) })),
    pin: pinned,
    detail: pinned ? detail(graph, pinned, opened, unfolded) : null,
  };
}
