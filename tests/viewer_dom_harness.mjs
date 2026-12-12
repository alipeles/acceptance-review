// Draws whole viewer screens under plain Node, for tests/test_viewer_newcomer.py
// (#465). No dependencies: a small stand-in for the browser's DOM, enough for
// the viewer's own modules, and the real `fetch` pointed at a running viewer.
//
// argv[2]: the viewer's static/js directory.
//
// It talks to the test over a line protocol. The first line on stdin is
// {"paths": ["/runs", "/runs/<id>/report", ...]}. Each read the screens make
// is written to stdout as `FETCH <path>`, and answered by one line on stdin,
// {"status": n, "body": ...}, which the test computes with the viewer's own
// API (`acceptance.viewer.api.dispatch`), so no socket is opened. The last
// line on stdout is `DONE {"<path>": <tree>, ...}`, where a tree is
//   {tag, attrs, listeners, children} for an element and {text} for text.
//
// The stand-in implements what the viewer calls and nothing more. Layout is
// not computed: sizes read as zero, so screens that measure (the graph's
// lines) draw their boxes and skip the lines.

import { pathToFileURL } from 'node:url';
import { createInterface } from 'node:readline';

const jsRoot = process.argv[2];
const base = 'http://viewer.test';
const lines = createInterface({ input: process.stdin })[Symbol.asyncIterator]();
const input = JSON.parse((await lines.next()).value);

async function ask(path) {
  process.stdout.write(`FETCH ${path}\n`);
  return JSON.parse((await lines.next()).value);
}

class Node {
  constructor() { this.parentNode = null; this.childNodes = []; }
  get firstChild() { return this.childNodes[0] || null; }
  get lastChild() { return this.childNodes[this.childNodes.length - 1] || null; }
  replaceWith(other) {
    const parent = this.parentNode;
    if (!parent) return;
    parent.insertBefore(other, this);
    parent.removeChild(this);
  }
  get parentElement() { return this.parentNode instanceof Element ? this.parentNode : null; }
  appendChild(child) {
    if (child instanceof DocumentFragment) {
      for (const c of [...child.childNodes]) this.appendChild(c);
      return child;
    }
    if (child.parentNode) child.parentNode.removeChild(child);
    child.parentNode = this;
    this.childNodes.push(child);
    return child;
  }
  insertBefore(child, ref) {
    if (!ref) return this.appendChild(child);
    if (child instanceof DocumentFragment) {
      for (const c of [...child.childNodes]) this.insertBefore(c, ref);
      return child;
    }
    if (child.parentNode) child.parentNode.removeChild(child);
    const at = this.childNodes.indexOf(ref);
    child.parentNode = this;
    this.childNodes.splice(at, 0, child);
    return child;
  }
  removeChild(child) {
    const at = this.childNodes.indexOf(child);
    if (at >= 0) this.childNodes.splice(at, 1);
    child.parentNode = null;
    return child;
  }
  append(...children) {
    for (const c of children) this.appendChild(typeof c === 'string' ? new Text(c) : c);
  }
  prepend(...children) {
    const first = this.firstChild;
    for (const c of children) this.insertBefore(typeof c === 'string' ? new Text(c) : c, first);
  }
  replaceChildren(...children) {
    for (const c of [...this.childNodes]) this.removeChild(c);
    this.append(...children);
  }
  remove() { if (this.parentNode) this.parentNode.removeChild(this); }
  get textContent() { return this.childNodes.map((c) => c.textContent).join(''); }
  set textContent(value) { this.replaceChildren(new Text(String(value))); }
  get children() { return this.childNodes.filter((c) => c instanceof Element); }
  querySelectorAll(selector) {
    const tests = selector.split(',').map((s) => compile(s.trim()));
    const out = [];
    const walk = (node) => {
      for (const c of node.childNodes) {
        if (c instanceof Element) {
          if (tests.some((t) => t(c))) out.push(c);
          walk(c);
        }
      }
    };
    walk(this);
    return out;
  }
  querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
  contains(node) {
    for (let n = node; n; n = n.parentNode) if (n === this) return true;
    return false;
  }
}

