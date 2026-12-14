// What the viewer's words mean, written once (#465).
//
// Every screen that shows one of these terms marks it with `term()`, and the
// shell adds, under every screen, a panel explaining each term the screen
// marked (`explainTerms`). The Terms screen lists them all. No explanation is
// written anywhere else: a screen that wants to say what a tier or a verdict
// means draws on this table.
//
// Keys for stored values are the values exactly as stored: a verdict as
// `CompletionVerdict` stores it, a rating as `EvidenceClassification` does,
// a tier by the name `runs.tier_name` gives it. tests/test_viewer_terms.py
// checks each list against the Python that defines it.

import { h } from './dom.js';

const GROUPS = Object.freeze([
  { id: 'calls', title: 'Model calls, time and money' },
  { id: 'verdict', title: 'Verdicts: the review’s overall result' },
  { id: 'rating', title: 'Ratings: how well the tests support one obligation' },
  { id: 'tier', title: 'Evidence tiers: how the evidence was produced, weakest first' },
  { id: 'defect', title: 'Defects: what became of one way the change could go wrong' },
]);

export const TERMS = Object.freeze({
  live: {
    group: 'calls',
    label: 'live',
    text: 'A live call was sent to the model provider during this run, and the run paid for it.',
  },
  replayed: {
    group: 'calls',
    label: 'replayed',
    text: 'A replayed call was answered from a saved recording of the same request made '
      + 'earlier, so this run paid nothing for it.',
  },
  spent: {
    group: 'calls',
    label: 'spent',
    text: 'Spent is what this run paid model providers for its live calls; replayed calls '
      + 'add nothing to it.',
  },
  evidence_cost: {
    group: 'calls',
    label: 'evidence cost',
    text: 'Evidence cost is what every answer the run used cost when it was first recorded, '
      + 'replayed ones included, so it stays the same however often the run is repeated.',
  },
  wall_time: {
    group: 'calls',
    label: 'wall time',
    text: 'Wall time is how long something took by the clock, from its start to its end.',
  },

  no_material_gaps: {
    group: 'verdict',
    label: 'no_material_gaps',
    text: 'The review found no material gaps at the strongest evidence tier it could reach, '
      + 'which is not proof that the change is correct.',
  },
  incomplete: {
    group: 'verdict',
    label: 'incomplete',
    text: 'At least one obligation is not addressed by the change, or its tests do not '
      + 'support it well enough.',
  },
  needs_clarification: {
    group: 'verdict',
    label: 'needs_clarification',
    text: 'The task left a question open that has to be answered before the change can be judged.',
  },
  needs_non_code_review: {
    group: 'verdict',
    label: 'needs_non_code_review',
    text: 'Part of the task can only be checked by a person or by evidence outside the code, '
      + 'such as documentation or a deployment.',
  },
  unable_to_determine: {
    group: 'verdict',
    label: 'unable_to_determine',
    text: 'The review could not reach a verdict from the evidence it had.',
  },

  strongly_supported: {
    group: 'rating',
    label: 'strongly_supported',
    text: 'The tests catch every plausible way the review found for the change to get this '
      + 'obligation wrong.',
  },
  partially_supported: {
    group: 'rating',
    label: 'partially_supported',
    text: 'The tests catch some, but not all, of the plausible ways the change could get '
      + 'this obligation wrong.',
  },
  nominally_supported: {
    group: 'rating',
    label: 'nominally_supported',
    text: 'A relevant-looking test exists, but it catches none of the plausible ways the '
      + 'change could get this obligation wrong.',
  },
  unsupported: {
    group: 'rating',
    label: 'unsupported',
    text: 'No test that bears on this obligation was found.',
  },
  requires_other_evidence: {
    group: 'rating',
    label: 'requires_other_evidence',
    text: 'Tests cannot show this obligation is met; it needs other evidence, such as '
      + 'documentation or a person looking at the result.',
  },
  indeterminate: {
    group: 'rating',
    label: 'indeterminate',
    text: 'The review could not decide how well the tests support this obligation.',
  },
  no_plausible_defect: {
    group: 'rating',
    label: 'no_plausible_defect',
    text: 'The review looked for ways the change could get this obligation wrong and found '
      + 'none plausible, so there is nothing for a test to catch.',
  },

  'builder-claim': {
    group: 'tier',
    label: 'builder-claim',
    text: 'The weakest tier: the only evidence is the coding agent’s own statement that the '
      + 'work is done.',
  },
  static: {
    group: 'tier',
    label: 'static',
    text: 'The tests were read and judged without being run, so what they would catch is a '
      + 'prediction.',
  },
  'coverage-confirmed': {
    group: 'tier',
    label: 'coverage-confirmed',
    text: 'Running the tests showed that they execute the changed code, but not that they '
      + 'would notice it being wrong.',
  },
  'defect-killed': {
    group: 'tier',
    label: 'defect-killed',
    text: 'A deliberately broken copy of the change was made and the tests were run and '
      + 'failed on it, so they are shown to catch that defect.',
  },
  'ci-confirmed': {
    group: 'tier',
    label: 'ci-confirmed',
    text: 'The strongest tier: the result was confirmed by the project’s own continuous '
      + 'integration run.',
  },

  in_code: {
    group: 'defect',
    label: 'already in the code',
    text: 'A model reading the delivered code found that it already has this defect, so it is '
      + 'a fault in the code itself rather than only a missing test, and no test could be shown '
      + 'to catch it being added.',
  },
});

