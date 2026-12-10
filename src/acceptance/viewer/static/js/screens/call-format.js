// What the Call screen says, from one `CallDetail` of the read layer
// (`acceptance.runs.CallDetail`, the structure `acceptance run <id> --call
// <key or number> --json` prints). Pure functions with no DOM, so tests can
// run them on their own; `acceptance.call_text` prints the same sections, in
// the same words, for the terminal.
//
// Stored words and values (a message, a reason, a control, a stop reason) are
// shown as stored, with a stored null written "none". A figure the record does
// not hold is left out, never estimated.

import { money } from './runs-format.js';
import { count, duration } from './run-format.js';
import { controls, label, stagePath, tree } from './stage-format.js';

// A text longer than this starts collapsed, showing its first PREVIEW
// characters, so a request of 20,000 tokens opens without laying out all of it.
export const LONG = 3000;
export const PREVIEW = 600;

export function callPath(runId, number) {
  return `/runs/${encodeURIComponent(runId)}/calls/${number}`;
}

export function obligationPath(runId, id) {
  return `/runs/${encodeURIComponent(runId)}/obligations/${encodeURIComponent(id)}`;
}

// A stored text as the screen draws it: whole, or collapsed to a preview.
export function text(value) {
  const s = String(value ?? '');
  const long = s.length > LONG;
  return { text: s, characters: s.length, long, preview: long ? s.slice(0, PREVIEW) : s };
}

function plural(n, one, many) {
  return `${count(n)} ${n === 1 ? one : many}`;
}

function usageNumber(usage, name) {
  const v = usage ? usage[name] : undefined;
  return typeof v === 'number' ? v : null;
}

// --- the header -------------------------------------------------------------

function stepText(detail) {
  const step = detail.call.step || detail.call.stage;
  return detail.step_position ? `${detail.step_position} ${step}` : step;
}

function neighbour(detail, link, side) {
  if (!link) return null;
  return {
    text: side === 'previous' ? `← Call ${detail.position_in_step - 1} of ${detail.step_calls}`
      : `Call ${detail.position_in_step + 1} of ${detail.step_calls} →`,
    href: callPath(detail.run_id, link.number),
  };
}

// The controls the request asked for and the ones the provider applied. When
// the two differ both are shown; when they agree, once. Without a recording
// only what the run record holds is known: the applied controls.
export function controlLines(detail) {
  const rec = detail.recording;
  const fromRecord = detail.call.controls;
  if (!rec) {
    if (!fromRecord) return { lines: [], differ: false, note: '' };
    return {
      lines: [{ key: 'applied', label: 'controls applied', value: controls(fromRecord) }],
      differ: false,
      note: 'What the request asked for was in the recording, which is gone.',
    };
  }
  const requested = rec.controls_requested || {};
  const applied = rec.controls_applied;
  if (!Object.keys(requested).length && !applied) return { lines: [], differ: false, note: '' };
  if (applied === null || applied === undefined) {
    return {
      lines: [{ key: 'requested', label: 'controls requested', value: controls(requested) }],
      differ: false,
      note: 'The recording does not say which controls the provider applied.',
    };
  }
  const same = JSON.stringify(sortKeys(requested)) === JSON.stringify(sortKeys(applied));
  if (same) return { lines: [{ key: 'controls', label: 'controls', value: controls(applied) }], differ: false, note: '' };
  return {
    lines: [
      { key: 'requested', label: 'controls requested', value: controls(requested) },
      { key: 'applied', label: 'controls applied', value: controls(applied) },
    ],
    differ: true,
    note: 'The provider did not apply every control the request asked for. A control applied '
      + 'as none was not sent: the call ran without it.',
  };
}

function sortKeys(o) {
  return Object.fromEntries(Object.keys(o).sort().map((k) => [k, o[k]]));
}

