// The table component every screen uses.
//
// columns: [{ key, label, width, align: 'right'?, render: (row) => Node|string }]
// rows:    an array of plain objects from the API
// rowHref: (row) => a viewer path, making each row a link; omit for plain rows
// empty:   a Node shown in place of the rows when there are none
// minWidth: the width below which the table scrolls sideways in its frame

import { h } from './dom.js';

export function table({ columns, rows, rowHref, empty, minWidth = 0 }) {
  const template = columns.map((c) => c.width || 'minmax(0, 1fr)').join(' ');
  const cell = (c, content) =>
    h('span', { class: c.align === 'right' ? 'align-right' : undefined }, content);

  const head = h(
    'div',
    { class: 'table-row table-head', role: 'row', style: { gridTemplateColumns: template } },
    columns.map((c) =>
      h('span', { role: 'columnheader', class: c.align === 'right' ? 'align-right' : undefined },
        c.label),
    ),
  );

  const body = rows.length
    ? rows.map((row) => {
        const attrs = { class: 'table-row', role: 'row', style: { gridTemplateColumns: template } };
        const cells = columns.map((c) => cell(c, c.render ? c.render(row) : row[c.key]));
        return rowHref
          ? h('a', { ...attrs, href: rowHref(row), 'data-link': true }, cells)
          : h('div', attrs, cells);
      })
    : [h('div', { class: 'table-empty' }, empty || 'Nothing to show.')];

  return h(
    'div',
    { class: 'table-frame' },
    h('div', { role: 'table', style: { minWidth: minWidth ? `${minWidth}px` : undefined } },
      head, body),
  );
}
