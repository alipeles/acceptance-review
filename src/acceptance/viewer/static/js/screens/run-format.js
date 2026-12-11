// What each figure on the Run screen says, from one `RunView` of the read layer
// (`acceptance.runs.RunView`, the structure `acceptance run <id> --json`
// prints). Pure functions with no DOM, so tests can run them on their own.
//
// Every figure is a field of the RunView, formatted. The two that are
// arithmetic over fields are named where they are made: a run's model-call
// total time beside its wall time, and the part of its evidence cost recorded
// before this run (evidence cost less spend). Stored words (the result, a
// step's name, the reason a step did nothing, an error) are shown as stored.

import { label, money, result as runResult, revisions, seconds, since } from './runs-format.js';

const DASH = '—';

// --- small formats ----------------------------------------------------------

export function count(n) {
  return Number(n).toLocaleString('en-US');
}

// "7.37M", "92.2k", "822": three significant figures past a thousand.
export function compact(n) {
  if (n >= 1e6) return `${(n / 1e6).toPrecision(3)}M`;
  if (n >= 1e3) return `${(n / 1e3).toPrecision(3)}k`;
  return String(n);
}

// A duration as the screen shows it: "<0.1s" for a step too quick to read,
// "0.0s" for none at all, otherwise as the Runs screen shows a run's time.
export function duration(value) {
  if (value === null || value === undefined) return DASH;
  if (value > 0 && value < 0.05) return '<0.1s';
  return seconds(value);
}

// Milliseconds since the epoch for a stored ISO time. Python writes six
// digits of fraction, which `Date` does not promise to read, so the fraction
// is taken apart here.
export function instant(iso) {
  if (!iso) return null;
  const match = /^(.*T\d\d:\d\d:\d\d)(?:\.(\d+))?(.*)$/.exec(iso);
  if (!match) return null;
  const whole = Date.parse(`${match[1]}${match[3] || 'Z'}`);
  if (Number.isNaN(whole)) return null;
  const fraction = match[2] ? Number(`0.${match[2]}`) * 1000 : 0;
  return whole + fraction;
}

const DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

function pad(n) {
  return String(n).padStart(2, '0');
}

