// The Terms screen (#465): every word the viewer explains, from the one table
// in ../terms.js, grouped as a newcomer meets them.

import { h } from '../dom.js';
import { groups, TERMS, termId } from '../terms.js';

export function renderTerms(screen) {
  document.title = 'Terms · acceptance';
  screen.append(
    h('div', { class: 'screen-head' },
      h('div', { class: 'screen-title' },
        h('h1', {}, 'Terms'),
        h('p', {}, 'What the words on the viewer’s screens mean. Each is also explained '
          + 'where it appears: hover over it or move to it with the Tab key.'))),
  );
  for (const group of groups()) {
    screen.append(h('section', { class: 'panel terms-group' },
      h('h2', {}, group.title),
      h('dl', {}, group.keys.map((key) => h('div', { class: 'terms-entry', 'data-term-entry': key },
        h('dt', { class: 'mono', id: `${termId(key)}-entry` }, TERMS[key].label),
        h('dd', {}, TERMS[key].text))))));
  }
}
