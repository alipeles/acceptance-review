// The four kinds of work, coded the same way on every screen.
//
// Each kind has a colour, a pattern and a label, so no screen depends on
// colour alone: live is solid blue, replayed is diagonal hatching, sandboxed
// test runs are dots, local work is fine vertical ruling.

import { h } from './dom.js';
import { explanation, isTerm, term } from './terms.js';

export const KINDS = Object.freeze({
  // Live and replayed are explained in the shared table (terms.js).
  live: { id: 'live', label: 'live model call' },
  replayed: { id: 'replayed', label: 'replayed from a recording' },
  sandboxed: {
    id: 'sandboxed',
    label: 'tests run in the sandbox',
    explain: 'the project’s tests, run with no network and no secrets.',
  },
  local: {
    id: 'local',
    label: 'local work, no model',
    explain: 'computed on this machine without a model call.',
  },
});

export function kind(id) {
  const found = KINDS[id];
  if (!found) throw new Error(`unknown kind of work: ${id}`);
  return found;
}

// A swatch with its label available to assistive technology.
export function swatch(id) {
  const k = kind(id);
  return h('span', { class: `kind-swatch kind-${k.id}`, role: 'img', 'aria-label': k.label });
}

// What a kind is, in one sentence: from the shared table for live and
// replayed, from KINDS for the others.
export function kindExplanation(id) {
  const k = kind(id);
  return isTerm(id) ? explanation(id) : `${k.explain[0].toUpperCase()}${k.explain.slice(1)}`;
}

// A kind's label, marked as a term where the shared table explains it.
export function kindLabel(id, shown = kind(id).label) {
  return isTerm(id) ? term(id, shown) : shown;
}

// A legend naming each kind. `ids` picks which kinds and in what order;
// `explain` adds the one-sentence explanation after the label.
export function legend(ids = Object.keys(KINDS), { explain = false } = {}) {
  return h(
    'div',
    { class: 'legend' },
    ids.map((id) => {
      const k = kind(id);
      return h(
        'span',
        { class: 'legend-item' },
        h('span', { class: `kind-swatch kind-${k.id}`, 'aria-hidden': 'true' }),
        kindLabel(id),
        explain ? ` — ${kindExplanation(id)}` : null,
      );
    }),
  );
}