export function figures(detail) {
  const call = detail.call;
  const live = call.served_from === 'provider';
  const usage = call.usage || {};
  const out = [];
  const time = live ? call.seconds : call.recorded_seconds;
  if (time !== null && time !== undefined) {
    out.push({ key: 'time', label: 'time', value: live ? duration(time) : `${duration(time)} when recorded` });
  }
  const prompt = usageNumber(usage, 'prompt_tokens');
  const cached = usageNumber(usage, 'cached_tokens');
  const completion = usageNumber(usage, 'completion_tokens');
  const reasoning = usageNumber(usage, 'reasoning_tokens');
  const tokens = [];
  if (prompt !== null) tokens.push(`${count(prompt)} in${cached !== null ? ` (${count(cached)} cached)` : ''}`);
  if (completion !== null) tokens.push(`${count(completion)} out${reasoning !== null ? ` (${count(reasoning)} reasoning)` : ''}`);
  if (tokens.length) out.push({ key: 'tokens', label: 'tokens', value: tokens.join(' · ') });
  const cost = usageNumber(usage, 'cost_usd');
  if (cost !== null) {
    out.push({ key: 'spent', label: 'spent', value: live ? money(cost) : `${money(0)} · ${money(cost)} when recorded` });
  }
  if (call.model) out.push({ key: 'model', label: 'model', value: call.model });
  for (const line of controlLines(detail).lines) out.push(line);
  out.push({ key: 'recording', label: 'recording', value: `${call.key.slice(0, 12)}…`, full: call.key });
  return out;
}

export function header(detail) {
  const call = detail.call;
  const runId = detail.run_id;
  const step = call.step || call.stage;
  const live = call.served_from === 'provider';
  const occurrences = detail.occurrences || [];
  return {
    crumb: {
      run: `run ${runId.slice(0, 8)}`,
      runHref: `/runs/${encodeURIComponent(runId)}`,
      step: stepText(detail),
      stepHref: stagePath(runId, step),
      call: detail.position_in_step
        ? `call ${detail.position_in_step} of ${detail.step_calls}`
        : `call ${call.index + 1}`,
    },
    number: `call ${call.index + 1} of the run`,
    label: call.stage !== step ? call.stage : '',
    question: detail.question || `A call issued under the label ${call.stage}, which this version of the tool does not know.`,
    live,
    answered: live ? 'live, answered by the provider' : 'replayed from its recording',
    figures: figures(detail),
    controls: controlLines(detail),
    stageHref: stagePath(runId, step),
    previous: neighbour(detail, detail.previous, 'previous'),
    next: neighbour(detail, detail.next, 'next'),
    repeated: occurrences.length > 1
      ? `The run sent this same request ${occurrences.length} times: calls ${occurrences.map((i) => i + 1).join(', ')}.`
      : '',
    missing: detail.recording_missing
      ? `The recording of this call has been deleted since the run (it was at ${detail.recording_path}). `
        + 'The usage, time and subjects shown are from the run record.'
      : '',
  };
}

// --- sent to the model: fields ----------------------------------------------

const KIND_LABELS = {
  obligation: 'Obligation',
  claim: 'Claim',
  defect: 'Defect',
  test: 'Test',
  'open question': 'Open question',
  hunk: 'Code region',
};

function typeTags(o) {
  return [o.type, o.explicit === undefined ? null : (o.explicit ? 'explicit' : 'entailed'), o.required_evidence]
    .filter(Boolean).join(', ');
}

function hunkLines(h) {
  return h.new_lines ? `lines ${h.new_start} to ${h.new_start + h.new_lines - 1}` : `removed at line ${h.old_start}`;
}

