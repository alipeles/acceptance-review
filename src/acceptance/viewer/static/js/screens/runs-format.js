// What each Runs-screen cell says, from one `RunListEntry` of the read layer
// (`acceptance.runs.RunListEntry`, the same structure `acceptance runs --json`
// prints). Pure functions with no DOM, so tests can run them on their own.
//
// The result is shown exactly as stored. A verdict is the review state's own
// value (`incomplete`, `no_material_gaps`, ...): never reworded, and a bounded
// positive result is never called passed or proven.

const DASH = '—';

export const FILTERS = [
  { id: 'all', label: 'All', test: () => true },
  { id: 'check', label: 'check', test: (entry) => entry.run.command === 'check' },
  { id: 'decompose', label: 'decompose', test: (entry) => entry.run.command === 'decompose' },
  { id: 'failed', label: 'Failed', test: (entry) => entry.run.status === 'failed' },
];

export function filterCounts(entries) {
  const counts = {};
  for (const f of FILTERS) counts[f.id] = entries.filter(f.test).length;
  return counts;
}

export function applyFilter(entries, id) {
  const filter = FILTERS.find((f) => f.id === id) || FILTERS[0];
  return entries.filter(filter.test);
}

const DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

function pad(n) {
  return String(n).padStart(2, '0');
}

function startOfDay(date) {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate());
}

// "Today 14:02", "Yesterday 17:30", "Mon 09:40", "1 Nov 09:00", or, in another
// year, "1 Nov 2025", in the viewer's local time. Short enough for one line of
// the Started column. `now` is a parameter so tests are fixed.
export function started(iso, now = new Date()) {
  const when = new Date(iso);
  if (Number.isNaN(when.getTime())) return iso;
  const clock = `${pad(when.getHours())}:${pad(when.getMinutes())}`;
  const days = Math.round((startOfDay(now) - startOfDay(when)) / 86400000);
  if (days === 0) return `Today ${clock}`;
  if (days === 1) return `Yesterday ${clock}`;
  if (days > 1 && days < 7) return `${DAYS[when.getDay()]} ${clock}`;
  const day = `${when.getDate()} ${MONTHS[when.getMonth()]}`;
  return when.getFullYear() === now.getFullYear() ? `${day} ${clock}` : `${day} ${when.getFullYear()}`;
}

function shortRevision(rev) {
  if (rev === '<working-tree>') return 'working tree';
  return /^[0-9a-f]{8,}$/.test(rev) ? rev.slice(0, 7) : rev;
}

export function revisions(run) {
  if (!run.base && !run.head) return 'no revisions';
  return `${run.base ? shortRevision(run.base) : '?'} → ${run.head ? shortRevision(run.head) : '?'}`;
}

export function task(entry) {
  const run = entry.run;
  const sub = [`run ${run.run_id}`];
  if (run.continues) sub.push(`continues ${run.continues.slice(0, 8)}`);
  return { title: run.task_path || 'no task file', sub: sub.join(' · ') };
}

const VERDICT_TONES = {
  no_material_gaps: 'ok',
  incomplete: 'warn',
  needs_clarification: 'warn',
  needs_non_code_review: 'warn',
  unable_to_determine: 'warn',
};

// { text, tone, detail }. `text` is `entry.result`, unchanged.
export function result(entry) {
  const run = entry.run;
  const text = entry.result;
  if (run.status === 'failed') {
    const where = run.error && run.error.stage
      ? `Stopped at ${run.error.stage}`
      : 'Stopped before its first step';
    const why = run.error && run.error.message ? `: ${run.error.message}` : '';
    return { text, tone: 'fail', detail: where + why };
  }
  if (run.status === 'interrupted') {
    const where = run.error && run.error.stage ? `Interrupted at ${run.error.stage}` : 'Interrupted';
    return { text, tone: 'fail', detail: where };
  }
  if (run.status === 'running') return { text, tone: 'plain', detail: 'Still going, or ended without a record' };
  const verdict = run.outcome && run.outcome.verdict;
  if (verdict === 'no_material_gaps') {
    return { text, tone: 'ok', detail: 'at the achievable evidence tier' };
  }
  const detail = entry.format_supported ? '' : 'written in a format this version cannot open';
  return { text, tone: VERDICT_TONES[verdict] || 'plain', detail };
}

// { live, replayed, livePct, text } or, for a run recorded before totals
// existed, { missing: true, text }.
export function modelCalls(run) {
  const totals = run.totals;
  if (!totals) return { missing: true, text: 'not recorded for this run' };
  const live = totals.provider_calls;
  const replayed = totals.replayed_calls;
  const all = live + replayed;
  const livePct = all ? (100 * live) / all : 0;
  return {
    live,
    replayed,
    livePct,
    text: `${live.toLocaleString('en-US')} live · ${replayed.toLocaleString('en-US')} replayed`,
  };
}

export function seconds(value) {
  if (value === null || value === undefined) return DASH;
  if (value < 60) return `${value.toFixed(1)}s`;
  const whole = Math.round(value);
  const h = Math.floor(whole / 3600);
  const m = Math.floor((whole % 3600) / 60);
  const s = whole % 60;
  return h ? `${h}h ${pad(m)}m` : `${m}m ${pad(s)}s`;
}

export function money(value) {
  if (value === null || value === undefined) return DASH;
  return `$${value.toFixed(4)}`;
}

// Every cell of one row, as text, in the column order of RUN_COLUMNS.
export function row(entry, now = new Date()) {
  const run = entry.run;
  const totals = run.totals;
  return {
    started: started(run.started_at, now),
    command: run.command,
    task: task(entry),
    revisions: revisions(run),
    result: result(entry),
    model_calls: modelCalls(run),
    time: seconds(entry.wall_seconds),
    spent: money(totals ? totals.run_spend_usd : null),
    evidence_cost: money(totals ? totals.evidence_cost_usd : null),
  };
}
