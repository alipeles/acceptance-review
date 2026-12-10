// Routing with a real URL per screen, so a view can be linked and reloaded.
// The server answers every path outside /api/ and /static/ with index.html;
// this module decides what to draw for it.

const routes = [];

// pattern: a path such as '/runs' or '/runs/:id'. render(params) draws the screen.
export function route(pattern, render, { nav } = {}) {
  const names = [];
  const source = pattern
    .split('/')
    .map((part) => {
      if (part.startsWith(':')) {
        names.push(part.slice(1));
        return '([^/]+)';
      }
      return part.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    })
    .join('/');
  routes.push({ regex: new RegExp(`^${source}/?$`), names, render, nav });
}

export function resolve(path) {
  for (const r of routes) {
    const match = r.regex.exec(path);
    if (match) {
      const params = {};
      r.names.forEach((name, i) => { params[name] = decodeURIComponent(match[i + 1]); });
      return { render: r.render, params, nav: r.nav };
    }
  }
  return null;
}

export function navigate(path, { replace = false } = {}) {
  if (replace) history.replaceState(null, '', path);
  else history.pushState(null, '', path);
  window.dispatchEvent(new Event('viewer:navigate'));
}

// Same-origin links marked data-link change screen without a page load.
export function interceptLinks(root = document) {
  root.addEventListener('click', (event) => {
    if (event.defaultPrevented || event.button !== 0) return;
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const link = event.target.closest('a[data-link]');
    if (!link || link.origin !== location.origin) return;
    event.preventDefault();
    if (link.pathname + link.search !== location.pathname + location.search) {
      navigate(link.pathname + link.search);
    }
  });
}
