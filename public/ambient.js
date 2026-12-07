"use strict";

/*
 * The homepage pause control and interactive animations share a motion preference.
 * Follow the system preference until the reader makes an explicit choice.
 */
(() => {
  const root = document.documentElement;
  const KEY = "informa-motion";
  const systemReduce = matchMedia("(prefers-reduced-motion: reduce)");
  const listeners = new Set();
  const read = () => { try { return localStorage.getItem(KEY); } catch { return null; } };
  let choice = read();

  function apply(on) {
    root.dataset.motion = on ? "on" : "off";
    for (const listener of listeners) listener(on);
  }

  const motion = {
    allowed: () => root.dataset.motion !== "off",
    set(on) {
      choice = on ? "on" : "off";
      try { localStorage.setItem(KEY, choice); } catch { /* Private mode: keep for this page. */ }
      apply(on);
    },
    onChange(listener) { listeners.add(listener); return () => listeners.delete(listener); },
  };
  if (choice !== "on" && choice !== "off") choice = null;
  apply(choice === null ? !systemReduce.matches : choice === "on");
  systemReduce.addEventListener?.("change", (event) => { if (choice === null) apply(!event.matches); });
  window.informaMotion = motion;
})();
