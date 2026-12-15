// The globe, live news ticker and coverage status share the homepage news request.
import { mountSignalGlobe, regionCounts } from "./globe-home.js";
import { readHomeOverview } from "./home-overview.js";

export function safeLink(value) {
  try {
    const url = new URL(value);
    return url.protocol === "https:" && !url.username && !url.password ? url.href : "";
  } catch {
    return "";
  }
}

export function relativeAge(iso, now = Date.now()) {
  const time = Date.parse(iso);
  if (!Number.isFinite(time)) return "";
  const minutes = Math.max(0, Math.round((now - time) / 60000));
  if (minutes < 60) return `${Math.max(1, minutes)} min ago`;
  const hours = Math.round(minutes / 60);
  return hours < 48 ? `${hours} h ago` : `${Math.round(hours / 24)} d ago`;
}

export function deckStatus({ stories, publishers, regions } = {}) {
  const format = new Intl.NumberFormat("en");
  if (!Number.isFinite(stories) || stories <= 0) return "";
  const from = Number.isFinite(publishers) && publishers > 0
    ? ` from ${format.format(publishers)} publisher${publishers === 1 ? "" : "s"}` : "";
  const across = Number.isFinite(regions) && regions > 1 ? ` across ${regions} regions` : "";
  return `${format.format(stories)} stories${from}${across} in the last 24 hours.`;
}

// Counts the numbers in a sentence up from zero, once, then leaves the final text in place.
// `latest` can supply newer text that arrived during the count; it is shown when the count ends.
export function rollUpNumbers(element, text, { duration = 1100, view = window, latest = () => text } = {}) {
  const parts = text.split(/(\d[\d,]*)/);
  // Counts roll; a time span such as "24 hours" stays as it is.
  const targets = parts.map((part, index) =>
    index % 2 && !/^\s*(hour|day|min)/.test(parts[index + 1] || "") ? Number(part.replace(/,/g, "")) : null);
  if (!targets.some((value) => value > 0) || !view.requestAnimationFrame) {
    element.textContent = text;
    return () => {};
  }
  let stopped = false;
  const format = new Intl.NumberFormat("en");
  const start = view.performance.now();
  const step = (now) => {
    if (stopped) return;
    const t = Math.min(1, Math.max(0, (now - start) / duration));
    const k = 1 - Math.pow(1 - t, 3);
    element.textContent = t >= 1 ? latest() : parts.map((part, index) =>
      targets[index] === null ? part : format.format(Math.round(targets[index] * k))).join("");
    if (t < 1) view.requestAnimationFrame(step);
  };
  view.requestAnimationFrame(step);
  return () => { stopped = true; };
}

// A soft light follows the pointer across the dark front-page panel (mouse and trackpad only).
export function mountDeckSpotlight(deck, view = window) {
  if (!deck || !view.matchMedia?.("(hover: hover) and (pointer: fine)").matches) return;
  let frame = 0;
  let point = null;
  const paint = () => {
    frame = 0;
    if (!point) return;
    deck.style.setProperty("--spot-x", `${point.x}px`);
    deck.style.setProperty("--spot-y", `${point.y}px`);
  };
  deck.addEventListener("pointermove", (event) => {
    if (view.informaMotion && !view.informaMotion.allowed()) return;
    const box = deck.getBoundingClientRect();
    point = { x: event.clientX - box.left, y: event.clientY - box.top };
    deck.classList.add("is-spotlit");
    frame ||= view.requestAnimationFrame(paint);
  });
  deck.addEventListener("pointerleave", () => deck.classList.remove("is-spotlit"));
}

export function pickWireStories(articles) {
  const seenLinks = new Set();
  const seenPublishers = new Set();
  const stories = [];
  for (const article of Array.isArray(articles) ? articles : []) {
    if (!article || article.coverage === "release" || typeof article.title !== "string") continue;
    const title = article.title.trim();
    const url = safeLink(article.url);
    const publisher = String(article.publisher || article.sourceName || "").trim();
    if (!title || !url || !publisher || seenLinks.has(url) || seenPublishers.has(publisher.toLowerCase())) continue;
    seenLinks.add(url);
    seenPublishers.add(publisher.toLowerCase());
    stories.push({ title, url, publisher, age: relativeAge(article.published_at) });
    if (stories.length === 14) break;
  }
  return stories;
}