// One saved record as the Fields view draws it: a title, the stage it came
// from, a few labelled rows, and blocks of stored text.
export function field(runId, f) {
  const from = f.stage
    ? { text: `from ${f.position ? `${f.position} ` : ''}${f.stage}`, href: stagePath(runId, f.stage) }
    : null;
  const base = {
    kind: f.kind,
    id: f.id,
    from,
    citedBy: f.cited_by ? `cited by obligation ${f.cited_by}` : '',
    rows: [],
    blocks: [],
    record: f.record,
  };
  if (f.record === null || f.record === undefined) {
    const what = f.kind === 'whole' ? `the whole ${f.id}` : `${f.kind} ${f.id}`;
    return {
      ...base,
      title: f.kind === 'whole' ? `The whole ${f.id}` : (KIND_LABELS[f.kind] || label(f.kind)),
      missing: `The run saved no record of ${what} before this step. What the model was given about it is in Messages.`,
    };
  }
  const r = f.record;
  if (f.kind === 'whole' && f.id === 'mandate') {
    return { ...base, title: 'The whole mandate', sub: 'the task file as read', blocks: [{ label: 'task text', code: true, ...text(r.task_text) }] };
  }
  if (f.kind === 'whole' && f.id === 'change') {
    const files = r.files || [];
    return {
      ...base,
      title: 'The whole change',
      sub: `${plural(files.length, 'changed file', 'changed files')}, ${r.base_revision || ''}..${r.head_revision || ''}`,
      blocks: files.flatMap((file) => (file.hunks || []).map((h) => ({
        label: `${file.path} · ${hunkLines(h)} · ${file.status}`, code: true, ...text(h.content),
      }))),
    };
  }
  if (f.kind === 'obligation') {
    return {
      ...base,
      title: 'Obligation',
      rows: [
        ['id', r.id, true],
        ['description', r.description],
        ['look for', r.observable_behavior],
        ['type', typeTags(r)],
      ].filter((row) => row[1]),
    };
  }
  if (f.kind === 'claim') {
    const span = r.span || {};
    return {
      ...base,
      title: 'Claim',
      sub: `${r.id}${r.line ? `, line ${r.line}` : ''}`,
      blocks: [{ label: '', prose: true, ...text(span.text) }],
    };
  }
  if (f.kind === 'defect') {
    return {
      ...base,
      title: 'Defect',
      rows: [['id', r.id, true], ['type', r.type], ['description', r.description]].filter((row) => row[1]),
    };
  }
  if (f.kind === 'test') {
    return {
      ...base,
      title: 'Test',
      rows: [['id', r.test_id, true], ['file', r.file, true]].filter((row) => row[1]),
      blocks: r.source ? [{ label: 'source', code: true, ...text(r.source) }] : [],
    };
  }
  if (f.kind === 'hunk') {
    const h = r.hunk || {};
    return {
      ...base,
      title: 'Code region',
      sub: `${r.path} · ${hunkLines(h)} · ${r.status}`,
      blocks: [{ label: h.header || '', code: true, ...text(h.content) }],
    };
  }
  return { ...base, title: KIND_LABELS[f.kind] || label(f.kind), tree: tree(r) };
}

// --- sent to the model: messages --------------------------------------------

function sharingText(s, callLabel) {
  if (!s) return '';
  if (s.same_in_every_call === true) {
    return s.compared === s.calls
      ? `the same in all ${count(s.calls)} ${callLabel} calls`
      : `the same in all ${count(s.compared)} of the ${count(s.calls)} ${callLabel} calls whose recordings remain`;
  }
  if (s.same_in_every_call === false) return `differs between the ${callLabel} calls`;
  if (s.calls === 1) return `the only ${callLabel} call in this run`;
  return `no other ${callLabel} call's recording remains to compare`;
}

export function messages(detail) {
  const rec = detail.recording;
  if (!rec) return [];
  const req = rec.request || {};
  const embedding = !('messages' in req);
  const raw = embedding ? (req.input || []) : (req.messages || []);
  const sharing = new Map((detail.message_sharing || []).map((s) => [s.index, s]));
  return raw.map((m, i) => {
    const content = embedding ? m : m.content;
    const body = text(typeof content === 'string' ? content : JSON.stringify(content));
    const s = sharing.get(i);
    const shared = s ? s.same_in_every_call : null;
    return {
      index: i,
      heading: `${embedding ? 'input' : m.role} · ${i + 1} of ${raw.length}`,
      role: embedding ? 'input' : m.role,
      ...body,
      size: plural(body.characters, 'character', 'characters'),
      shared,
      sharing: sharingText(s, detail.call.stage),
      // The stage's instructions, and anything long, start collapsed.
      collapsed: shared === true || body.long,
    };
  });
}

// --- sent to the model: the answer schema -----------------------------------

function describe(p) {
  if (!p || typeof p !== 'object') return '';
  if (p.enum) return `one of: ${p.enum.join(', ')}`;
  if (p.type === 'array') return `list of ${describe(p.items) || 'items'}`;
  if (Array.isArray(p.type)) return p.type.join(' or ');
  if (p.anyOf) return p.anyOf.map(describe).join(' or ');
  return p.type || 'any';
}

function properties(schema) {
  const target = schema && schema.type === 'array' ? schema.items : schema;
  if (!target || !target.properties) return [];
  const required = new Set(target.required || []);
  return Object.entries(target.properties).map(([name, p]) => ({
    name,
    type: describe(p),
    required: required.has(name),
    description: p.description || '',
    children: properties(p.type === 'array' ? p.items : p),
  }));
}

