// The Graph tab of one run (#487): the run drawn from task text to tests, in
// five columns, with shortfalls coloured against supported obligations.
//
// Reads `/api/runs/<id>` for the header (the same header the other tabs draw)
// and `/api/runs/<id>/graph` (`acceptance.runs.Runs.graph`). Where each node
// and line goes, its tone, and what the bottom panel says all come from
// graph-format.js; this module only puts them on the page. Plain SVG and DOM,
// no graph library, nothing fetched from another host (DR-457).
//
// Hovering or focusing a node shows it in the panel fixed to the bottom of the
// window. Clicking pins it: the panel keeps it, everything not upstream or
// downstream of it is dimmed, and the pin is kept in the URL (`?pin=<node>`)
// so the view can be linked and reloaded. Clicking it again lets go.
//
// A button in each gap between two columns unhides the steps there (#488):
// pressing it inserts one column per step, and pressing it again removes them.
// The open gaps are kept in the URL too (`?open=<gap>,<gap>`).

import { getJSON } from '../api.js';
import { clear, h } from '../dom.js';
import { tabBar } from '../tabs.js';
import { screen as formatRun } from './run-format.js';
import { head } from './run.js';
import { backgroundHidden, detail, graphPath, openGaps, screen as format, SIZE, unfoldKeys } from './graph-format.js';

const LEGEND = [
  ['plain', 'supported'],
  ['weak', 'weak evidence'],
  ['missing', 'not addressed'],
  ['undecided', 'needs a person or undecided'],
];

// `steps`: whether any gap is open, which adds the tint of a step's output.
// `context`: whether any node carries the Context mark (#511).
function legend(check, steps, context) {
  const items = [
    ...(check ? LEGEND : []),
    ...(steps ? [['step', 'a step’s own output'], ['merge', 'a merge']] : []),
  ];
  return h('div', { class: 'graph-legend', 'data-legend': true },
    items.map(([tone, label]) => h('span', { class: 'graph-legend-item' },
      h('span', { class: `graph-swatch tone-${tone}`, 'aria-hidden': 'true' }), label)),
    context
      ? h('span', { class: 'graph-legend-item', 'data-legend-context': true },
        h('span', { class: 'graph-swatch tone-plain is-context', 'aria-hidden': 'true' }), 'from the Context section')
      : null,
    h('span', { class: 'muted' },
      'Hover or focus a node to read it below. Click it to pin it and trace its line through the run.'));
}

// The column headings, and the button in each gap between two of the five
// columns (#488). `onGap(gap)` runs when a button is pressed; `onBackground()`
// when the Task text heading's button hides or shows the background (#511).
function heads(view, onGap, onBackground) {
  const columns = view.columns.map((c) => h('div', {
    class: ['graph-head', c.applies ? '' : 'is-na', c.step ? 'is-step' : ''].filter(Boolean).join(' '),
    'data-column': c.key,
    title: c.note || null,
    style: { left: `${c.x}px`, width: `${SIZE.width}px` },
  },
  h('div', { class: 'graph-head-title' }, c.title),
  h('div', { class: 'graph-head-sub', 'data-column-sub': c.key }, c.applies ? c.sub : c.note),
  c.step ? h('a', { href: c.link, 'data-link': true, class: 'graph-head-link', 'data-step-link': c.key }, 'Open the stage screen') : null,
  c.background
    ? h('button', {
      type: 'button',
      class: 'graph-head-toggle',
      'data-background': c.background.hidden ? 'hidden' : 'shown',
      'aria-pressed': String(c.background.hidden),
      'aria-label': c.background.aria,
      title: c.background.aria,
      onclick: onBackground,
    }, c.background.label)
    : null));
  const buttons = view.gaps.filter((g) => g.offer !== 'none').map((g) => h('button', {
    type: 'button',
    class: ['graph-gap', `is-${g.offer}`, g.open || view.pin === g.id ? 'is-on' : ''].filter(Boolean).join(' '),
    'data-gap': g.key,
    'data-offer': g.offer,
    'aria-label': g.aria,
    'aria-expanded': g.offer === 'toggle' ? String(g.open) : null,
    'aria-pressed': g.offer === 'about' ? String(view.pin === g.id) : null,
    title: g.aria,
    disabled: g.offer === 'missing' ? true : null,
    style: { left: `${g.x + Math.round((g.width - 68) / 2)}px` },
    onclick: () => onGap(g),
  }, g.label));
  return h('div', { class: 'graph-heads', style: { width: `${view.width}px` } }, columns, buttons);
}

