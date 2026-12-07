"use strict";

/*
 * Informa AI motion setting: one site-wide switch that the remaining animations check.
 * It follows the reader's system preference unless they chose otherwise on an earlier visit.
 * Motion on the site answers a reader's action (opening, expanding, turning the globe);
 * nothing moves on its own, so no on-page pause control is needed (WCAG 2.2.2).
 */
(() => {
  const root = document.documentElement;
  const KEY = "informa-motion";
  const systemReduce = matchMedia("(prefers-reduced-motion: reduce)");
  const listeners = new Set();
  const read = () => { try { return localStorage.getItem(KEY); } catch { return null; } };
  const stored = read();

  const motion = {
    allowed: () => root.dataset.motion !== "off",
    set(on) {
      root.dataset.motion = on ? "on" : "off";
      try { localStorage.setItem(KEY, on ? "on" : "off"); } catch { /* Private mode: keep for this page. */ }
      for (const listener of listeners) listener(on);
    },
    onChange(listener) { listeners.add(listener); return () => listeners.delete(listener); },
  };
  root.dataset.motion = stored === "on" || stored === "off" ? stored : systemReduce.matches ? "off" : "on";
  systemReduce.addEventListener?.("change", (event) => { if (!read()) motion.set(!event.matches); });
  window.informaMotion = motion;
})();
