// Prints the viewer's shared table of term explanations (terms.js) as JSON,
// for tests/test_viewer_newcomer.py. argv[2]: path to terms.js.

import { pathToFileURL } from 'node:url';

const { TERMS } = await import(pathToFileURL(process.argv[2]).href);
process.stdout.write(JSON.stringify(TERMS));