// An id as an attribute value in SVG markup.
function attr(value) {
  return String(value).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;');
}

function paths(edges) {
  const tones = ['plain', 'undecided', 'weak', 'missing'];
  // Drawn plain first and red last, so a coloured line is never under a grey one.
  return tones.flatMap((tone) => edges.filter((e) => e.tone === tone).map((e) => {
    const cls = `graph-edge tone-${e.tone}${e.dim ? ' is-dim' : ''}`;
    return `<path class="${cls}" data-edge="${attr(e.id)}" d="${e.d}"/>`;
  })).join('');
}

function panelBody(d) {
  if (!d) {
    return h('div', { class: 'graph-panel-empty' },
      h('div', { class: 'graph-panel-title' }, 'Nothing selected'),
      h('div', { class: 'muted' }, 'Hover or focus a node to read it in full here. Click it to keep it here and to dim everything that is not on its line through the run.'));
  }
  return h('div', { class: 'graph-panel-grid' },
    h('div', { class: 'graph-panel-main' },
      h('div', { class: 'graph-panel-kind' }, d.kind),
      h('div', { class: d.mono ? 'graph-panel-title mono' : 'graph-panel-title' }, d.title),
      d.body ? h('div', { class: 'graph-panel-body' }, d.body) : null,
      d.tests.length
        ? h('ul', { class: 'plain-list graph-panel-tests', 'data-grouped-tests': true },
          d.tests.map((t) => h('li', { 'data-test': t.id },
            h('span', { class: 'mono' }, t.name), t.reason ? h('span', { class: 'muted' }, ` — ${t.reason}`) : null)))
        : null),
    h('div', { class: 'graph-panel-side' },
      h('dl', { class: 'graph-panel-meta' }, d.meta.map((m) => [h('dt', {}, m.k), h('dd', {}, m.v)])),
      d.link ? h('a', { href: d.link.href, 'data-link': true, class: 'graph-panel-link', 'data-detail-link': d.id }, d.link.text) : null));
}

