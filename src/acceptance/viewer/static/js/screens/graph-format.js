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

export function graphPath(runId, pin = null) {
  const base = `/runs/${encodeURIComponent(runId)}/graph`;
  return pin ? `${base}?pin=${encodeURIComponent(pin)}` : base;
}

// Node size and spacing, in CSS pixels. GAP leaves room between two columns
// for the button that unhides the steps there (#488).
export const SIZE = Object.freeze({ width: 184, height: 46, rowGap: 10, gap: 92 });

export const COLUMNS = Object.freeze([
  { key: 'task_text', title: 'Task text' },
  { key: 'claim', title: 'Claims' },
  { key: 'obligation', title: 'Obligations' },
  { key: 'defect', title: 'Defects' },
  { key: 'test', title: 'Tests' },
]);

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
  if (node.kind === 'obligation' && node.status) return OBLIGATION_TONES[node.status] || 'plain';
  if (node.kind === 'defect' && node.status) return DEFECT_TONES[node.status] || 'plain';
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
    if (source && target && source.kind === 'obligation' && target.kind === 'defect'
      && target.status === 'survives') raise(e, 'weak');
  }
  for (const e of graph.edges) if (!tones[edgeId(e)]) tones[edgeId(e)] = 'plain';
  return tones;
}

// --- what each node says ---------------------------------------------------

function nodeText(node, graph) {
  const out = graph.edges.filter((e) => e.source === node.id).length;
  const into = graph.edges.filter((e) => e.target === node.id).length;
  switch (node.kind) {
    case 'task_text':
      return { sub: node.line ? `line ${node.line}` : 'task text', mono: false };
    case 'claim':
      return { sub: node.line ? `${node.ref} · line ${node.line}` : node.ref, mono: false };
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
};

// --- the layout --------------------------------------------------------------

function columnHeads(graph, perColumn) {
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
    return {
      key: c.key,
      title: c.title,
      x: i * (SIZE.width + SIZE.gap),
      applies,
      sub: applies ? subs[c.key] : '',
      note: applies ? '' : notes[c.key],
    };
  });
}

// Defects follow their obligation's place, tests the first defect they catch,
// so lines cross as little as the order allows. Ties keep the graph's order.
function ordered(nodes, key) {
  return nodes.map((n, i) => ({ n, i, k: key(n) }))
    .sort((a, b) => (a.k - b.k) || (a.i - b.i))
    .map((x) => x.n);
}

export function layout(graph) {
  const perColumn = Object.fromEntries(COLUMNS.map((c) => [c.key, []]));
  for (const node of graph.nodes) if (perColumn[node.kind]) perColumn[node.kind].push(node);

  const place = {};
  perColumn.obligation.forEach((n, i) => { place[n.id] = i; });
  const parent = (n) => {
    const from = graph.edges.filter((e) => e.target === n.id).map((e) => place[e.source])
      .filter((v) => v !== undefined);
    return from.length ? Math.min(...from) : Number.MAX_SAFE_INTEGER;
  };
  perColumn.defect = ordered(perColumn.defect, (n) => parent(n));
  perColumn.defect.forEach((n, i) => { place[n.id] = i; });
  perColumn.test = ordered(perColumn.test, (n) => parent(n));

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

  const tallest = Math.max(1, ...COLUMNS.map((c) => perColumn[c.key].length));
  const height = tallest * SIZE.height + (tallest - 1) * SIZE.rowGap;
  const columns = columnHeads(graph, perColumn);
  const position = {};
  const nodes = [];
  columns.forEach((col) => {
    const list = perColumn[col.key];
    const span = list.length * SIZE.height + Math.max(0, list.length - 1) * SIZE.rowGap;
    const top = Math.round((height - span) / 2);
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
      const { sub, mono } = nodeText(n, graph);
      nodes.push({
        id: n.id, kind: n.kind, column: col.key, x, y, label: n.label, sub, mono,
        tone: nodeTone(n), aria: `${KIND_WORDS[n.kind]}: ${n.label}, ${sub}`,
      });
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

  // Where #488's buttons go: one in each gap between two columns.
  const gaps = columns.slice(0, -1).map((c, i) => ({
    between: [c.key, columns[i + 1].key],
    x: c.x + SIZE.width,
    width: SIZE.gap,
  }));

  const width = columns[columns.length - 1].x + SIZE.width;
  return { width, height, columns, gaps, nodes, edges };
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

// What the bottom panel says about one node, or null for an id not drawn.
export function detail(graph, id) {
  const runId = graph.run_id;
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
  const base = { id, title: node.label, mono: false, body: node.text, tests: [] };
  switch (node.kind) {
    case 'task_text': {
      const decision = (graph.steps.task_text_to_claims || []).find((u) => u.node_id === id);
      const meta = [{ k: 'Where', v: node.heading ? `line ${node.line}, under “${node.heading}”` : `line ${node.line}` }];
      if (decision) meta.push({ k: 'Read as', v: decision.reason ? `${decision.decision}: ${decision.reason}` : decision.decision });
      meta.push({ k: 'Claims', v: joined(refs(targets, 'target'), 'none taken from it') });
      return { ...base, kind: 'Task text', meta, link: { href: stagePath(runId, node.stage), text: `Open the ${node.stage} step, which read it` } };
    }
    case 'claim':
      return {
        ...base,
        kind: 'Claim',
        meta: [
          { k: 'Id', v: node.ref },
          ...(node.line ? [{ k: 'Where', v: `line ${node.line}` }] : []),
          { k: 'Cited by', v: joined(refs(targets, 'target'), 'no obligation') },
        ],
        link: { href: stagePath(runId, node.stage), text: `Open the ${node.stage} step, which took this claim` },
      };
    case 'obligation': {
      const meta = [];
      if (node.status) meta.push({ k: 'Status', v: OBLIGATION_WORDS[node.status] || node.status });
      if (node.status_from && Object.keys(node.status_from).length) meta.push({ k: 'Read from', v: statusFrom(node.status_from) });
      meta.push({ k: 'Cites', v: joined(refs(sources, 'source'), 'no claim') });
      if (node.open_questions.length) meta.push({ k: 'Open questions', v: node.open_questions.join(', ') });
      if (graph.command === 'check') meta.push({ k: 'Defects', v: String(targets.length) });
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
      return { ...base, kind: 'Test', mono: true, meta, link: callLink(runId, node, node.stage) };
    }
    default:
      return { ...base, kind: node.kind, meta: [], link: null };
  }
}

// --- the whole screen --------------------------------------------------------

// `pin`: the pinned node's id, or null. Each node and line is marked dim when
// a node is pinned and it is neither upstream nor downstream of it.
export function screen(graph, pin = null) {
  const drawn = layout(graph);
  const kind = graph.nodes.length ? graph.command : 'empty';
  const pinned = pin && drawn.nodes.some((n) => n.id === pin) ? pin : null;
  const near = pinned ? related(graph, pinned) : null;
  const nodeSet = near ? new Set(near.nodes) : null;
  const edgeSet = near ? new Set(near.edges) : null;
  return {
    kind,
    empty: graph.nodes.length ? '' : 'This run saved no task text, claims or obligations, so there is nothing to draw.',
    ...drawn,
    nodes: drawn.nodes.map((n) => ({ ...n, dim: !!nodeSet && !nodeSet.has(n.id), pinned: n.id === pinned })),
    edges: drawn.edges.map((e) => ({ ...e, dim: !!edgeSet && !edgeSet.has(e.id) })),
    pin: pinned,
    detail: pinned ? detail(graph, pinned) : null,
  };
}
