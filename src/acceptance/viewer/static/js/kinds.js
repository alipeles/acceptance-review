// The four kinds of work, coded the same way on every screen.
//
// Each kind has a colour, a pattern and a label, so no screen depends on
// colour alone: live is solid blue, replayed is diagonal hatching, sandboxed
// test runs are dots, local work is fine vertical ruling.

import { h } from './dom.js';

export const KINDS = Object.freeze({
  live: {
    id: 'live',
    label: 'live model call',
    explain: 'answered by the provider in this run, and billed.',
  },
  replayed: {
    id: 'replayed',
    label: 'replayed from a recording',
    explain: 'answered from a recording, at no cost to this run.',
  },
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

// A legend naming each kind. `ids` picks which kinds and in what order;
// `explain` adds the one-line explanation after the label.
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
        explain ? `${k.label[0].toUpperCase()}${k.label.slice(1)}: ${k.explain}` : k.label,
      );
    }),
  );
}
