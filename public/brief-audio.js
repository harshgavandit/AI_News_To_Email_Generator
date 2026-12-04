// The narrated brief. GitHub voices each story and publishes MP3 clips on GitHub Pages, so playing
// it costs the site nothing. When a story on screen has no clip yet, the browser's own voice reads the
// brief instead, so listeners never hear two voices in one brief.
export const AUDIO_BASE = "https://harshgavandit.github.io/AI_News_To_Email_Generator/brief-audio/";

export function editionFor(plan) {
  return plan?.hours === 168 ? "week" : "day";
}

export function loadBriefAudio(plan, options) {
  return loadEdition(editionFor(plan), options);
}

// Story id -> clip URL for every story voiced in the daily and weekly briefs, for single-story Listen.
export async function storyClips(options) {
  const clips = new Map();
  for (const edition of ["day", "week"]) {
    const manifest = await loadEdition(edition, options);
    for (const clip of manifest?.stories || []) {
      const url = resolveClip(clip, options?.base);
      if (url && !clips.has(String(clip.id))) clips.set(String(clip.id), url);
    }
  }
  return clips;
}

function resolveClip(clip, base = AUDIO_BASE) {
  if (!clip?.url) return null;
  try {
    const url = new URL(clip.url, base);
    return url.protocol === "https:" ? url.href : null;
  } catch {
    return null;
  }
}

// The most natural-sounding installed voice for the language: the browser fallback, not the default robot.
const NATURAL = /natural|neural|online|enhanced|premium|siri|google|samantha|daniel|karen|moira|serena/i;
export function pickVoice(voices, lang = "en") {
  const wanted = String(lang || "en").toLowerCase().split("-")[0];
  const matching = (voices || []).filter((voice) => String(voice.lang || "").toLowerCase().split(/[-_]/)[0] === wanted);
  if (!matching.length) return null;
  const score = (voice) => (NATURAL.test(voice.name) ? 4 : 0) + (voice.localService === false ? 2 : 0)
    + (/^en-(us|gb|in)/i.test(voice.lang) ? 1 : 0) + (voice.default ? 0.5 : 0);
  return [...matching].sort((a, b) => score(b) - score(a))[0];
}

export async function loadEdition(edition, { fetcher = globalThis.fetch, base = AUDIO_BASE, timeoutMs = 4000 } = {}) {
  if (typeof fetcher !== "function") return null;
  const controller = typeof AbortController === "function" ? new AbortController() : null;
  const timer = controller ? setTimeout(() => controller.abort(), timeoutMs) : null;
  try {
    const response = await fetcher(`${base}${edition}.json`, { signal: controller?.signal, cache: "no-cache" });
    if (!response?.ok) return null;
    const manifest = await response.json();
    return manifest && Array.isArray(manifest.stories) ? manifest : null;
  } catch {
    return null;
  } finally {
    if (timer) clearTimeout(timer);
  }
}

// Intro, one clip per story in the order shown, then the outro; null unless every story has a clip.
export function briefPlaylist(manifest, stories, base = AUDIO_BASE) {
  if (!manifest || !Array.isArray(manifest.stories) || !stories?.length) return null;
  const byId = new Map(manifest.stories.filter((clip) => clip?.url).map((clip) => [String(clip.id), clip]));
  const clips = [];
  for (const story of stories) {
    const clip = byId.get(String(story?.id));
    if (!clip) return null;
    clips.push(clip);
  }
  const playlist = [manifest.intro, ...clips, manifest.outro]
    .filter((clip) => clip?.url)
    .map((clip) => ({ url: resolveClip(clip, base), text: typeof clip.text === "string" ? clip.text : "" }));
  return playlist.every((clip) => clip.url) ? playlist : null;
}

// Plays clips one after another with a short breath between them. onError(heard) says whether the
// listener had already heard something, so the caller can fall back to the browser voice only at the start.
export function playClips(clips, { AudioCtor = globalThis.Audio, onEnd, onError, gapMs = 450 } = {}) {
  const element = new AudioCtor();
  element.preload = "auto";
  let index = 0;
  let stopped = false;
  let timer = null;
  const finish = (callback, ...args) => {
    if (stopped) return;
    stopped = true;
    clearTimeout(timer);
    callback?.(...args);
  };
  const fail = () => {
    const heard = index > 1;
    element.pause?.();
    finish(onError, heard);
  };
  const next = () => {
    if (stopped) return;
    if (index >= clips.length) return finish(onEnd);
    element.src = clips[index++].url;
    try {
      element.play()?.catch?.(fail);
    } catch {
      fail();
    }
  };
  element.addEventListener("ended", () => {
    if (!stopped) timer = setTimeout(next, gapMs);
  });
  element.addEventListener("error", fail);
  next();
  return {
    stop() {
      stopped = true;
      clearTimeout(timer);
      element.pause?.();
    },
    get position() {
      return index;
    },
  };
}
