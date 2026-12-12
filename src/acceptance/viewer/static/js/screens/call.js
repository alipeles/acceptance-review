// Screen 4: one model call. The question it answered, what was sent to the
// model (as the run's saved records, as the exact messages, and as the answer
// schema), what came back, and what later used the answer.
//
// Reads `/api/runs/<id>/calls/<key or number>`, which is
// `acceptance.runs.Runs.call` dumped as is (`acceptance run <id> --call <key
// or number> --json`). What each part says comes from call-format.js; this
// module only lays it out. A long text is drawn only when opened.

import { getJSON } from '../api.js';
import { h } from '../dom.js';
import { kind } from '../kinds.js';
import { screen as format } from './call-format.js';
import { rawToggle, rich, treeNode } from './stage.js';
import { marked } from '../terms.js';

const link = (href, text, attrs = {}) => h('a', { href, 'data-link': true, ...attrs }, text);

// Stored text, whole or folded. A folded text shows its first characters and
// is laid out in full only when opened, so a very long request stays cheap.
// `prose`: a stored sentence (a claim), with its `backticked` spans set in the
// code face as the Stage screen sets them; otherwise the text is drawn as is.
function storedText(t, { code = false, prose = false } = {}) {
  const cls = `stored-text${code ? ' is-code' : ''}`;
  if (prose && !t.long) return h('div', { class: cls }, rich(t.text));
  if (!t.long) return h('pre', { class: cls }, t.text);
  const pre = h('pre', { class: `${cls} is-preview` }, t.preview);
  const button = h('button', { type: 'button', class: 'more-button', 'aria-expanded': 'false' },
    `Show all ${t.characters.toLocaleString('en-US')} characters`);
  button.addEventListener('click', () => {
    const opened = button.getAttribute('aria-expanded') === 'true';
    pre.textContent = opened ? t.preview : t.text;
    pre.classList.toggle('is-preview', opened);
    button.setAttribute('aria-expanded', opened ? 'false' : 'true');
    button.textContent = opened ? `Show all ${t.characters.toLocaleString('en-US')} characters` : 'Show less';
  });
  return h('div', { class: 'stored-wrap' }, pre, button);
}

function head(header) {
  const nav = [link(header.stageHref, '← Step', { class: 'stage-nav-link' })];
  if (header.previous) nav.push(link(header.previous.href, header.previous.text, { class: 'stage-nav-link', rel: 'prev' }));
  if (header.next) nav.push(link(header.next.href, header.next.text, { class: 'stage-nav-link', rel: 'next' }));
  return h(
    'section',
    { class: 'run-head stage-head call-head' },
    h('div', { class: 'run-head-top' },
      h('div', { class: 'run-head-title' },
        h('div', { class: 'run-crumb' },
          link('/runs', 'Runs'), ' / ', link(header.crumb.runHref, header.crumb.run), ' / ',
          link(header.crumb.stepHref, header.crumb.step), ` / ${header.crumb.call}`,
          h('span', { class: 'muted' }, ` · ${header.number}${header.label ? ` · ${header.label}` : ''}`)),
        h('h1', { class: 'call-question' }, rich(header.question))),
      h('div', { class: 'stage-nav' }, nav)),
    h('div', { class: 'mono stage-figures call-figures' },
      h('span', { class: 'answered', 'data-figure': 'answered' },
        h('span', { class: `kind-swatch kind-${header.live ? 'live' : 'replayed'}`, role: 'img', 'aria-label': kind(header.live ? 'live' : 'replayed').label }),
        marked(header.answered)),
      header.figures.map((f) => h('span', { 'data-figure': f.key, title: f.full || undefined },
        h('span', { class: 'stage-figure-label' }, marked(f.label), ' '), f.value))),
  );
}

// --- sent to the model -------------------------------------------------------

