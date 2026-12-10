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
  assert.deepEqual(links.map(link => link.href), ['https://razorpay.me/@InformaAI', 'https://www.paypal.com/ncp/payment/92VZLYSUUTHXJ']);
  for (const link of links) {
    assert.match(link.href, /^https:\/\//);
    assert.equal(link.target, '_blank');
    assert.match(link.rel, /noopener/);
  }
  assert.ok(doc.querySelector('#support-title') === null);
  const qr = doc.querySelector('.support-qr img');
  assert.equal(qr.getAttribute('src'), '/upi-coffee-qr.webp');
  assert.match(qr.getAttribute('alt'), /UPI QR code/);
});

test('the About page explains support and links to the coffee page', () => {
  const doc = page('about.html');
  assert.ok(doc.querySelector('#support a[href="/coffee.html"]'));
});

test('footers and information pages link the terms and refund policy', () => {
  for (const name of readdirSync(new URL('../../public/', import.meta.url)).filter(file => file.endsWith('.html'))) {
    const doc = page(name);
    if (doc.querySelector('.footer-nav')) {
      assert.ok(doc.querySelector('.footer-nav a[href="/terms.html"]'), `${name} terms`);
      assert.ok(doc.querySelector('.footer-nav a[href="/refunds.html"]'), `${name} refunds`);
    }
  }
  for (const name of ['about.html', 'privacy.html', 'trust.html', 'terms.html', 'refunds.html']) {
    const nav = page(name).querySelector('.information-nav');
    assert.ok(nav.querySelector('a[href="/terms.html"]') && nav.querySelector('a[href="/refunds.html"]'), name);
  }
  for (const name of ['terms.html', 'refunds.html']) {
    const doc = page(name);
    assert.ok(doc.querySelector('a[href="mailto:hello@getinformdaily.com"]'), name);
    assert.equal(doc.querySelector(`.information-nav a[href="/${name}"]`).getAttribute('aria-current'), 'page');
  }
  assert.ok(page('coffee.html').querySelector('.support-note a[href="/refunds.html"]'));
});

test('the homepage sidebar offers the coffee page', () => {
  const link = page('index.html').querySelector('.workspace-sidebar a.sidebar-coffee[href="/coffee.html"]');
  assert.ok(link);
  assert.match(link.textContent, /Buy me a coffee/);
});