export function renderWire(wire, stories) {
  const doc = wire.ownerDocument;
  const list = doc.createElement("ul");
  list.className = "deck-wire-list";
  list.setAttribute("role", "list");
  for (const story of stories) {
    const item = doc.createElement("li");
    const link = doc.createElement("a");
    link.href = story.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    const headline = doc.createElement("span");
    headline.className = "deck-wire-headline";
    headline.textContent = story.title;
    const publisher = doc.createElement("span");
    publisher.className = "deck-wire-publisher";
    publisher.textContent = [story.publisher, story.age].filter(Boolean).join(" · ");
    link.append(headline, publisher);
    item.append(link);
    list.append(item);
  }
  const track = wire.querySelector(".deck-wire-track");
  track.replaceChildren(list);
  if (stories.length > 1) {
    const echo = list.cloneNode(true);
    echo.setAttribute("aria-hidden", "true");
    for (const link of echo.querySelectorAll("a")) link.tabIndex = -1;
    echo.addEventListener("pointerdown", (event) => event.preventDefault());
    track.append(echo);
  }
  track.style.setProperty("--wire-duration", `${stories.length * 7}s`);
  wire.toggleAttribute("data-loop", stories.length > 1);
  const message = wire.querySelector(".deck-wire-status");
  message.textContent = "No headlines to show right now.";
  message.hidden = stories.length > 0;
}

export function mountCommandDeck(doc = document) {
  const deck = doc.getElementById("command-deck");
  const host = doc.getElementById("signal-globe");
  if (!deck || !host || deck.dataset.mounted) return null;
  deck.dataset.mounted = "true";
  const mounted = mountSignalGlobe(doc);
  const globe = mounted?.globe || null;
  const view = doc.defaultView;
  const motion = view.informaMotion;
  const wire = doc.getElementById("deck-wire");
  const toggle = doc.getElementById("motion-toggle");
  const viewport = wire.querySelector(".deck-wire-viewport");
  let globeVisible = true;
  let wireVisible = true;
  function syncMotion() {
    const on = motion?.allowed() ?? !view.matchMedia("(prefers-reduced-motion: reduce)").matches;
    toggle.textContent = on ? "Pause motion" : "Resume motion";
    toggle.hidden = !motion || (!globe && !wire.hasAttribute("data-loop"));
    deck.toggleAttribute("data-globe-spinning", Boolean(globe && on && globeVisible && !doc.hidden));
    wire.toggleAttribute("data-running", on && wireVisible && !doc.hidden);
  }
  motion?.onChange(syncMotion);
  toggle.addEventListener("click", () => motion?.set(!motion.allowed()));
  viewport.addEventListener("focusout", (event) => {
    if (!viewport.contains(event.relatedTarget) && motion?.allowed()) viewport.scrollLeft = 0;
  });
  if ("IntersectionObserver" in view) {
    const observer = new view.IntersectionObserver((entries) => {
      for (const entry of entries) {
        if (entry.target === host) globeVisible = entry.isIntersecting;
        else wireVisible = entry.isIntersecting;
      }
      syncMotion();
    });
    observer.observe(host);
    observer.observe(wire);
  }
  doc.addEventListener("visibilitychange", syncMotion);
  syncMotion();
  const status = doc.getElementById("deck-status");
  const counts = { stories: NaN, publishers: NaN, regions: NaN };
  let rolled = false;
  let rolling = false;
  let current = "";
  const render = () => {
    if (!status) return;
    const text = deckStatus(counts);
    current = text;
    if (rolling) return;
    // The first real count rolls up from zero; later updates (like the region count) just replace it.
    const reduce = view.matchMedia?.("(prefers-reduced-motion: reduce)").matches || (motion && !motion.allowed());
    if (!rolled && text && !reduce) {
      rolled = true;
      rolling = true;
      rollUpNumbers(status, text, { view, latest: () => current });
      view.setTimeout(() => { rolling = false; }, 1200);
      return;
    }
    if (text) rolled = true;
    status.textContent = text;
  };
  mountDeckSpotlight(deck, view);

  const select = doc.getElementById("region");
  const readRegions = () => {
    counts.regions = Object.values(regionCounts(select)).filter((count) => count > 0).length;
    render();
  };
  if (select) new MutationObserver(readRegions).observe(select, { childList: true, subtree: true, characterData: true });

  async function load() {
    try {
      const overview = await readHomeOverview();
      let data = overview?.wire;
      if (!data) {
        const response = await fetch("/api/news?hours=24&limit=50&sort=latest&catalog=0", { credentials: "omit" });
        if (!response.ok) throw new Error("Ticker unavailable");
        data = await response.json();
      }
      counts.stories = Number(data.total);
      counts.publishers = data.publishers ?? Object.keys(data.source_counts || {}).filter((key) => key !== "all").length;
      renderWire(wire, pickWireStories(data.articles));
      syncMotion();
      readRegions();
    } catch {
      renderWire(wire, []);
    }
  }

  const start = () => (window.requestIdleCallback ? requestIdleCallback(load, { timeout: 1200 }) : setTimeout(load, 300));
  if (doc.readyState === "complete") start();
  else addEventListener("load", start, { once: true });
  return { counts, render };
}

if (typeof document !== "undefined" && document.getElementById("command-deck")) {
  // Wait for ambient.js (a deferred script later in the page) so the motion switch is shared.
  if (window.informaMotion || document.readyState === "complete") mountCommandDeck();
  else document.addEventListener("DOMContentLoaded", () => mountCommandDeck(), { once: true });
}
