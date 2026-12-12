// The app shell: top bar, routing, and drawing the current screen.

import { getJSON } from './api.js';
import { clear, h } from './dom.js';
import { interceptLinks, navigate, resolve, route } from './router.js';
import { renderCall } from './screens/call.js';
import { renderGraph } from './screens/graph.js';
import { renderCompare, renderCompareChoices } from './screens/compare.js';
import { renderObligation, renderObligations } from './screens/obligation.js';
import { renderReport, renderRunHome } from './screens/report.js';
import { renderRun } from './screens/run.js';
import { renderRuns } from './screens/runs.js';
import { renderStage } from './screens/stage.js';
import { renderTerms } from './screens/terms.js';
import { explainTerms } from './terms.js';

route('/runs', renderRuns, { nav: 'runs' });
route('/runs/:id', renderRunHome, { nav: 'runs' });
route('/runs/:id/pipeline', renderRun, { nav: 'runs' });
route('/runs/:id/report', renderReport, { nav: 'runs' });
route('/runs/:id/graph', renderGraph, { nav: 'runs' });
route('/runs/:id/stages/:name', renderStage, { nav: 'runs' });
route('/runs/:id/calls/:ref', renderCall, { nav: 'runs' });
route('/runs/:id/obligations', renderObligations, { nav: 'runs' });
route('/runs/:id/obligations/:oid', renderObligation, { nav: 'runs' });
route('/runs/:id/compare', renderCompareChoices, { nav: 'runs' });
route('/runs/:id/compare/:other', renderCompare, { nav: 'runs' });
route('/terms', renderTerms, { nav: 'terms' });
route('/', () => navigate('/runs', { replace: true }));

function notFound(screen) {
  screen.append(
    h('div', { class: 'empty' },
      h('h2', {}, 'No screen at this address'),
      h('p', {}, `Nothing is drawn for ${location.pathname} yet.`),
      h('p', {}, h('a', { href: '/runs', 'data-link': true }, 'Go to Runs'))),
  );
}

function failed(screen, error) {
  screen.append(h('div', { class: 'notice', role: 'alert' },
    `This screen could not be drawn: ${error.message}`));
}

function markNav(nav) {
  for (const link of document.querySelectorAll('[data-nav]')) {
    if (link.dataset.nav === nav) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  }
}

let drawing = 0;

// Exported only so tests can draw a screen through the shell and await it.
export async function draw() {
  const ticket = ++drawing;
  const screen = document.getElementById('screen');
  const target = resolve(location.pathname);
  clear(screen);
  document.title = 'acceptance';
  markNav(target ? target.nav : null);
  try {
    if (target) await target.render(screen, target.params);
    else notFound(screen);
  } catch (error) {
    if (ticket === drawing) failed(screen, error);
  }
  if (ticket === drawing) explainTerms(screen);
}

// A screen that keeps a running run current draws itself again without the
// shell; the terms it marks are explained again under it each time.
function keepTermsExplained() {
  if (typeof MutationObserver === 'undefined') return;
  const screen = document.getElementById('screen');
  new MutationObserver(() => {
    if (screen.querySelector('[data-term]') && !screen.querySelector('[data-terms-here]')) {
      explainTerms(screen);
    }
  }).observe(screen, { childList: true });
}

async function fillTopBar() {
  document.getElementById('topbar-status').textContent = `local · read-only · ${location.host}`;
  try {
    const about = await getJSON('/api/about');
    document.getElementById('topbar-repo').textContent = about.repository;
  } catch {
    // The repository name is decoration; the screen still works without it.
  }
}

interceptLinks();
keepTermsExplained();
window.addEventListener('popstate', draw);
window.addEventListener('viewer:navigate', draw);
fillTopBar();
draw();
