// What the Compare screen says, from the read layer's `RunComparison` and
// `CompareChoices` (`acceptance run <id> --compare <other> --json`, and
// `--compare` with no other id). Pure functions with no DOM, so tests can run
// them on their own; `acceptance.compare_text` prints the same sections for
// the terminal.
//
// Stored values (a rating, a coverage status, a disposition, an input) are
// shown as stored. The sentence at the top is the read layer's `headline`,
// shown word for word, so the screen and the terminal cannot say different
// things about whether a difference is the tool's own variance.

import { count, duration, startedAt } from './run-format.js';
import { money, revisions } from './runs-format.js';
import { callPath, stagePath } from './stage-format.js';
import { obligationPath } from './obligation-format.js';

// --- small formats ----------------------------------------------------------

export function comparePath(runId, other) {
  const base = `/runs/${encodeURIComponent(runId)}/compare`;
  return other ? `${base}/${encodeURIComponent(other)}` : base;
}

function short(id) {
  return /^[0-9a-f]{16}$/.test(id) ? id.slice(0, 8) : id;
}

// "+$0.0012", "−$1.4198", or "no change" at four places.
export function change(value) {
  const rounded = Math.round(value * 10000) / 10000;
  if (rounded === 0) return { text: 'no change', tone: 'same' };
  return { text: `${rounded > 0 ? '+' : '−'}$${Math.abs(rounded).toFixed(4)}`, tone: rounded > 0 ? 'up' : 'down' };
}

function arrow(a, b) {
  return a === b ? a : `${a} → ${b}`;
}

// --- word-level difference --------------------------------------------------

// The two texts as runs of shared, removed and inserted words (longest common
// subsequence over words, spaces kept with the word before them).
export function words(a, b) {
  const x = String(a || '').split(/(?<=\s)/);
  const y = String(b || '').split(/(?<=\s)/);
  const n = x.length;
  const m = y.length;
  const table = Array.from({ length: n + 1 }, () => new Array(m + 1).fill(0));
  for (let i = n - 1; i >= 0; i -= 1) {
    for (let j = m - 1; j >= 0; j -= 1) {
      table[i][j] = x[i] === y[j] ? table[i + 1][j + 1] + 1 : Math.max(table[i + 1][j], table[i][j + 1]);
    }
  }
  const out = [];
  const push = (op, text) => {
    const last = out[out.length - 1];
    if (last && last.op === op) last.text += text;
    else out.push({ op, text });
  };
  let i = 0;
  let j = 0;
  while (i < n && j < m) {
    if (x[i] === y[j]) { push('same', x[i]); i += 1; j += 1; } else if (table[i + 1][j] >= table[i][j + 1]) { push('del', x[i]); i += 1; } else { push('ins', y[j]); j += 1; }
  }
  while (i < n) { push('del', x[i]); i += 1; }
  while (j < m) { push('ins', y[j]); j += 1; }
  return out;
}

// --- the pair picker --------------------------------------------------------

export function choices(listing, chosen = null) {
  const runId = listing.run_id;
  return {
    runId,
    command: listing.command,
    title: listing.task_path || 'no task file',
    crumb: { run: `${listing.command} ${short(runId)}`, runHref: `/runs/${encodeURIComponent(runId)}` },
    items: listing.choices.map((c) => ({
      runId: c.run_id,
      relation: c.relation,
      text: `${short(c.run_id)} · ${c.why}`,
      sub: `${startedAt(c.started_at)} · ${c.result}`,
      href: comparePath(runId, c.run_id),
      on: c.run_id === chosen,
    })),
    empty: listing.choices.length ? '' : `No other ${listing.command} run is recorded to compare with.`,
    command_line: `acceptance run ${runId} --compare <run>`,
  };
}

// --- the two runs -----------------------------------------------------------

function runCard(side, which, other) {
  const run = side.run;
  const t = side.totals;
  return {
    which,
    runId: run.run_id,
    href: `/runs/${encodeURIComponent(run.run_id)}`,
    line: `${which} · run ${run.run_id} · ${startedAt(run.started_at)}`
      + (run.continues === other ? ` · continues ${short(other)}` : ''),
    sub: `${revisions(run)} · mode ${run.mode}`,
    result: side.result,
    tone: run.outcome && run.outcome.verdict === 'no_material_gaps' ? 'ok' : 'warn',
    figures: [
      { label: 'Wall time', value: duration(side.wall_seconds) },
      { label: 'Calls', value: count(t.calls) },
      { label: 'Spent', value: money(t.run_spend_usd) },
    ],
  };
}