export function groups() {
  return GROUPS.map((g) => ({
    ...g,
    keys: Object.keys(TERMS).filter((key) => TERMS[key].group === g.id),
  }));
}

export function explanation(key) {
  return TERMS[key] ? TERMS[key].text : null;
}

export function isTerm(key) {
  return Object.prototype.hasOwnProperty.call(TERMS, key);
}

export function termId(key) {
  return `term-${key.replace(/[^a-z0-9]+/gi, '-')}`;
}

// `content` as shown, marked as the term `key`: a dotted underline, and the
// explanation on hover or keyboard focus. A key the table does not hold (a
// value a newer writer stored) is returned unmarked rather than failing.
export function term(key, content = null) {
  const shown = content === null ? (TERMS[key] ? TERMS[key].label : key) : content;
  if (!isTerm(key)) return typeof shown === 'string' ? document.createTextNode(shown) : shown;
  return h('span', { class: 'term', 'data-term': key, 'aria-describedby': termId(key) },
    shown,
    h('span', { class: 'term-tip', 'aria-hidden': 'true' }, TERMS[key].text));
}

// The term a label or a stored value names: the one whose label it is, any
// case, or whose label it starts with as a whole word ("Evidence cost so
// far"). Null for anything else.
export function termKey(text) {
  if (typeof text !== 'string') return null;
  const said = text.trim().toLowerCase();
  for (const [key, entry] of Object.entries(TERMS)) {
    const label = entry.label.toLowerCase();
    if (said.startsWith(label) && !/^[\w-]/.test(said.slice(label.length))) return key;
  }
  return null;
}

// `text` marked as the term it names, or left as it is. For labels and
// stored values whose wording the screen does not choose: a column heading,
// a verdict, a rating, a tier.
export function marked(text) {
  const key = termKey(text);
  return key ? term(key, text) : text;
}

// Under a screen: what each term it marked means, in the order they first
// appear. A term outside a link or button is also made focusable, so its
// explanation shows on keyboard focus. Drawn again if the screen redraws.
export function explainTerms(screen) {
  for (const old of screen.querySelectorAll('[data-terms-here]')) old.remove();
  const keys = [];
  for (const node of screen.querySelectorAll('[data-term]')) {
    const key = node.getAttribute('data-term');
    if (!keys.includes(key)) keys.push(key);
    if (!node.closest('a, button, summary') && !node.hasAttribute('tabindex')) {
      node.setAttribute('tabindex', '0');
    }
  }
  if (!keys.length) return null;
  const panel = h('details', { class: 'terms-here', 'data-terms-here': true },
    h('summary', {}, 'What the terms on this screen mean'),
    h('dl', {}, keys.map((key) => [
      h('dt', { id: termId(key), class: 'mono' }, TERMS[key].label),
      h('dd', {}, TERMS[key].text),
    ])),
    h('p', {}, h('a', { href: '/terms', 'data-link': true }, 'Every term the viewer uses')));
  screen.append(panel);
  return panel;
}
