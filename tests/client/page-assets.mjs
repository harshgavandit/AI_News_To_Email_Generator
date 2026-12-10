// Pages may load a bundle built from scripts/web-bundles.json; these helpers list the source files
// a page loads, in order, whether it links them directly or through its bundle.
import { readFileSync } from 'node:fs';

const bundles = JSON.parse(readFileSync(new URL('../../scripts/web-bundles.json', import.meta.url), 'utf8'));

function expand(path, kind) {
  const bundle = path.match(new RegExp(`^/bundles/([a-z0-9-]+)\\.${kind}\\?v=[a-z0-9]+$`));
  return bundle ? bundles[bundle[1]][kind].map(file => `/${file}`) : [path];
}

export function pageStylesheets(html) {
  return [...html.matchAll(/<link rel="stylesheet" href="([^"]+)"/g)].flatMap(match => expand(match[1], 'css'));
}

export function pageModules(html) {
  return [...html.matchAll(/<script type="module" src="([^"]+)"><\/script>/g)].flatMap(match => expand(match[1], 'js'));
}
