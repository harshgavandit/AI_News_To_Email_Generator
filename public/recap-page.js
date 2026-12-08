// Weekly recap page: last week's biggest stories plus model launches, exploited bugs, incidents and releases.
import { briefPlaylist, loadEdition, pickVoice, playClips } from "./brief-audio.js";
import { speechScript } from "./daily-brief.js";

const byId = (id) => document.getElementById(id);
const WEEK = /^\d{4}-W\d{2}$/;

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function anchor(text, href, external = true) {
  const link = el("a", "", text);
  try {
    const url = new URL(href, location.origin);
    link.href = ["https:", "http:"].includes(url.protocol) ? url.href : "#";
  } catch { link.href = "#"; }
  if (external && !link.href.startsWith(location.origin)) {
    link.target = "_blank";
    link.rel = "noopener noreferrer";
  }
  return link;
}

function listItems(target, entries, empty) {
  const list = byId(target);
  list.replaceChildren(...(entries.length ? entries : [el("li", "muted", empty)]));
}

// "2026-11-23" -> "Nov 23, 2026", read as a calendar date (no time-zone shift).
export function readableDate(value) {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(value || ""));
  if (!match) return String(value || "");
  const date = new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3])));
  return date.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
}

export function renderRecap(data) {
  byId("recap-title").textContent = data.title;
  const [start, end] = [readableDate(data.start), readableDate(data.end)];
  byId("recap-range").textContent = data.complete === false
    ? `Notable headlines from ${start} to ${end}.`
    : `Stories from ${start} to ${end}, ranked by how many publishers reported them.`;
  document.title = `${data.title} | Informa AI`;
  const stats = byId("recap-stats");
  stats.replaceChildren(...[["AI models", data.stats.models], ["Exploited bugs", data.stats.exploited],
    ["Providers with incidents", data.stats.providers_with_incidents], ["Notable releases", data.stats.releases]]
    .map(([label, value]) => { const box = el("div"); box.append(el("dt", "", label), el("dd", "", String(value))); return box; }));
  stats.hidden = false;
  const note = Array.isArray(data.editor_note) ? data.editor_note : [];
  byId("recap-editor-section").hidden = !note.length;
  byId("recap-editor-note").replaceChildren(...note.map((line) => {
    const row = el("li");
    row.append(el("p", "", line.text), anchor(line.publisher || line.title, line.url));
    return row;
  }));
  listItems("recap-top", data.top_stories.map((story) => {
    const item = el("li", "recap-story");
    const title = anchor(story.title, story.url, !story.url.startsWith("/"));
    title.className = "recap-story-title";
    const meta = el("p", "recap-meta",
      story.outlets > 1 ? `${story.topic_label} · ${story.outlets} publishers · first reported by ${story.first_publisher}`
        : `${story.topic_label} · ${story.first_publisher}`);
    item.append(title, meta);
    if (story.summary) item.append(el("p", "recap-summary", story.summary));
    return item;
  }), "No grouped stories were stored for this week.");
  const simple = (text, href, meta) => { const item = el("li"); item.append(anchor(text, href)); if (meta) item.append(el("span", "recap-meta", ` ${meta}`)); return item; };
  listItems("recap-models", data.models.map((model) => simple(model.name, model.url,
    `${model.official ? "official · " : ""}${model.outlets} outlet${model.outlets === 1 ? "" : "s"}`)), "No model launches detected.");
  listItems("recap-security", data.exploited.map((item) => simple(item.cve, item.url, item.title)), "No exploited vulnerabilities reported.");
  listItems("recap-incidents", data.incidents.map((item) => simple(item.provider, item.url,
    `${item.updates} update${item.updates === 1 ? "" : "s"} · ${item.latest}`)), "No status-page incidents.");
  listItems("recap-releases", data.releases.map((item) => simple(`${item.project} ${item.version}`, item.url, item.level)), "No major or minor releases.");
  byId("recap-topics").replaceChildren(...data.topics.map((topic) => {
    const box = el("section", "recap-topic");
    box.append(el("h3", "", topic.label));
    const list = el("ul", "recap-list");
    list.append(...topic.stories.map((story) => simple(story.title, story.url, `${story.outlets} publishers`)));
    box.append(list);
    return box;
  }));
  const section = byId("recap-postmortem-section");
  section.hidden = !data.postmortem;
  if (data.postmortem) byId("recap-postmortem").replaceChildren(anchor(data.postmortem.title, data.postmortem.url),
    el("span", "recap-meta", ` ${data.postmortem.company}`));
  byId("recap-notice").textContent = data.notice;
}