function fieldBlock(f) {
  const headRight = f.from ? link(f.from.href, f.from.text, { 'data-from': f.from.text }) : null;
  const parts = [h('div', { class: 'field-head' },
    h('span', { class: 'field-label' }, f.title, f.sub ? h('span', { class: 'field-sub' }, ` · ${f.sub}`) : null),
    headRight)];
  if (f.citedBy) parts.push(h('span', { class: 'muted field-cited' }, f.citedBy));
  if (f.missing) {
    parts.push(h('p', { class: 'notice field-missing', 'data-missing': f.id }, f.missing, ' ',
      h('button', { type: 'button', class: 'link-button', 'data-to-messages': true }, 'Open Messages')));
    return h('div', { class: 'panel-block', 'data-field': `${f.kind}:${f.id}` }, parts);
  }
  if (f.rows.length) {
    parts.push(h('dl', { class: 'fields' }, f.rows.map(([k, v, mono]) => [
      h('dt', {}, k), h('dd', { class: mono ? 'mono' : undefined }, mono ? v : rich(v))])));
  }
  for (const b of f.blocks) {
    if (b.label) parts.push(h('span', { class: 'mono block-label' }, b.label));
    parts.push(storedText(b, { code: b.code, prose: b.prose }));
  }
  if (f.tree) parts.push(h('div', { class: 'generic' }, treeNode(f.tree, { prose: true })));
  if (f.record !== null && f.record !== undefined && !f.tree) {
    parts.push(rawToggle(f.record, 'All saved fields, as JSON'));
  }
  return h('div', { class: 'panel-block', 'data-field': `${f.kind}:${f.id}` }, parts);
}

function instructionBlock(m) {
  return h('div', { class: 'panel-block', 'data-instructions': m.index },
    h('div', { class: 'field-head' }, h('span', { class: 'field-label' }, 'Instructions'),
      h('span', { class: 'muted' }, `${m.size} · ${m.sharing}`)),
    folded(m, 'Show all instructions'));
}

// A message folded behind a summary line; its text is laid out on first open.
function folded(m, summary) {
  const body = h('div', {});
  const details = h('details', { class: 'message-fold' },
    h('summary', {}, summary || `${m.preview.slice(0, 160).split('\n')[0]}…`), body);
  details.addEventListener('toggle', () => {
    if (details.open && !body.firstChild) body.append(storedText({ ...m, long: false }, { code: true }));
  });
  return details;
}

function messageBlock(m) {
  const tags = [m.size, m.sharing].filter(Boolean).join(' · ');
  const top = h('div', { class: 'field-head' },
    h('span', { class: 'field-label' }, m.heading),
    h('span', { class: `muted${m.shared === true ? ' is-shared' : ''}` }, tags));
  // The stage's instructions start folded; any other long message shows its
  // first characters until opened.
  const body = m.shared === true
    ? folded(m, `Instructions: ${m.preview.slice(0, 120).split('\n')[0]}…`)
    : storedText(m, { code: true });
  return h('div', { class: 'panel-block message', 'data-message': m.index, 'data-role': m.role }, top, body);
}

function schemaRows(rows) {
  return h('ul', { class: 'plain-list schema-list' }, rows.map((r) => h('li', {},
    h('span', { class: 'mono cell-title' }, r.name), ' ',
    h('span', { class: 'muted' }, `${r.type}${r.required ? ', required' : ''}`),
    r.description ? h('span', { class: 'block muted' }, r.description) : null,
    r.children.length ? schemaRows(r.children) : null)));
}

function sentPanel(view) {
  const tabs = ['Fields', 'Messages', 'Answer schema'];
  const bodies = {};
  const fieldsBody = [];
  for (const m of view.instructions) fieldsBody.push(instructionBlock(m));
  if (view.noSubjects) fieldsBody.push(h('div', { class: 'panel-block muted' }, view.noSubjects));
  for (const f of view.fields) fieldsBody.push(fieldBlock(f));
  bodies.Fields = h('div', { 'data-tab-body': 'Fields' }, fieldsBody);
  bodies.Messages = h('div', { 'data-tab-body': 'Messages' },
    view.messagesMissing ? h('div', { class: 'panel-block muted' }, view.messagesMissing) : view.messages.map(messageBlock));
  bodies['Answer schema'] = h('div', { 'data-tab-body': 'Answer schema' },
    view.schema
      ? h('div', { class: 'panel-block' },
        h('div', { class: 'field-head' }, h('span', { class: 'field-label' }, view.schema.name || 'schema')),
        schemaRows(view.schema.rows), rawToggle(view.schema.raw, 'The schema as recorded, as JSON'))
      : h('div', { class: 'panel-block muted' }, view.schemaNone));
  const buttons = {};
  // The view chosen is kept in the address (#fields, #messages, #schema), so
  // a view can be linked to and survives a reload.
  const anchors = { Fields: '#fields', Messages: '#messages', 'Answer schema': '#schema' };
  const select = (name, remember = true) => {
    for (const t of tabs) {
      bodies[t].hidden = t !== name;
      buttons[t].setAttribute('aria-selected', t === name ? 'true' : 'false');
    }
    if (remember) history.replaceState(null, '', `${location.pathname}${location.search}${anchors[name]}`);
  };
  const bar = h('div', { class: 'segmented', role: 'tablist' }, tabs.map((t) => {
    buttons[t] = h('button', { type: 'button', role: 'tab', 'data-tab': t }, t);
    buttons[t].addEventListener('click', () => select(t));
    return buttons[t];
  }));
  const panel = h('section', { class: 'panel call-sent', 'data-sent': true },
    h('div', { class: 'panel-head panel-head-split' }, h('span', {}, 'Sent to the model'), bar),
    bodies.Fields, bodies.Messages, bodies['Answer schema']);
  panel.addEventListener('click', (event) => {
    if (event.target.closest('[data-to-messages]')) select('Messages');
  });
  select(tabs.find((t) => anchors[t] === location.hash) || 'Fields', false);
  return panel;
}

