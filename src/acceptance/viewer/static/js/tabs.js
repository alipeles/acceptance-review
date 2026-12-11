// The tabs under a run's header, Pipeline, Graph (#487) and Report, and the
// tab a run opens on (#462).
//
// The tab a person last chose is kept in this browser only, once for `check`
// runs and once for `decompose` runs. Which tab a run opens on is decided by
// `openingTab` in report-format.js; a run that did not complete always opens
// on Pipeline.

import { h } from './dom.js';
import { openingTab } from './screens/report-format.js';

const KEY = 'acceptance.viewer.tab.';

export function rememberedTab(command) {
  try {
    return window.localStorage.getItem(KEY + command);
  } catch {
    return null; // storage refused: every run opens on its default tab
  }
}

export function rememberTab(command, tab) {
  try {
    window.localStorage.setItem(KEY + command, tab);
  } catch {
    // Nothing to do: the choice is simply not remembered.
  }
}

export function tabFor(run) {
  return openingTab({ run, stored: rememberedTab(run.command) });
}

export function tabPath(runId, tab) {
  return `/runs/${encodeURIComponent(runId)}/${tab}`;
}

// `run` is the run's record (`RunSummary.run`); `active` the tab drawn below.
export function tabBar(run, active) {
  const tab = (name, label) => h(
    'a',
    {
      href: tabPath(run.run_id, name),
      'data-link': true,
      'data-tab': name,
      class: name === active ? 'run-tab is-on' : 'run-tab',
      'aria-current': name === active ? 'page' : null,
      onclick: () => rememberTab(run.command, name),
    },
    label,
  );
  return h('nav', { class: 'run-tabs', 'aria-label': 'Run views' },
    tab('pipeline', 'Pipeline'), tab('graph', 'Graph'), tab('report', 'Report'));
}