export function header(c) {
  const a = c.first.run;
  const b = c.second.run;
  let tone = 'same';
  if (!c.inputs_identical) tone = 'inputs';
  else if (!c.results_identical) tone = 'variance';
  return {
    crumb: { run: `${b.command} ${short(b.run_id)}`, runHref: `/runs/${encodeURIComponent(b.run_id)}` },
    title: b.task_path || a.task_path || 'no task file',
    first: runCard(c.first, 'first', b.run_id),
    second: runCard(c.second, 'second', a.run_id),
    headline: { text: c.headline, tone },
  };
}

// --- inputs -----------------------------------------------------------------

export function inputs(c) {
  return c.inputs.map((row) => ({
    name: row.name,
    first: row.first === null ? 'not recorded' : row.first,
    second: row.second === null ? 'not recorded' : row.second,
    status: row.counted ? (row.same ? 'same' : 'differs') : 'not an input',
    differs: row.counted && !row.same,
  }));
}

// --- results ----------------------------------------------------------------

export function tiles(c) {
  const n = c.counts;
  return [
    { key: 'in_both', label: 'In both', value: n.in_both },
    { key: 'added', label: 'Added', value: n.added },
    { key: 'removed', label: 'Removed', value: n.removed },
    { key: 'reworded', label: 'Reworded', value: n.reworded },
    { key: 'changed', label: 'Rating, coverage or recommendation changed', value: n.changed },
    { key: 'unchanged', label: 'Unchanged', value: n.unchanged },
  ].map((t) => ({ ...t, zero: t.value === 0 }));
}

const MATCHED_BY = {
  id: 'same id',
  text: 'same text under a new id',
  claims: 'same claims, different text',
};

function rating(value) {
  return value ? { label: value, state: value.replace(/_/g, '-') } : { label: 'not rated', state: 'not-rated' };
}

function sideLines(side, runId) {
  return {
    items: side.items === null ? null : side.items.map((i) => ({
      key: i.key, label: i.label, value: i.value, note: i.note || '',
    })),
    note: side.note || '',
    calls: side.calls.map((call) => ({
      number: call.number,
      href: callPath(runId, String(call.number)),
      text: side.calls.length === 1 ? 'open the call' : `call ${call.number}`,
    })),
    stage: side.position ? `${side.position}` : '',
  };
}

const MARKS = {
  same: { text: 'same', tone: 'same' },
  'first difference': { text: 'first difference', tone: 'first' },
  'also differs': { text: 'also differs', tone: 'also' },
};

export function chain(m, c) {
  const a = c.first.run.run_id;
  const b = c.second.run.run_id;
  const first = m.chain.find((s) => s.state === 'first difference');
  return m.chain.map((s) => ({
    n: s.n,
    title: s.title,
    stage: s.stage,
    stageHref: s.second.position ? stagePath(b, s.stage) : s.first.position ? stagePath(a, s.stage) : null,
    state: s.state.replace(/ /g, '-'),
    mark: s.state === 'also differs' && first
      ? { text: `also differs, after step ${first.n}`, tone: 'also' }
      : MARKS[s.state],
    changed: s.changed,
    first: sideLines(s.first, a),
    second: sideLines(s.second, b),
  }));
}

function results(r) {
  return {
    rating: rating(r.evidence_class),
    killed: r.enumerated_defects ? `${count(r.covered_defects)} of ${count(r.enumerated_defects)} killed` : '',
    coverage: r.coverage_status || 'no coverage record',
    recommended: r.recommended.length ? r.recommended.join(', ') : 'none',
  };
}