// "Wed 9 Dec 2026, 14:02:11", in the viewer's local time.
export function startedAt(iso) {
  const ms = instant(iso);
  if (ms === null) return iso;
  const d = new Date(ms);
  return `${DAYS[d.getDay()]} ${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}, `
    + `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}

// --- the header ---------------------------------------------------------------

// A run's status as it stands now (#463): the read layer's `progress.status`,
// which is the stored status except that a run stored as running whose
// process is gone is `interrupted`.
export function status(view) {
  return view.progress ? view.progress.status : view.summary.run.status;
}

// True while the screen should keep reading the run again: it is going and
// its process is known to be alive.
export function isWatched(view) {
  return status(view) === 'running' && Boolean(view.progress) && view.progress.process_alive === true;
}

// What the outcome box says for a run still going: the step it is in and how
// long the run has been going, at `now`.
function going(view, now) {
  const progress = view.progress;
  const run = view.summary.run;
  if (!progress || progress.process_alive !== true) {
    return run.pid !== null && run.pid !== undefined
      ? 'Started on another machine; cannot tell if it is still going'
      : 'Still going, or ended without a record';
  }
  const elapsed = duration(since(run.started_at, now));
  const step = progress.current ? `In ${progress.current.name}` : 'Between steps';
  return `${step} · ${elapsed} so far`;
}

export function header(view, now = Date.now()) {
  const summary = view.summary;
  const run = summary.run;
  const meta = [
    { text: run.command },
    { text: revisions(run) },
    { text: `run ${run.run_id}` },
    { text: startedAt(run.started_at) },
  ];
  if (run.continues) {
    meta.push({
      text: 'continues ',
      link: { text: run.continues.slice(0, 8), href: `/runs/${encodeURIComponent(run.continues)}` },
    });
  }
  meta.push({ text: `mode ${run.mode}` });

  const state = status(view);
  const shown = runResult({ run, result: summary.result, format_supported: true, status: state });
  const error = stopped(run, view.progress);
  if (state === 'running') shown.detail = going(view, now);
  const live = isWatched(view);
  const named = label(summary);
  return {
    crumb: `${run.command} ${run.run_id.slice(0, 8)}`,
    title: named.title,
    // The task file, shown beside the label in smaller type (#492); null when
    // the title already is the file name.
    taskFile: named.file,
    meta,
    // A run that stopped says where and why once, in `error`, not twice.
    result: { ...shown, detail: error ? '' : shown.detail, rationale: summary.rationale || '' },
    error,
    running: state === 'running',
    totals: totals(summary, live ? since(run.started_at, now) : null),
    obligations: obligationsLink(summary),
  };
}

// The way into the run's obligations (#461), when it saved any.
function obligationsLink(summary) {
  const parts = summary.parts;
  const saved = parts.review || parts.outputs.some((o) => o === 'synthesis' || o === 'obligation linking');
  if (!saved) return null;
  return {
    text: 'Follow an obligation from the task to its rating →',
    href: `/runs/${encodeURIComponent(summary.run.run_id)}/obligations`,
  };
}

// For a run that did not complete: where it stopped and the error, as stored.
// A run stored as running whose process is gone (#463) stopped in the last
// step it reached, and recorded no error.
export function stopped(run, progress = null) {
  if (run.status === 'running' && progress && progress.status === 'interrupted') {
    return {
      stage: progress.last_stage,
      where: progress.last_stage
        ? `Interrupted in ${progress.last_stage}`
        : 'Interrupted before its first step',
      error: 'Its process ended without recording an end, so no error was recorded.',
    };
  }
  if (run.status !== 'failed' && run.status !== 'interrupted') return null;
  const error = run.error;
  const where = error && error.stage
    ? `Stopped in ${error.stage}`
    : 'Stopped outside every step';
  return {
    stage: error ? error.stage : null,
    where,
    error: error ? `${error.type}: ${error.message}` : 'no error was recorded',
  };
}

// `elapsed` is how long a run still going has been going; null otherwise.
export function totals(summary, elapsed = null) {
  const t = summary.totals;
  const going = elapsed !== null;
  const wall = duration(going ? elapsed : summary.wall_seconds);
  let wallSub = going ? 'so far; the run is still going' : 'no live model call in this run';
  if (going) {
    if (t.call_seconds !== null && t.call_seconds !== undefined) {
      wallSub = `so far; ${duration(t.call_seconds)} inside finished model calls`;
    }
  } else if (t.call_seconds !== null && t.call_seconds !== undefined) {
    const inCalls = duration(t.call_seconds);
    wallSub = inCalls === wall
      ? 'all of it inside model calls'
      // "Side by side" only against a known wall time: a run that died
      // without an end has none to compare with.
      : `${inCalls} inside model calls${summary.wall_seconds !== null
        && summary.wall_seconds !== undefined && t.call_seconds > summary.wall_seconds
        ? ', run side by side' : ''}`;
  }
  // Evidence cost less spend: what the replayed answers cost when recorded.
  const earlier = t.evidence_cost_usd - t.run_spend_usd;
  const soFar = going ? ' so far' : '';
  return [
    { key: 'wall', label: 'Wall time', value: wall, sub: wallSub },
    {
      key: 'spent',
      label: `Spent this run${soFar}`,
      value: money(t.run_spend_usd),
      sub: `Anthropic ${money(t.anthropic_run_spend_usd)} · other ${money(t.other_run_spend_usd)}`,
    },
    {
      key: 'evidence',
      label: `Evidence cost${soFar}`,
      value: money(t.evidence_cost_usd),
      sub: t.replayed_calls ? `includes ${money(earlier)} recorded earlier` : 'all of it spent this run',
    },
    {
      key: 'calls',
      label: `Model calls${soFar}`,
      value: count(t.calls),
      sub: `${count(t.provider_calls)} live · ${count(t.replayed_calls)} replayed`,
    },
    {
      key: 'tokens',
      label: `Tokens${soFar}`,
      value: `${compact(t.prompt_tokens)} in`,
      sub: `${compact(t.completion_tokens)} out`,
    },
  ];
}

// --- the timeline ---------------------------------------------------------------

// Which of the four kinds of work (kinds.js) a step's bar is drawn as.
export function work(stage) {
  const kind = stage.line.kind;
  if (kind === 'sandboxed tests') return 'sandboxed';
  if (kind === 'local') return 'local';
  if (stage.usage.provider_calls > 0) return 'live';
  if (stage.usage.replayed_calls > 0) return 'replayed';
  return 'local';
}

function kindLabel(stage) {
  const kind = stage.line.kind;
  if (kind !== 'model') return kind;
  const { provider_calls: live, replayed_calls: replayed } = stage.usage;
  if (live && replayed) return 'model · live and replayed';
  if (live) return 'model · live';
  if (replayed) return 'model · replayed';
  return 'model · no call made';
}

function counted(c) {
  return `${count(c.count)} ${c.noun}`;
}

function givenProduced(line) {
  if (line.status === 'failed') {
    return line.given ? `${counted(line.given)} → stopped here` : 'stopped here';
  }
  if (line.given && line.produced) return `${counted(line.given)} → ${counted(line.produced)}`;
  if (line.produced) return counted(line.produced);
  if (line.given) return counted(line.given);
  return '';
}

function callsText(usage) {
  const parts = [];
  if (usage.provider_calls) parts.push(`${count(usage.provider_calls)} live`);
  if (usage.replayed_calls) parts.push(`${count(usage.replayed_calls)} replayed`);
  return parts.join(' · ');
}

// The time under a step's wall time: what its live calls add up to when that
// differs from the wall time, or else what its calls took when recorded.
export function wallSub(line) {
  const wall = duration(line.seconds);
  if (line.call_seconds !== null && line.call_seconds !== undefined) {
    const inCalls = duration(line.call_seconds);
    return inCalls === wall ? '' : `${inCalls} in calls`;
  }
  if (line.recorded_call_seconds !== null && line.recorded_call_seconds !== undefined) {
    return `${duration(line.recorded_call_seconds)} recorded`;
  }
  return '';
}

function spend(usage) {
  if (!usage.provider_calls && !usage.replayed_calls) return { spent: '', spentSub: '' };
  const spent = money(usage.run_spend_usd);
  const recorded = money(usage.evidence_cost_usd);
  return { spent, spentSub: recorded === spent ? '' : `${recorded} recorded` };
}

const TICK_STEPS = [0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600,
  900, 1800, 3600, 7200];

// A point on the axis: "2:00" on a run of a minute or more, else seconds with
// as many decimals as `step` needs ("0s", "0.5s", "0.05s").
function clock(value, span, step) {
  if (span >= 60) {
    const whole = Math.round(value);
    const h = Math.floor(whole / 3600);
    const m = Math.floor((whole % 3600) / 60);
    const s = whole % 60;
    return h ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`;
  }
  const places = step < 0.1 ? 2 : step < 1 ? 1 : 0;
  return `${value.toFixed(places)}s`;
}