// --- the answer and what used it -----------------------------------------------

function answerPanel(a) {
  if (a.missing) {
    return h('section', { class: 'panel', 'data-answer': true },
      h('div', { class: 'panel-head' }, 'Answer'), h('div', { class: 'panel-block muted' }, a.missing));
  }
  const body = [];
  if (a.cutOff) body.push(h('p', { class: 'notice', role: 'alert' }, a.cutOff));
  if (a.summary) body.push(h('p', { class: 'view-summary' }, a.summary));
  if (a.error) body.push(h('p', { class: 'notice' }, a.error));
  if (a.tree) body.push(h('div', { class: 'generic', 'data-generic': true }, treeNode(a.tree, { prose: true })));
  body.push(rawToggle(a.raw, 'Raw JSON, as stored'));
  return h('section', { class: 'panel', 'data-answer': true },
    h('div', { class: 'panel-head panel-head-split' }, h('span', {}, a.title),
      a.stop ? h('span', { class: 'muted panel-sub' }, a.stop) : null),
    h('div', { class: 'panel-body' }, body));
}

function usedPanel(u) {
  const rows = u.rows.map((r) => h('div', { class: 'panel-block used-row', 'data-used-by': r.stage },
    h('div', { class: 'field-head' }, link(r.href, r.title, { class: 'cell-title' }),
      r.calls.length ? h('span', { class: 'muted' }, r.total) : null),
    h('span', {}, r.text),
    r.calls.length
      ? h('div', { class: 'call-links' }, r.calls.map((c) => link(c.href, c.text, { 'data-call': c.key })),
        r.more ? h('span', { class: 'muted' }, r.more) : null)
      : null));
  if (u.none) rows.push(h('div', { class: 'panel-block muted' }, u.none));
  if (u.obligations.length) {
    rows.push(h('div', { class: 'panel-block used-row' },
      h('span', { class: 'cell-strong' }, 'Follow an obligation this call bears on'),
      h('ul', { class: 'plain-list mono' }, u.obligations.map((o) => h('li', {},
        link(o.href, o.id, { 'data-obligation': o.id }))))));
  }
  return h('section', { class: 'panel', 'data-used': true },
    h('div', { class: 'panel-head' }, 'What used this answer'), rows);
}

export async function renderCall(screen, params) {
  const detail = await getJSON(
    `/api/runs/${encodeURIComponent(params.id)}/calls/${encodeURIComponent(params.ref)}`,
  );
  const view = format(detail);
  document.title = `call ${detail.call.index + 1} · run ${detail.run_id.slice(0, 8)} · acceptance`;
  screen.append(head(view.header));
  if (view.header.missing) {
    screen.append(h('div', { class: 'notice', role: 'status', 'data-recording-missing': true },
      h('strong', {}, 'No recording. '), view.header.missing));
  }
  if (view.header.controls.note) {
    screen.append(h('div', { class: `notice${view.header.controls.differ ? ' controls-differ' : ''}`, 'data-controls': true },
      view.header.controls.note));
  }
  if (view.header.repeated) screen.append(h('div', { class: 'notice' }, view.header.repeated));
  screen.append(h('div', { class: 'stage-columns call-columns' },
    sentPanel(view),
    h('div', { class: 'call-right' }, answerPanel(view.answer), usedPanel(view.usedBy))));
}
