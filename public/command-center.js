// Informa AI front page deck: the Signal Globe region picker and a one-line status of today's
// coverage. Nothing here is needed to read news; the Reading Room below carries every story.
import { mountSignalGlobe, regionCounts } from "./globe-home.js";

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

export function mountCommandDeck(doc = document) {
  const deck = doc.getElementById("command-deck");
  const host = doc.getElementById("signal-globe");
  if (!deck || !host || deck.dataset.mounted) return null;
  deck.dataset.mounted = "";
  const mounted = mountSignalGlobe(doc);
  const globe = mounted?.globe || null;
  // The globe is a region picker, not a screensaver: it holds still until a reader turns it.
  globe?.setMotion?.(false);
  const status = doc.getElementById("deck-status");
  const counts = { stories: NaN, publishers: NaN, regions: NaN };
  const render = () => {
    if (!status) return;
    status.textContent = deckStatus(counts);
    status.hidden = !status.textContent;
  };

  const select = doc.getElementById("region");
  const readRegions = () => {
    counts.regions = Object.values(regionCounts(select)).filter((count) => count > 0).length;
    render();
  };
  if (select) new MutationObserver(readRegions).observe(select, { childList: true, subtree: true, characterData: true });

  async function load() {
    try {
      const response = await fetch("/api/news?hours=24&limit=50&sort=latest&catalog=0", { headers: { accept: "application/json" } });
      if (!response.ok) return;
      const data = await response.json();
      counts.stories = Number(data.total);
      counts.publishers = Object.keys(data.source_counts || {}).filter((key) => key !== "all").length;
      readRegions();
    } catch { /* The status line is optional; the Reading Room below has the same stories. */ }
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