// The shared time axis: from the run's start to its end, with up to four
// labelled ticks and the run's length at the right.
export function axis(span) {
  const step = TICK_STEPS.find((s) => span / s <= 4) || TICK_STEPS[TICK_STEPS.length - 1];
  const ticks = [];
  for (let i = 0; i * step < span; i += 1) {
    const t = i * step;
    const pct = span ? (100 * t) / span : 0;
    // Leave room for the run's length, written at the right-hand end.
    if (t > 0 && pct > 72) break;
    ticks.push({ label: clock(t, span, step), pct });
  }
  const end = span >= 60 ? clock(span, span, step) : `${span.toFixed(span < 1 ? 2 : 1)}s`;
  return { span, ticks, end };
}

function bar(line, start, span) {
  const from = instant(line.started_at);
  const to = instant(line.ended_at);
  if (from === null || to === null || !span) return null;
  const left = Math.min(100, Math.max(0, (100 * (from - start)) / 1000 / span));
  const width = Math.min(100 - left, Math.max(0, (100 * (to - from)) / 1000 / span));
  return { left, width };
}

// { timed: true, axis, rows } for a run with `stages.jsonl`, or
// { timed: false, why, rows } with one row per call label for a run recorded
// before steps were timed.
//
// For a run still going (#463), the finished steps are followed by the step
// it is in, its bar running to `now`, and the steps still to come, greyed,
// in order. For a run whose process died, by the step it was in.
export function timeline(view, now = Date.now()) {
  const runId = view.summary.run.run_id;
  if (view.stages === null || view.stages === undefined) return untimed(view.summary);
  const run = view.summary.run;
  const watched = isWatched(view);
  const start = instant(run.started_at);
  const ends = view.stages.map((s) => instant(s.line.ended_at)).filter((v) => v !== null);
  const end = Math.max(instant(run.ended_at) ?? start, ...ends, ...(watched ? [now] : []));
  const span = start === null ? 0 : (end - start) / 1000;
  const rows = finishedRows(view, runId, start, span);
  const progress = view.progress;
  if (progress && progress.status !== 'completed') {
    const current = progress.current;
    if (current) rows.push(currentRow(current, rows.length + 1, runId, progress, start, span, now));
    if (progress.status === 'running') {
      for (const step of progress.upcoming) rows.push(upcomingRow(step, rows.length + 1));
    }
  }
  return { timed: true, axis: axis(span), rows };
}

// The kind of work an unfinished step's bar is drawn as.
function stepWork(step) {
  if (step.kind === 'sandboxed tests') return 'sandboxed';
  if (step.kind !== 'model') return 'local';
  if (step.usage && step.usage.provider_calls > 0) return 'live';
  if (step.usage && step.usage.replayed_calls > 0) return 'replayed';
  return 'local';
}