export function differences(c) {
  const a = c.first.run.run_id;
  const b = c.second.run.run_id;
  const out = [];
  for (const m of c.matched) {
    if (!m.reworded && !m.changes.length) continue;
    out.push({
      key: m.second_id,
      reworded: m.reworded ? {
        badge: 'reworded',
        id: m.second_id,
        href: obligationPath(b, m.second_id),
        renamed: m.first_id !== m.second_id ? m.first_id : '',
        why: MATCHED_BY[m.matched_by],
        claims: m.second_claims.join(', '),
        first: m.first_description,
        second: m.second_description,
        words: words(m.first_description, m.second_description),
      } : null,
      changed: m.changes.length ? {
        badge: `${m.changes.join(', ')} changed`,
        id: m.second_id,
        href: obligationPath(b, m.second_id),
        firstHref: obligationPath(a, m.first_id),
        changes: m.changes,
        first: results(m.first),
        second: results(m.second),
        chain: chain(m, c),
      } : null,
    });
  }
  const added = c.added.map((o) => ({ badge: 'added', id: o.id, href: obligationPath(b, o.id), text: o.description }));
  const removed = c.removed.map((o) => ({ badge: 'removed', id: o.id, href: obligationPath(a, o.id), text: o.description }));
  return { matched: out, added, removed };
}

export function runLevel(c) {
  return {
    differ: c.run_level.filter((v) => !v.same).map((v) => ({
      name: v.name,
      first: v.first === null ? 'not recorded' : v.first,
      second: v.second === null ? 'not recorded' : v.second,
      counted: v.counted,
    })),
    same: c.run_level.filter((v) => v.same).map((v) => v.name),
  };
}

// --- time, calls and spend --------------------------------------------------

const KIND_LABELS = { local: 'local', model: 'model', 'sandboxed tests': 'sandboxed tests' };

export function stages(c) {
  const rows = c.stages.map((s, i) => {
    const total = s.replayed + s.reused + s.asked_again;
    let segments = [];
    let text;
    if (total) {
      segments = [
        { kind: 'replayed', n: s.replayed },
        { kind: 'reused', n: s.reused },
        { kind: 'live', n: s.asked_again },
      ].filter((g) => g.n).map((g) => ({ ...g, pct: (100 * g.n) / total }));
      text = [
        s.replayed ? `${count(s.replayed)} replayed` : '',
        s.reused ? `${count(s.reused)} reused, no call made` : '',
        s.asked_again ? `${count(s.asked_again)} asked again` : '',
      ].filter(Boolean).join(' · ');
    } else {
      const kind = s.kind === 'sandboxed tests' ? 'sandboxed' : 'local';
      segments = [{ kind, n: 1, pct: 100 }];
      text = s.kind === 'sandboxed tests' ? 'tests run in the sandbox, no model call' : 'local work, no model';
    }
    const spentBoth = s.first_spend_usd || s.second_spend_usd;
    return {
      n: s.second_position || s.first_position || i + 1,
      name: s.name,
      href: s.second_position ? stagePath(c.second.run.run_id, s.name) : null,
      kind: KIND_LABELS[s.kind] || s.kind || '',
      wall: `${duration(s.first_seconds)} → ${duration(s.second_seconds)}`,
      calls: s.first_calls || s.second_calls ? arrow(count(s.first_calls), count(s.second_calls)) : '—',
      segments,
      text,
      reusedFrom: s.reused_from.length ? `established against ${s.reused_from.map((r) => r.slice(0, 7)).join(', ')}` : '',
      spent: spentBoth ? `${money(s.first_spend_usd)} → ${money(s.second_spend_usd)}` : '—',
      change: spentBoth ? change(s.spend_change_usd) : { text: '—', tone: 'same' },
    };
  });
  const sum = (k) => c.stages.reduce((n, s) => n + s[k], 0);
  const whole = {
    wall: `${duration(c.first.wall_seconds)} → ${duration(c.second.wall_seconds)}`,
    calls: arrow(count(c.first.totals.calls), count(c.second.totals.calls)),
    text: [
      `${count(sum('replayed'))} replayed`,
      `${count(sum('reused'))} reused`,
      `${count(sum('asked_again'))} asked again`,
    ].join(' · '),
    spent: `${money(c.first.totals.run_spend_usd)} → ${money(c.second.totals.run_spend_usd)}`,
    change: change(c.second.totals.run_spend_usd - c.first.totals.run_spend_usd),
  };
  return { rows, whole };
}

export function screen(c) {
  return {
    header: header(c),
    inputs: inputs(c),
    tiles: tiles(c),
    differences: differences(c),
    runLevel: runLevel(c),
    stages: stages(c),
    command_line: `acceptance run ${c.second.run.run_id} --compare ${c.first.run.run_id}`,
  };
}