function recapListener(fetcher, win, AudioCtor) {
  const button = byId("recap-listen");
  const note = byId("recap-voice-note");
  let player = null;
  let clips = null;
  let script = "";
  let generation = 0;
  const speech = win.speechSynthesis;
  const browserVoice = Boolean(speech && win.SpeechSynthesisUtterance);
  const stop = () => {
    const active = player;
    player = null;
    active?.stop();
    button.setAttribute("aria-pressed", "false");
    button.textContent = "Listen";
    note.hidden = true;
  };
  button.addEventListener("click", () => {
    if (player) return stop();
    if (!script && !clips) return;
    button.setAttribute("aria-pressed", "true");
    button.textContent = "Stop";
    if (script) {
      const utterance = new win.SpeechSynthesisUtterance(script);
      utterance.lang = "en";
      utterance.voice = pickVoice(speech.getVoices(), "en");
      const current = { stop: () => speech.cancel() };
      player = current;
      utterance.onend = utterance.onerror = () => { if (player === current) stop(); };
      speech.speak(utterance);
    } else {
      note.hidden = false;
      player = playClips(clips, { AudioCtor, onEnd: stop, onError: stop });
    }
  });
  return async (data) => {
    const current = ++generation;
    stop();
    clips = null;
    script = browserVoice ? speechScript(data.top_stories.map(row => ({
      title: row.title, publisher: row.first_publisher, why: { happened: row.summary },
    })), { label: `the week of ${readableDate(data.start)}` }) : "";
    if (script) {
      button.hidden = false;
      return;
    }
    button.hidden = true;
    const manifest = await loadEdition("recap", { fetcher });
    if (current !== generation || manifest?.week !== data.week) return;
    clips = briefPlaylist(manifest, data.top_stories);
    button.hidden = !clips;
  };
}

export async function startRecap({ fetcher = globalThis.fetch, win = window, AudioCtor = globalThis.Audio } = {}) {
  const status = byId("recap-status");
  const select = byId("recap-week");
  const narrate = recapListener(fetcher, win, AudioCtor);
  let loaded = false;

  async function load(week) {
    status.textContent = "Loading…";
    try {
      const response = await fetcher(week ? `/api/recap/${encodeURIComponent(week)}` : "/api/recap");
      if (response.status === 404) { status.textContent = "That week's recap isn't ready yet. Recaps are prepared early each Monday."; return; }
      if (!response.ok) throw new Error(String(response.status));
      const data = await response.json();
      renderRecap(data);
      narrate(data).catch(() => {});
      const weeks = data.weeks.some((entry) => entry.week === data.week) ? data.weeks : [{ week: data.week, title: data.title }, ...data.weeks];
      if (!loaded || select.options.length !== weeks.length) {
        select.replaceChildren(...weeks.map((entry) => Object.assign(el("option", "", entry.title.replace("This week in tech: ", "")), { value: entry.week })));
        loaded = true;
      }
      select.value = data.week;
      const url = new URL(win.location.href);
      url.searchParams.set("week", data.week);
      win.history.replaceState(null, "", url);
      status.textContent = "";
    } catch {
      status.textContent = "The recap couldn't load. Reload the page to try again.";
    }
  }

  select.addEventListener("change", () => load(select.value));
  const requested = new URLSearchParams(win.location.search).get("week");
  return load(WEEK.test(requested || "") ? requested : "");
}

if (typeof window !== "undefined" && byId("recap-top")) startRecap();