function currentRow(step, n, runId, progress, start, span, now) {
  const usage = step.usage || { provider_calls: 0, replayed_calls: 0 };
  const going = progress.status === 'running';
  const live = going && progress.process_alive === true;
  const from = instant(step.started_at);
  let shownBar = null;
  if (live && from !== null && start !== null && span) {
    const left = Math.min(100, Math.max(0, (100 * (from - start)) / 1000 / span));
    shownBar = { left, width: Math.max(0, 100 - left) };
  }
  const calls = `${count(step.calls)} ${step.calls === 1 ? 'call' : 'calls'} completed so far`;
  return {
    n,
    name: step.name,
    phase: step.phase || '',
    // An interrupted step is drawn as a failed one, which adds its status.
    kind: going ? `${step.kind || 'step'} · running` : step.kind || 'step',
    work: stepWork(step),
    io: going ? calls : `interrupted here · ${calls.replace(' so far', '')}`,
    skipped: false,
    failed: !going,
    current: going,
    upcoming: false,
    status: going ? 'running' : 'interrupted',
    // The count of lines in `calls.jsonl` the read layer attributes to it.
    callsSoFar: step.calls,
    bar: shownBar,
    wall: live ? duration(since(step.started_at, now)) : '',
    wallSub: live ? 'so far' : '',
    calls: callsText(usage),
    tokens: usage.provider_calls || usage.replayed_calls
      ? `${count(usage.prompt_tokens)} / ${count(usage.completion_tokens)}`
      : '',
    ...spend(usage),
    href: `/runs/${encodeURIComponent(runId)}/stages/${encodeURIComponent(step.name)}`,
  };
}

function upcomingRow(step, n) {
  return {
    n,
    name: step.name,
    phase: step.phase || '',
    kind: step.kind || '',
    work: stepWork(step),
    io: 'not started',
    skipped: false,
    failed: false,
    current: false,
    upcoming: true,
    status: 'not started',
    bar: null,
    wall: '',
    wallSub: '',
    calls: '',
    tokens: '',
    spent: '',
    spentSub: '',
    // Not a link: a step that has not started has nothing to show.
    href: null,
  };
}

function finishedRows(view, runId, start, span) {
  return view.stages.map((stage, i) => {
    const line = stage.line;
    const skipped = line.skipped_because || '';
    return {
      n: i + 1,
      name: line.name,
      phase: stage.phase || '',
      kind: kindLabel(stage),
      work: work(stage),
      io: skipped || givenProduced(line),
      skipped: Boolean(skipped),
      failed: line.status === 'failed',
      status: line.status,
      bar: bar(line, start, span),
      wall: duration(line.seconds),
      wallSub: wallSub(line),
      calls: callsText(stage.usage),
      tokens: stage.usage.provider_calls || stage.usage.replayed_calls
        ? `${count(stage.usage.prompt_tokens)} / ${count(stage.usage.completion_tokens)}`
        : '',
      ...spend(stage.usage),
      href: `/runs/${encodeURIComponent(runId)}/stages/${encodeURIComponent(line.name)}`,
    };
  });
}

export const UNTIMED_WHY = 'This run was recorded before each step’s start and end were '
  + 'saved, so there is no timeline. Its model calls are shown below by the stage that made '
  + 'them.';

function untimed(summary) {
  const rows = summary.by_label.map((usage, i) => ({
    n: i + 1,
    name: usage.stage,
    calls: callsText(usage),
    callTime: usage.call_seconds === null || usage.call_seconds === undefined
      ? '' : `${duration(usage.call_seconds)} in calls`,
    tokens: `${count(usage.prompt_tokens)} / ${count(usage.completion_tokens)}`,
    ...spend(usage),
  }));
  return { timed: false, why: UNTIMED_WHY, rows };
}

// Rows with a heading before each change of phase, for drawing.
export function grouped(rows) {
  const out = [];
  let phase = null;
  for (const row of rows) {
    if (row.phase !== phase) {
      phase = row.phase;
      if (phase) out.push({ group: phase });
    }
    out.push(row);
  }
  return out;
}

export const EXPLAIN = 'Wall time is how long a step took on the clock. The time under it is '
  + 'how long its model calls took added together, which is more than the wall time when the '
  + 'step sent calls side by side. For a replayed step it is how long the calls took when they '
  + 'were recorded, since a replayed call takes no time in this run.';

// `now` (milliseconds) is when the screen is drawn; a parameter so tests are
// fixed. It matters only for a run still going.
export function screen(view, now = Date.now()) {
  return { header: header(view, now), timeline: timeline(view, now), watched: isWatched(view) };
}