class Text extends Node {
  constructor(text) { super(); this.data = text; }
  get textContent() { return this.data; }
  set textContent(value) { this.data = String(value); }
}

class DocumentFragment extends Node {}

// Simple selectors only: tag, .class, #id, [attr], [attr="v"], compounded, and
// a descendant combinator (space) between them.
function compile(selector) {
  const parts = selector.split(/\s+/).map(compound);
  return (el) => {
    if (!parts[parts.length - 1](el)) return false;
    let node = el.parentElement;
    for (let i = parts.length - 2; i >= 0; i -= 1) {
      while (node && !parts[i](node)) node = node.parentElement;
      if (!node) return false;
      node = node.parentElement;
    }
    return true;
  };
}

function compound(text) {
  const checks = [];
  const re = /([a-zA-Z][\w-]*)|\.([\w-]+)|#([\w-]+)|\[([\w-]+)(?:="?([^"\]]*)"?)?\]|(\*)/g;
  let m;
  while ((m = re.exec(text))) {
    if (m[1]) { const tag = m[1].toUpperCase(); checks.push((el) => el.tagName === tag); }
    else if (m[2]) { const c = m[2]; checks.push((el) => el.classList.contains(c)); }
    else if (m[3]) { const id = m[3]; checks.push((el) => el.getAttribute('id') === id); }
    else if (m[4]) {
      const name = m[4];
      const value = m[5];
      checks.push((el) => el.hasAttribute(name) && (value === undefined || el.getAttribute(name) === value));
    }
  }
  return (el) => checks.every((c) => c(el));
}

class ClassList {
  constructor(el) { this.el = el; }
  get list() { return (this.el.getAttribute('class') || '').split(/\s+/).filter(Boolean); }
  contains(c) { return this.list.includes(c); }
  add(...cs) { this.el.setAttribute('class', [...new Set([...this.list, ...cs])].join(' ')); }
  remove(...cs) { this.el.setAttribute('class', this.list.filter((c) => !cs.includes(c)).join(' ')); }
  toggle(c, force) {
    const on = force === undefined ? !this.contains(c) : force;
    if (on) this.add(c); else this.remove(c);
    return on;
  }
}

class Element extends Node {
  constructor(tag) {
    super();
    this.tagName = tag.toUpperCase();
    this.attributes = new Map();
    this.listeners = [];
    this.style = {};
    this.classList = new ClassList(this);
    const el = this;
    this.dataset = new Proxy({}, {
      get(_t, key) {
        const name = `data-${String(key).replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`)}`;
        return el.hasAttribute(name) ? el.getAttribute(name) : undefined;
      },
      set(_t, key, value) {
        el.setAttribute(`data-${String(key).replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`)}`, value);
        return true;
      },
    });
  }
  setAttribute(name, value) { this.attributes.set(name, String(value)); }
  getAttribute(name) { return this.attributes.has(name) ? this.attributes.get(name) : null; }
  hasAttribute(name) { return this.attributes.has(name); }
  removeAttribute(name) { this.attributes.delete(name); }
  get className() { return this.getAttribute('class') || ''; }
  set className(value) { this.setAttribute('class', value); }
  get id() { return this.getAttribute('id') || ''; }
  set id(value) { this.setAttribute('id', value); }
  // Only the one shape the viewer writes: a single empty element with quoted
  // attributes (an <svg> the screen then draws into). Anything inside it is
  // kept as raw text, not parsed.
  set innerHTML(html) {
    this.replaceChildren();
    this.rawHTML = html;
    const m = /^\s*<([a-z]+)([^>]*)>([\s\S]*)<\/\1>\s*$/.exec(html);
    if (!m) return;
    const el = new Element(m[1]);
    for (const a of m[2].matchAll(/([\w-]+)="([^"]*)"/g)) el.setAttribute(a[1], a[2]);
    el.rawHTML = m[3];
    this.appendChild(el);
  }
  get innerHTML() { return this.rawHTML || ''; }
  addEventListener(type) { this.listeners.push(type); }
  removeEventListener() {}
  focus() { document.activeElement = this; }
  blur() {}
  scrollIntoView() {}
  getBoundingClientRect() { return { x: 0, y: 0, top: 0, left: 0, right: 0, bottom: 0, width: 0, height: 0 }; }
  closest(selector) {
    const test = compile(selector);
    for (let n = this; n instanceof Element; n = n.parentElement) if (test(n)) return n;
    return null;
  }
  matches(selector) { return compile(selector)(this); }
  get offsetWidth() { return 0; }
  get offsetHeight() { return 0; }
  get clientWidth() { return 0; }
  get scrollWidth() { return 0; }
  get open() { return this.hasAttribute('open'); }
  set open(v) { if (v) this.setAttribute('open', ''); else this.removeAttribute('open'); }
}