export async function renderGraph(screen, params) {
  const id = encodeURIComponent(params.id);
  const [run, graph] = await Promise.all([getJSON(`/api/runs/${id}`), getJSON(`/api/runs/${id}/graph`)]);
  const { header } = formatRun(run);
  document.title = `graph · ${header.crumb} · acceptance`;
  const top = head(header);
  top.append(tabBar(run.summary.run, 'graph'));
  screen.append(top);

  const query = new URLSearchParams(location.search);
  let pin = query.get('pin');
  // The gaps whose steps are unhidden (#488), kept in the URL beside the pin.
  let open = openGaps(graph, query.get('open'));
  // The obligations whose defects are unfolded, kept in the URL too.
  let unfold = unfoldKeys(graph, query.get('unfold'));
  // Whether the background task text is hidden (#511), kept in the URL too.
  let hidden = backgroundHidden(query.get('background'));
  let hover = null;
  let view = format(graph, pin, open, unfold, hidden);
  pin = view.pin;
  unfold = view.unfold;
  hidden = view.hidden;

  const body = h('div', { class: 'graph-screen', 'data-graph': view.kind });
  screen.append(body);
  if (view.kind === 'empty') {
    body.append(h('div', { class: 'notice', 'data-empty': true }, view.empty));
    return;
  }
  let key = legend(view.kind === 'check', open.length > 0, view.context);
  body.append(key);

  const panel = h('aside', { class: 'graph-panel', 'aria-live': 'polite', 'aria-label': 'The node in view', 'data-panel': true });
  let svg = null;
  let buttons = {};

  const showPanel = () => {
    clear(panel);
    const d = pin ? view.detail : hover ? detail(graph, hover, open, unfold) : null;
    panel.append(panelBody(d));
    if (pin) panel.append(h('div', { class: 'graph-panel-state muted' }, 'Pinned. Click it again, or press Escape, to let go.'));
  };

  const redraw = () => {
    view = format(graph, pin, open, unfold, hidden);
    svg.innerHTML = paths(view.edges);
    for (const n of view.nodes) {
      const b = buttons[n.id];
      b.classList.toggle('is-dim', n.dim);
      b.classList.toggle('is-pinned', n.pinned);
      b.setAttribute('aria-pressed', n.pinned ? 'true' : 'false');
    }
    for (const g of view.gaps) {
      const b = box.querySelector(`[data-gap="${g.key}"]`);
      if (b && g.offer === 'about') {
        b.classList.toggle('is-on', view.pin === g.id);
        b.setAttribute('aria-pressed', String(view.pin === g.id));
      }
    }
    showPanel();
  };

  const remember = () => history.replaceState(null, '', graphPath(graph.run_id, pin, open, unfold, hidden));

  // Pinning a defect, or a test, whose defects are folded unfolds their
  // obligation, which moves nodes, so the graph is drawn afresh.
  const setPin = (next) => {
    pin = next;
    const wanted = format(graph, pin, open, unfold, hidden).unfold;
    if (wanted.join(',') !== unfold.join(',')) {
      unfold = wanted;
      build();
    } else {
      redraw();
    }
    remember();
  };

  // Clicking an obligation's box of defects unfolds them, or folds them again.
  const toggleFold = (n) => {
    unfold = n.open ? unfold.filter((k) => k !== n.fold) : unfoldKeys(graph, [...unfold, n.fold].join(','));
    // Folding hides a pinned defect, or a pinned test's defect, and the pin
    // would unfold it again, so folding lets go of that pin.
    if (n.open && pin && format(graph, pin, open, unfold, hidden).unfold.includes(n.fold)) pin = null;
    hover = null;
    build();
    remember();
    const again = box.querySelector(`[data-node="${CSS.escape(n.id)}"]`);
    if (again) again.focus();
  };

  const box = h('div', {
    class: 'graph-box',
    'data-graph-box': true,
    onkeydown: (event) => { if (event.key === 'Escape' && pin) setPin(null); },
  });

  // Draws the headings, the gap buttons and every node for the open gaps.
  // Positions change when a gap opens or a box unfolds, so the nodes are drawn afresh.
  const build = () => {
    view = format(graph, pin, open, unfold, hidden);
    pin = view.pin;
    const fresh = legend(view.kind === 'check', open.length > 0, view.context);
    key.replaceWith(fresh);
    key = fresh;
    clear(box);
    const holder = document.createElement('div');
    // Parsed from markup, so the SVG namespace comes from the HTML parser and no
    // URL appears in a shipped file (tests/test_viewer.py checks for any).
    holder.innerHTML = `<svg class="graph-lines" aria-hidden="true" width="${view.width}" height="${view.height}"></svg>`;
    svg = holder.firstChild;
    buttons = {};
    const canvas = h('div', { class: 'graph-canvas', style: { width: `${view.width}px`, height: `${view.height}px` } }, svg);
    for (const n of view.nodes) {
      const b = h('button', {
        type: 'button',
        class: `graph-node tone-${n.tone} kind-${n.kind}${n.added ? ' is-added' : ''}${n.open ? ' is-open' : ''}${n.context ? ' is-context' : ''}`,
        'data-node': n.id,
        'data-tone': n.tone,
        'aria-label': n.aria,
        'aria-pressed': 'false',
        ...(n.kind === 'fold' ? { 'aria-expanded': String(n.open), 'data-fold': n.fold } : {}),
        style: { left: `${n.x}px`, top: `${n.y}px`, width: `${SIZE.width}px`, height: `${SIZE.height}px` },
        onclick: () => (n.kind === 'fold' ? toggleFold(n) : setPin(pin === n.id ? null : n.id)),
        onmouseenter: () => { hover = n.id; showPanel(); },
        onmouseleave: () => { hover = null; showPanel(); },
        onfocus: () => { hover = n.id; showPanel(); },
        onblur: () => { hover = null; showPanel(); },
      },
      h('span', { class: n.mono ? 'graph-node-label mono' : 'graph-node-label' }, n.label),
      h('span', { class: 'graph-node-sub' }, n.sub));
      buttons[n.id] = b;
      canvas.append(b);
    }
    box.append(heads(view, onGap, onBackground), canvas);
    redraw();
  };

  // A gap with steps opens or closes them; the one with nothing to unhide
  // pins its note in the panel instead.
  function onGap(g) {
    if (g.offer === 'about') {
      setPin(pin === g.id ? null : g.id);
      return;
    }
    if (g.offer !== 'toggle') return;
    open = g.open ? open.filter((k) => k !== g.key) : openGaps(graph, [...open, g.key].join(','));
    hover = null;
    build();
    remember();
    const again = box.querySelector(`[data-gap="${g.key}"]`);
    if (again) again.focus();
  }

  // Hides the task text unit classification read as background, or shows it
  // again (#511). A pin on a piece that is hidden lets go.
  function onBackground() {
    hidden = !hidden;
    hover = null;
    build();
    remember();
    const again = box.querySelector('[data-background]');
    if (again) again.focus();
  }

  body.append(box, panel);
  build();
}
