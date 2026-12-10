import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { JSDOM } from 'jsdom';

const page = name => new JSDOM(readFileSync(new URL(`../../public/${name}`, import.meta.url), 'utf8')).window.document;

test('every page with site tools and a footer offers the coffee page', () => {
  for (const name of readdirSync(new URL('../../public/', import.meta.url)).filter(file => file.endsWith('.html'))) {
    const doc = page(name);
    if (doc.querySelector('.site-tools')) {
      const link = doc.querySelector('.site-tools a.support-link[href="/coffee.html"]');
      assert.ok(link, `${name} header`);
      assert.equal(link.getAttribute('aria-label'), 'Buy me a coffee');
    }
    if (doc.querySelector('.footer-nav')) assert.ok(doc.querySelector('.footer-nav a[href="/coffee.html"]'), `${name} footer`);
  }
});

test('the coffee page offers Razorpay for India and PayPal elsewhere in new tabs', () => {
  const doc = page('coffee.html');
  assert.equal(doc.querySelector('h1').textContent, 'Buy me a coffee');
  const links = [...doc.querySelectorAll('.support-option a.button')];
  assert.deepEqual(links.map(link => link.href), ['https://razorpay.me/@InformaAI', 'https://paypal.me/harshGavand']);
  for (const link of links) {
    assert.match(link.href, /^https:\/\//);
    assert.equal(link.target, '_blank');
    assert.match(link.rel, /noopener/);
  }
  assert.ok(doc.querySelector('#support-title') === null);
});

test('the About page explains support and links to the coffee page', () => {
  const doc = page('about.html');
  assert.ok(doc.querySelector('#support a[href="/coffee.html"]'));
});
