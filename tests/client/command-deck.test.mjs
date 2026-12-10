import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { pageModules } from './page-assets.mjs';
import test from 'node:test';
import { JSDOM } from 'jsdom';
import { orbitalPosition, orbitals, ringAround, shortestAngle, toVector } from '../../public/globe.js';
import { deckStatus, pickWireStories, relativeAge, renderWire, safeLink } from '../../public/command-center.js';

const root = new URL('../../public/', import.meta.url);

test('globe motion helpers: shortest turns, ripples on the surface and bounded orbits', () => {
  assert.ok(Math.abs(shortestAngle(0.1, Math.PI * 2 - 0.1) + 0.2) < 1e-9, 'turns the short way across zero');
  assert.ok(Math.abs(shortestAngle(-3, 3) - (6 - Math.PI * 2)) < 1e-9);
  const ring = ringAround(toVector(50, 10), 0.2, 12);
  assert.equal(ring.length, 12);
  for (const point of ring) assert.ok(Math.abs(Math.hypot(...point) - 1) < 1e-9, 'ripple points stay on the sphere');
  const center = toVector(50, 10);
  for (const point of ring) {
    const dot = point[0] * center[0] + point[1] * center[1] + point[2] * center[2];
    assert.ok(Math.abs(Math.acos(Math.min(1, dot)) - 0.2) < 1e-9, 'ripple radius is the requested angle');
  }
  const sats = orbitals(40);
  assert.deepEqual(orbitals(40), sats, 'orbits are deterministic');
  for (const orbit of sats) {
    const radius = Math.hypot(...orbitalPosition(orbit, 12.5));
    assert.ok(radius > 1.1 && radius < 1.6 && Math.abs(radius - orbit.radius) < 1e-9, 'satellites fly above the surface');
  }
});

test('the deck status is one plain sentence about today\'s coverage', () => {
  assert.equal(deckStatus({ stories: 1664, publishers: 184, regions: 6 }), '1,664 stories from 184 publishers across 6 regions in the last 24 hours.');
  assert.equal(deckStatus({ stories: 12, publishers: 1, regions: 1 }), '12 stories from 1 publisher in the last 24 hours.');
  assert.equal(deckStatus({ stories: 40 }), '40 stories in the last 24 hours.');
  assert.equal(deckStatus({ stories: 0, publishers: 3 }), '');
  assert.equal(safeLink('https://user:pw@x.example/'), '');
  assert.equal(safeLink('https://x.example/a'), 'https://x.example/a');
});

test('relative ages stay readable across the day boundary', () => {
  const now = Date.parse('2026-11-23T12:00:00Z');
  assert.equal(relativeAge('2026-11-23T11:40:00Z', now), '20 min ago');
  assert.equal(relativeAge('2026-11-23T02:00:00Z', now), '10 h ago');
  assert.equal(relativeAge('2026-11-19T12:00:00Z', now), '4 d ago');
  assert.equal(relativeAge('not a date', now), '');
});

test('the homepage carries the deck markup and loads the deck after the globe', () => {
  const html = readFileSync(new URL('index.html', root), 'utf8');
  for (const id of ['command-deck', 'signal-globe', 'deck-status', 'edition-coverage', 'deck-wire', 'motion-toggle']) {
    assert.match(html, new RegExp(`id="${id}"`), `index.html needs #${id}`);
  }
  for (const id of ['deck-telemetry', 'deck-transmission', 'deck-beam']) {
    assert.doesNotMatch(html, new RegExp(`id="${id}"`), `#${id} was removed from the front page`);
  }
  const modules = pageModules(html);
  assert.ok(modules.indexOf('/globe-home.js') >= 0 && modules.indexOf('/globe-home.js') < modules.indexOf('/command-center.js'));
});

test('live news renders only safe and distinct publisher links and one keyboard focus target per story', () => {
  const dom = new JSDOM(readFileSync(new URL('index.html', root), 'utf8'));
  try {
    const wire = dom.window.document.getElementById('deck-wire');
    const stories = pickWireStories([
      { title: '<b>Chip industry report</b>', url: 'https://news.example/chips', publisher: 'News' },
      { title: 'Second story from the same publisher', url: 'https://news.example/cloud', publisher: 'NEWS' },
      { title: 'Syndicated link', url: 'https://news.example/chips', publisher: 'Syndicator' },
      { title: 'Unsafe link', url: 'javascript:alert(1)', publisher: 'Unsafe' },
      { title: 'Release notes', url: 'https://updates.example/releases', publisher: 'Updates', coverage: 'release' },
      { title: 'Architecture discussion', url: 'https://engineering.example/post', publisher: 'Engineering' },
    ]);
    assert.equal(stories.length, 2);
    renderWire(wire, stories);
    const message = wire.querySelector('.deck-wire-status');
    assert.equal(message.hidden, true);
    assert.equal(wire.hasAttribute('data-loop'), true);
    assert.equal(wire.querySelector('b'), null);
    assert.equal(wire.querySelector('.deck-wire-headline').textContent, '<b>Chip industry report</b>');
    assert.deepEqual([...wire.querySelectorAll('a:not([tabindex="-1"])')].map(a => a.href), stories.map(story => story.url));
    assert.equal(wire.querySelectorAll('[aria-hidden="true"] a[tabindex="-1"]').length, 2);
    renderWire(wire, stories.slice(0, 1));
    assert.equal(wire.hasAttribute('data-loop'), false);
    assert.equal(wire.querySelectorAll('a').length, 1);
    renderWire(wire, []);
    assert.equal(message.hidden, false);
    assert.equal(wire.querySelectorAll('a').length, 0);
  } finally { dom.window.close(); }
});

function ambientPage({ reduce = false, stored = null, width = 1280 } = {}) {
  const dom = new JSDOM('<html><body><header><div class="site-tools"><select></select></div></header></body></html>',
    { url: 'https://informa.test/', runScripts: 'outside-only', pretendToBeVisual: true });
  const { window } = dom;
  window.matchMedia = (query) => ({
    matches: query.includes('reduced-motion') ? reduce : query.includes('max-width: 560px') ? width <= 560 : false,
    media: query, addEventListener() {}, removeEventListener() {},
  });
  if (stored) window.localStorage.setItem('informa-motion', stored);
  window.eval(readFileSync(new URL('ambient.js', root), 'utf8'));
  return dom;
}

test('motion setting follows system settings and a stored choice', () => {
  let dom = ambientPage();
  let { document } = dom.window;
  assert.equal(document.documentElement.dataset.motion, 'on');
  const seen = [];
  dom.window.informaMotion.onChange((on) => seen.push(on));
  dom.window.informaMotion.set(false);
  assert.equal(document.documentElement.dataset.motion, 'off');
  assert.equal(dom.window.localStorage.getItem('informa-motion'), 'off');
  assert.deepEqual(seen, [false]);
  dom.window.close();

  dom = ambientPage({ reduce: true });
  assert.equal(dom.window.document.documentElement.dataset.motion, 'off', 'reduced-motion readers start still');
  dom.window.close();
  dom = ambientPage({ reduce: true, stored: 'on' });
  assert.equal(dom.window.document.documentElement.dataset.motion, 'on', 'an explicit choice wins');
  dom.window.close();
});