const body = new Element('body');
const screenEl = new Element('main');
screenEl.setAttribute('id', 'screen');
body.appendChild(screenEl);
for (const id of ['topbar-repo', 'topbar-status']) {
  const span = new Element('span');
  span.setAttribute('id', id);
  body.appendChild(span);
}

const document = {
  body,
  title: '',
  activeElement: null,
  createElement: (tag) => new Element(tag),
  createElementNS: (_ns, tag) => new Element(tag),
  createTextNode: (text) => new Text(text),
  createDocumentFragment: () => new DocumentFragment(),
  getElementById: (id) => body.querySelector(`#${id}`),
  querySelector: (s) => body.querySelector(s),
  querySelectorAll: (s) => body.querySelectorAll(s),
  addEventListener() {},
};

const location = { pathname: '/', search: '', hash: '', host: 'test', origin: base };
const store = new Map();
globalThis.Node = Node;
globalThis.Element = Element;
globalThis.HTMLElement = Element;
globalThis.document = document;
globalThis.location = location;
globalThis.history = { pushState() {}, replaceState() {} };
globalThis.window = {
  localStorage: {
    getItem: (k) => (store.has(k) ? store.get(k) : null),
    setItem: (k, v) => store.set(k, String(v)),
  },
  addEventListener() {},
  removeEventListener() {},
  dispatchEvent() {},
  matchMedia: () => ({ matches: false }),
};
globalThis.ResizeObserver = class { observe() {} disconnect() {} unobserve() {} };
globalThis.requestAnimationFrame = (fn) => setTimeout(fn, 0);
globalThis.getComputedStyle = () => ({ getPropertyValue: () => '' });
// One read at a time, in the order asked, so each answer meets its question.
let queue = Promise.resolve();
globalThis.fetch = (path) => {
  const answer = queue.then(() => ask(path));
  queue = answer.catch(() => {});
  return answer.then(({ status, body }) => ({
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
    text: async () => JSON.stringify(body),
  }));
};
// Screens that keep a running run current schedule further reads; none is
// wanted here, so timers never fire.
globalThis.setTimeout = () => 0;
globalThis.setInterval = () => 0;

// app.js registers every route and draws the current address; importing it
// with location at "/" would navigate, so it is imported at an address with
// no screen, and each screen is then drawn through its own `draw`, the path a
// browser takes, terms panel included.
location.pathname = '/__harness__';
const { draw } = await import(pathToFileURL(`${jsRoot}/app.js`).href);
await new Promise((r) => setImmediate(r));

function serialize(node) {
  if (node instanceof Text) return { text: node.data };
  return {
    tag: node.tagName.toLowerCase(),
    attrs: Object.fromEntries(node.attributes),
    listeners: node.listeners,
    children: node.childNodes.map(serialize),
  };
}

const out = {};
for (const address of input.paths) {
  const [pathname, search = ''] = address.split('?');
  location.pathname = pathname;
  location.search = search ? `?${search}` : '';
  try {
    await draw();
    const text = screenEl.textContent;
    if (text.includes('This screen could not be drawn') || text.includes('No screen at this address')) {
      throw new Error(text.slice(0, 400));
    }
    out[address] = serialize(screenEl);
  } catch (error) {
    out[address] = { error: String(error && error.stack ? error.stack : error) };
  }
}
// Exit once the line is written: a pending write to a pipe is lost on exit.
process.stdout.write(`DONE ${JSON.stringify(out)}\n`, () => process.exit(0));
