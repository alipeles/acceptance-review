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

// A run's status as it stands now: the read layer's `status`, which is the
// stored one except that a run stored as running whose process is gone is
// `interrupted` (#463). An entry from before that field falls back to the
// stored status.
export function status(entry) {
  return entry.status || entry.run.status;
}

export function isRunning(entry) {
  return status(entry) === 'running';
}

// True while the run is going and its process is known to be alive, so the
// screen keeps reading it again. A run stored as running whose process
// cannot be checked (one recorded before process ids were, or on another
// machine) is not watched: it would be read again for ever.
export function isWatched(entry) {
  return isRunning(entry) && entry.process_alive === true;
}

// Seconds from a stored ISO time to `now` (a Date or milliseconds). Python
// writes six digits of fraction, which `Date` does not promise to read, so
// the fraction is taken apart here, as run-format.js's `instant` does; the
// elapsed time and the time axis then agree.
export function since(iso, now = new Date()) {
  const match = /^(.*T\d\d:\d\d:\d\d)(?:\.(\d+))?(.*)$/.exec(iso || '');
  if (!match) return null;
  const whole = Date.parse(`${match[1]}${match[3] || 'Z'}`);
  if (Number.isNaN(whole)) return null;
  const when = whole + (match[2] ? Number(`0.${match[2]}`) * 1000 : 0);
  return Math.max(0, (Number(now) - when) / 1000);
}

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

// What the run is about, from the read layer's `label` (#492): the label the
// model wrote, or, for a run without one, the first sentence of its Task
// section, or else the file name. `file` is the task file, shown beside the
// label in smaller type; null when the title already is the file name.
export function label(entry) {
  const run = entry.run;
  const stored = entry.label;
  if (!stored || stored.source === 'file name') {
    return { title: run.task_path || (stored && stored.text) || 'no task file', file: null };
  }
  return { title: stored.text, file: run.task_path || stored.task_file || null };
}

export function task(entry) {
  const run = entry.run;
  const sub = [`run ${run.run_id}`];
  if (run.continues) sub.push(`continues ${run.continues.slice(0, 8)}`);
  return { ...label(entry), sub: sub.join(' · ') };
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
  const now = status(entry);
  if (now === 'running') {
    if (entry.process_alive === null && run.pid !== undefined && run.pid !== null) {
      return { text, tone: 'running', detail: 'Started on another machine; cannot tell if it is still going' };
    }
    if (entry.process_alive === null || entry.process_alive === undefined) {
      return { text, tone: 'running', detail: 'Still going, or ended without a record' };
    }
    return { text, tone: 'running', detail: entry.stage ? `In ${entry.stage}` : 'Starting' };
  }
  if (now === 'interrupted' && run.status === 'running') {
    const where = entry.stage ? `Interrupted in ${entry.stage}` : 'Interrupted before its first step';
    return { text, tone: 'fail', detail: `${where}: its process ended without recording an end` };
  }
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
  const verdict = run.outcome && run.outcome.verdict;
  if (verdict === 'no_material_gaps') {
    return { text, tone: 'ok', detail: 'at the achievable evidence tier' };
  }
  const detail = entry.format_supported ? '' : 'written in a format this version cannot open';
  return { text, tone: VERDICT_TONES[verdict] || 'plain', detail };
}

// { live, replayed, livePct, text } or, for a run recorded before totals
// existed, { missing: true, text }.
export function modelCalls(run, soFar = null) {
  // A run still going has no stored totals yet; its figures so far stand in.
  const totals = run.totals || soFar;
  if (!totals) return { missing: true, text: 'not recorded for this run' };
  const live = totals.provider_calls;
  const replayed = totals.replayed_calls;
  const all = live + replayed;
  const livePct = all ? (100 * live) / all : 0;
  return {
    live,
    replayed,
    livePct,
    liveText: live.toLocaleString('en-US'),
    replayedText: replayed.toLocaleString('en-US'),
    text: `${live.toLocaleString('en-US')} live · ${replayed.toLocaleString('en-US')} replayed`,
  };
}

// `1.4 MB`, `812 KB`: decimal units, as `acceptance runs prune` prints them.
export function bytes(count) {
  let value = count || 0;
  for (const unit of ['B', 'KB', 'MB', 'GB']) {
    if (value < 1000 || unit === 'GB') return unit === 'B' ? `${Math.trunc(value)} B` : `${value.toFixed(1)} ${unit}`;
    value /= 1000;
  }
  return `${value} GB`;
}

// The line under the Runs screen's title: how much space run records take.
export function diskSpace(listing) {
  const n = listing.runs.length + listing.unreadable.length;
  return `Run records take ${bytes(listing.disk_bytes)} on this machine, in .acceptance/runs/ `
    + `(${n} ${n === 1 ? 'run' : 'runs'}). Nothing is deleted automatically.`;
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
  const running = isRunning(entry);
  // A run still going, or one whose process died, has no stored totals; its
  // figures as far as it got stand in.
  const soFar = entry.totals_so_far || null;
  const totals = run.totals || soFar;
  return {
    started: started(run.started_at, now),
    command: run.command,
    task: task(entry),
    revisions: revisions(run),
    result: result(entry),
    model_calls: modelCalls(run, soFar),
    // A run whose process is known to be alive: how long it has been going,
    // at `now`. One that cannot be checked gets no time, rather than one that
    // grows for ever.
    time: seconds(running && entry.process_alive === true
      ? since(run.started_at, now) : entry.wall_seconds),
    spent: money(totals ? totals.run_spend_usd : null),
    evidence_cost: money(totals ? totals.evidence_cost_usd : null),
  };
}
