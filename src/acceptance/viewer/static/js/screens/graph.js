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

import { getJSON } from '../api.js';
import { clear, h } from '../dom.js';
import { tabBar } from '../tabs.js';
import { screen as formatRun } from './run-format.js';
import { head } from './run.js';
import { detail, graphPath, screen as format, SIZE } from './graph-format.js';

const LEGEND = [
  ['plain', 'supported'],
  ['weak', 'weak evidence'],
  ['missing', 'not addressed'],
  ['undecided', 'needs a person or undecided'],
];

function legend(check) {
  return h('div', { class: 'graph-legend' },
    check
      ? LEGEND.map(([tone, label]) => h('span', { class: 'graph-legend-item' },
        h('span', { class: `graph-swatch tone-${tone}`, 'aria-hidden': 'true' }), label))
      : null,
    h('span', { class: 'muted' },
      'Hover or focus a node to read it below. Click it to pin it and trace its line through the run.'));
}

function heads(view) {
  return h('div', { class: 'graph-heads', style: { width: `${view.width}px` } },
    view.columns.map((c) => h('div', {
      class: c.applies ? 'graph-head' : 'graph-head is-na',
      'data-column': c.key,
      style: { left: `${c.x}px`, width: `${SIZE.width}px` },
    },
    h('div', { class: 'graph-head-title' }, c.title),
    h('div', { class: 'graph-head-sub', 'data-column-sub': c.key }, c.applies ? c.sub : c.note))));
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

  let pin = new URLSearchParams(location.search).get('pin');
  let hover = null;
  let view = format(graph, pin);
  pin = view.pin;

  const body = h('div', { class: 'graph-screen', 'data-graph': view.kind });
  screen.append(body);
  if (view.kind === 'empty') {
    body.append(h('div', { class: 'notice', 'data-empty': true }, view.empty));
    return;
  }
  body.append(legend(view.kind === 'check'));

  const holder = document.createElement('div');
  // Parsed from markup, so the SVG namespace comes from the HTML parser and no
  // URL appears in a shipped file (tests/test_viewer.py checks for any).
  holder.innerHTML = `<svg class="graph-lines" aria-hidden="true" width="${view.width}" height="${view.height}"></svg>`;
  const svg = holder.firstChild;
  const buttons = {};
  const canvas = h('div', { class: 'graph-canvas', style: { width: `${view.width}px`, height: `${view.height}px` } }, svg);
  const panel = h('aside', { class: 'graph-panel', 'aria-live': 'polite', 'aria-label': 'The node in view', 'data-panel': true });

  const showPanel = () => {
    clear(panel);
    const d = pin ? view.detail : hover ? detail(graph, hover) : null;
    panel.append(panelBody(d));
    if (pin) panel.append(h('div', { class: 'graph-panel-state muted' }, 'Pinned. Click it again, or press Escape, to let go.'));
  };

  const redraw = () => {
    view = format(graph, pin);
    svg.innerHTML = paths(view.edges);
    for (const n of view.nodes) {
      const b = buttons[n.id];
      b.classList.toggle('is-dim', n.dim);
      b.classList.toggle('is-pinned', n.pinned);
      b.setAttribute('aria-pressed', n.pinned ? 'true' : 'false');
    }
    showPanel();
  };

  const setPin = (next) => {
    pin = next;
    history.replaceState(null, '', graphPath(graph.run_id, pin));
    redraw();
  };

  for (const n of view.nodes) {
    const b = h('button', {
      type: 'button',
      class: `graph-node tone-${n.tone} kind-${n.kind}`,
      'data-node': n.id,
      'data-tone': n.tone,
      'aria-label': n.aria,
      'aria-pressed': 'false',
      style: { left: `${n.x}px`, top: `${n.y}px`, width: `${SIZE.width}px`, height: `${SIZE.height}px` },
      onclick: () => setPin(pin === n.id ? null : n.id),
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

  const box = h('div', {
    class: 'graph-box',
    'data-graph-box': true,
    onkeydown: (event) => { if (event.key === 'Escape' && pin) setPin(null); },
  }, heads(view), canvas);
  body.append(box, panel);
  redraw();
}