export function schema(detail) {
  const rec = detail.recording;
  if (!rec || !rec.response_schema) return null;
  const s = rec.response_schema;
  return { name: s.name || '', rows: properties(s.schema || {}), raw: s };
}

// --- the answer -------------------------------------------------------------

const CUT_OFF = new Set(['length', 'max_tokens']);

export function answer(detail) {
  const rec = detail.recording;
  if (!rec) return { missing: 'The recording is gone, and the answer with it.' };
  const raw = typeof rec.response === 'string' ? rec.response : JSON.stringify(rec.response);
  const stop = rec.stop_reason ? `stop reason ${rec.stop_reason}` : '';
  const cutOff = CUT_OFF.has(rec.stop_reason)
    ? 'The answer was cut off before it finished: every judgement it was carrying is missing.'
    : '';
  if (!('messages' in (rec.request || {}))) {
    const vectors = Array.isArray(rec.response) ? rec.response : [];
    const dims = vectors.length && Array.isArray(vectors[0]) ? vectors[0].length : 0;
    return {
      title: 'Answer: embeddings',
      summary: `${plural(vectors.length, 'vector', 'vectors')} of ${plural(dims, 'number', 'numbers')}`,
      tree: null, raw, stop, cutOff,
    };
  }
  if (detail.answer_error) return { title: 'Answer', error: detail.answer_error, tree: null, raw, stop, cutOff };
  const a = detail.answer;
  const parts = a && typeof a === 'object' && !Array.isArray(a)
    ? Object.entries(a).filter(([, v]) => Array.isArray(v)).map(([k, v]) => `${count(v.length)} ${label(k)}`)
    : [];
  return {
    title: parts.length ? `Answer: ${parts.join(' · ')}` : 'Answer',
    tree: tree(a),
    raw,
    stop,
    cutOff,
  };
}

// --- what used this answer --------------------------------------------------

// How many call links an entry shows before folding the rest into its stage.
export const LINKS = 6;

export function usedBy(detail) {
  const runId = detail.run_id;
  const step = detail.call.step || detail.call.stage;
  const rows = (detail.used_by || []).map((u) => {
    const said = [];
    if (u.calls.length) {
      const named = u.named.slice(0, 3).join(', ') + (u.named.length > 3 ? ` and ${count(u.named.length - 3)} more` : '');
      said.push(`${plural(u.calls.length, 'call', 'calls')} named what this call produced (${named})`);
    }
    if (u.reads_output) said.push(`read the output of ${step}`);
    return {
      stage: u.stage,
      title: u.position ? `${u.position} ${u.stage}` : u.stage,
      href: stagePath(runId, u.stage),
      text: said.join('; '),
      total: plural(u.calls.length, 'call', 'calls'),
      calls: u.calls.slice(0, LINKS).map((c) => ({ text: `call ${c.number}`, href: callPath(runId, c.number), key: c.key })),
      more: u.calls.length > LINKS ? `and ${count(u.calls.length - LINKS)} more on the step's screen` : '',
    };
  });
  const obligations = (detail.obligations || []).map((id) => ({ id, href: obligationPath(runId, id) }));
  return {
    rows,
    obligations,
    none: rows.length ? '' : `Nothing later in this run named what this call produced, and no later step read the output of ${step}.`,
  };
}

// --- the screen -------------------------------------------------------------

export function screen(detail) {
  const missing = detail.recording_missing;
  const msgs = messages(detail);
  return {
    header: header(detail),
    fields: (detail.fields || []).map((f) => field(detail.run_id, f)),
    noSubjects: detail.call.subjects ? '' : 'The run record does not say what this call was asked about: it was recorded before calls named their subjects.',
    // The messages identical in every call under this label: the stage's
    // instructions, drawn collapsed at the top of the Fields view.
    instructions: msgs.filter((m) => m.shared === true),
    messages: msgs,
    messagesMissing: missing ? 'The recording is gone, and the messages with it.' : '',
    schema: schema(detail),
    schemaNone: missing ? 'The recording is gone, and the answer schema with it.' : 'This call was constrained to no answer schema: it is an embedding.',
    answer: answer(detail),
    usedBy: usedBy(detail),
  };
}
