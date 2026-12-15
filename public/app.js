"use strict";
import { coverageLabels, fillOptions, languageOptions, optionLabel, originalLanguage, regionId, regionOptions, topicOptions, subjectLabels } from "./catalog.js";
import { previewSegments, translatePreview } from "./english-preview.js";
import { initSavedViews } from "./saved-views.js";
import { createPreferences } from "./preferences.js";
import { readingContent } from "./reading-content.js";
import { readFeedback, toggleFeedback } from "./reader-feedback.js";
import { createDeliveryStatus } from "./delivery-status.js";
import { createStoryQuestion } from "./story-question.js";
import { countUse, noteReaderMilestone } from "./usage.js";
import { followedStories, followedTechnologies, saveStoryFollow } from "./technology-follow.js";
import { catchupCheckpoint, entryView, homeCatchupRequest, markCatchupCheckpoint } from "./catchup-home.js";
import { appendClaimEvidence, sourceEvidence } from "./claim-evidence.js";
import { searchLink } from "./search-context.js";
import { impactPanel } from "./personal-impact.js";
import { developmentLink } from "./development-link.js";
import { editionFreshnessText, nextSweepText } from "./reader-freshness.js";
import { markDevelopmentsSeen } from "./development-seen.js";
import { createCoverageDialog } from "./coverage-dialog.js";
import { coverageSummaryNode, firstReportedText } from "./coverage-summary.js";
import { createVisitCatchup } from "./visit-catchup.js";
import { catchupCard } from "./catchup-cards.js";
import { openVisit } from "./visit-history.js";
import { curiosityCardsQuery, renderCuriosityCards } from "./curiosity.js";
import { bindCardTracking } from "./curiosity-events.js";
import { createSearchSuggestions } from "./search-suggest.js";
import { addMute, mutedReason, muteCount, readMutes, removeMute, withoutMuted } from "./reader-mutes.js";
import { briefContext, briefPlan, progressText, speechScript, whyLines } from "./daily-brief.js";
import { briefPlaylist, loadBriefAudio, pickVoice, playClips, storyClips } from "./brief-audio.js";
import { readHomeOverview } from "./home-overview.js";

// The Reading Room and email briefs show English sources unless a reader picks another source language.
const DEFAULT_LANGUAGE = "en";
const $ = (id) => document.getElementById(id);
const views = ["feed", "for-you", "saved", "briefing", "catchup"];
const editions = ["saved", "briefing", "catchup"];
function workspaceFragment(url = location) {
  const [anchor, query] = url.hash.slice(1).split("?", 2);
  return { anchor, params: new URLSearchParams(query) };
}

function setWorkspaceFragment(url, anchor, params) {
  url.hash = params.size ? `${anchor}?${params}` : anchor;
}

let lastCatchup = catchupCheckpoint(window.localStorage);
let visibleCatchup = [];
let implicitHome = !location.search && !location.hash;
let revealDailyDelivery = workspaceFragment().anchor === "daily-delivery";
const state = {
  articles: [],
  recommendations: [],
  briefing: [],
  recommendationCandidates: 0,
  total: 0,
  cursor: null,
  digest: null,
  sources: [],
  healthSources: [],
  counts: {},
  topics: topicOptions(),
  regions: regionOptions(),
  languages: languageOptions,
  coverageTypes: coverageLabels,
  facets: {},
  controller: null,
  updateCheck: null,
  feedKey: "",
  feedCheckedAt: null,
  lastFeedRead: 0,
  topic: "all",
  source: "all",
  publisher: "",
  searching: false,
  hours: 24,
  view: "feed",
  briefPlan: briefPlan(),
  pins: new Map(),
  digestSources: new Set(),
  composing: false,
  mail: null,
  pending: null,
  tab: "build",
  delivery: "email",
  curiosityCards: [],
  curiosityVisibleCount: 4,
  curiosityFilter: { origin: "all", company: "all", theme: "all" },
  curiosityFacets: null,
  curiosityTotal: 0,
  curiosityPendingScheduledId: "",
};
const windows = { 0: "archive", 12: "12h", 24: "24h", 168: "7d", 720: "30d", 2160: "90d" };
const readingViews = ["feed", "for-you", "saved", "briefing", "catchup"];
const archiveViews = ["feed", "for-you"];
const defaultSort = (searching) => searching ? "relevance" : "latest";
const node = (tag, className, text) => {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text !== undefined) el.textContent = text;
  return el;
};
const status = (id, message, error = false) => {
  $(id).textContent = message;
  $(id).classList.toggle("error", error);
};
const readableTime = (value) =>
  value && !Number.isNaN(Date.parse(value))
    ? new Date(value).toLocaleString(undefined, {
        month: "short",
        day: "numeric",
        hour: "numeric",
        minute: "2-digit",
      })
    : "Not checked yet";
const storyAge = new Intl.RelativeTimeFormat(undefined, { numeric: "always" });
function relativeTime(value, precision) {
  if (precision === "year") return String(value || "").slice(0, 4);
  if (precision === "day") return new Date(value).toLocaleDateString(undefined, { dateStyle: "medium", timeZone: "UTC" });
  const minutes = Math.floor((Date.now() - Date.parse(value)) / 60_000);
  if (!Number.isFinite(minutes) || minutes < 0) return readableTime(value);
  if (minutes === 0) return "Just now";
  if (minutes < 60) return storyAge.format(-minutes, "minute");
  if (minutes < 1440) return storyAge.format(-Math.floor(minutes / 60), "hour");
  return storyAge.format(-Math.floor(minutes / 1440), "day");
}
const externalLink = (url, label) => {
  const a = node("a", "", label);
  try {
    const target = new URL(url);
    if (target.protocol === "https:" && !target.username && !target.password) a.href = target.href;
  } catch {}
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  return a;
};
function publisherRegion(record) {
  const id = regionId(record);
  return id === "Global" ? "Global" :
    record.region && record.region !== id ? record.region : state.regions[id] || id;
}
function permittedImage(value) {
  try {
    const image = new URL(value);
    return image.protocol === "https:" && !image.username && !image.password &&
      ["i.ytimg.com", "media.dev.to", "media2.dev.to", "cdn.hashnode.com", "images.unsplash.com",
        "techcrunch.com", "theverge.com", "arstechnica.com", "cdn.arstechnica.net", "media.wired.com",
        "cdn.vox-cdn.com", "platform.theverge.com"].some((host) => image.hostname === host);
  } catch { return false; }
}
function deriveWhyItMatters(article) {
  return article.summary_basis === "ai_feed_summary" ? article.whyItMatters || "" : "";
}
function deriveKeyTakeaway(article) {
  return article.summary_basis === "ai_feed_summary" ? article.keyTakeaway || "" : "";
}
function normalizeEmail(value) {
  let [local, domain] = String(value || "")
    .trim()
    .toLowerCase()
    .split("@");
  if (domain === "gmail.com" || domain === "googlemail.com") {
    local = local.split("+")[0].replaceAll(".", "");
    domain = "gmail.com";
  }
  return `${local}@${domain}`;
}
const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
$("timezone-label").textContent = `(${timezone.replaceAll("_", " ")})`;
const date = new Date();
$("edition-date").dateTime = date.toLocaleDateString("sv-SE");
$("edition-date").textContent = new Intl.DateTimeFormat(undefined, { dateStyle: "full" }).format(date);

const savedKey = "informa-saved-v1";
const readKey = "informa-read-v1";
const layoutKey = "informa-story-layout";
window.addEventListener("storage", (event) => {
  if (event.key === "informa-reader-reset") location.reload();
});
const preferences = createPreferences($("personalization"), (addedFollow) => {
  if (addedFollow) readerMilestone("first_follow");
  reflectEditionInterests();
  if (state.view === "for-you") loadNews();
  syncFollowActions();
});
const saved = new Map();
const readStories = new Set();
let readBatch = new Set();
try {
  const stored = JSON.parse(localStorage.getItem(savedKey) || "[]");
  for (const item of stored.slice(0, 100)) {
    if (typeof item.id === "string" && typeof item.title === "string" && typeof item.url === "string") saved.set(item.id, item);
  }
} catch {}
try {
  const storedRead = JSON.parse(localStorage.getItem(readKey) || "[]");
  for (const id of storedRead) readStories.add(String(id));
} catch {}

function persistReadStories() {
  try {
    localStorage.setItem(readKey, JSON.stringify([...readStories].slice(-300)));
    return true;
  } catch { return false; }
}

function markAsRead(storyId) {
  const id = String(storyId);
  readBatch.delete(id);
  if (!readBatch.size) $("read-action-notice").hidden = true;
  readStories.delete(id);
  readStories.add(id);
  persistReadStories();
  const card = $("stories")?.querySelector(`[data-story-card-id="${CSS.escape(String(storyId))}"]`);
  if (card) {
    card.classList.add("is-read");
    card.classList.remove("is-unread");
    card.querySelector(".unread-dot")?.remove();
  }
}

function setLayout(layout, persist = false) {
  $("stories").classList.toggle("story-list", layout === "list");
  for (const option of ["cards", "list"])
    $(`layout-${option}`).setAttribute("aria-pressed", String(option === layout));
  if (persist) {
    try { localStorage.setItem(layoutKey, layout); } catch {}
  }
}
for (const option of ["cards", "list"])
  $(`layout-${option}`).addEventListener("click", () => setLayout(option, true));
try {
  setLayout(localStorage.getItem(layoutKey) === "list" ? "list" : "cards");
} catch {}

function reflectSavedCount() {
  $("saved-count").textContent = saved.size;
  $("saved-count").hidden = !saved.size;
  $("sidebar-saved-count").textContent = saved.size || "";
}

function toggleSaved(article) {
  const id = String(article.id);
  const removing = saved.has(id);
  if (!removing && saved.size >= 100) {
    status("news-status", "You can save up to 100 stories. Remove one to save another.", true);
    return;
  }
  const restoreFocus = document.activeElement?.dataset.storyId === id;
  const previousIndex = Array.from($("stories").querySelectorAll(".save-button")).findIndex((button) => button.dataset.storyId === id);
  if (removing) saved.delete(id);
  else saved.set(id, article);
  let persisted = false;
  try {
    localStorage.setItem(savedKey, JSON.stringify([...saved.values()]));
    persisted = true;
  } catch {}
  reflectSavedCount();
  renderStories();
  const actions = Array.from($("stories").querySelectorAll(".save-button"));
  const replacement = actions.find((button) => button.dataset.storyId === id) || actions[Math.min(previousIndex, actions.length - 1)];
  if (restoreFocus) (replacement || (state.view === "saved" ? $("saved-search") : $("reading-title"))).focus({ preventScroll: Boolean(replacement) });
  status("story-action-status", removing ? `Story removed. ${saved.size} saved.` :
    persisted ? `Story saved. ${saved.size} saved on this browser.` : "Story saved for this session. Browser storage is unavailable.");
}
async function request(url, options = {}) {
  const timeout = AbortSignal.timeout(65_000);
  const signal = options.signal ? AbortSignal.any([options.signal, timeout]) : timeout;
  const response = await fetch(url, { ...options, signal });
  let data;
  try {
    data = await response.json();
  } catch {
    throw new Error("The server is temporarily unavailable. Please try again.");
  }
  if (!response.ok) {
    const error = new Error(
      typeof data.detail === "string"
        ? data.detail
        : "This request could not be completed. Check your settings and try again.",
    );
    error.status = response.status;
    const retryAfter = Number(response.headers.get("Retry-After"));
    if (response.status === 429 && Number.isFinite(retryAfter) && retryAfter > 0)
      error.message += ` Try again after ${new Date(Date.now() + retryAfter * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}.`;
    throw error;
  }
  return data;
}
const jsonPost = (url, data) =>
  request(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
const deliveryStatus = createDeliveryStatus(request, readableTime);
const openCoverage = createCoverageDialog($("coverage-dialog"), { externalLink, readableTime });
const readingVisit = openVisit({ storage: (() => { try { return window.localStorage; } catch { return undefined; } })() });
// Stories published since the reader's last visit glow once, the first time they scroll into view.
const glowedStories = new Set();
const newStoryGlow = "IntersectionObserver" in window ? new IntersectionObserver((entries, observer) => {
  for (const entry of entries) {
    if (!entry.isIntersecting) continue;
    observer.unobserve(entry.target);
    const id = entry.target.dataset.storyCardId;
    if (glowedStories.has(id)) continue;
    glowedStories.add(id);
    entry.target.classList.add("story-glow");
  }
}, { threshold: 0.4 }) : null;
function readerMilestone(action) {
  try { noteReaderMilestone(action, { storage: window.localStorage, sessionStartedAt: readingVisit.startedAt }); } catch {}
}
readerMilestone("first_visit");
let lastVisitTouch = Date.now();
function touchReadingVisit() {
  if (document.hidden || Date.now() - lastVisitTouch < 60_000) return;
  lastVisitTouch = Date.now();
  readingVisit.touch();
}
window.addEventListener("pointerdown", touchReadingVisit, { passive: true });
window.addEventListener("keydown", touchReadingVisit);
const visitCatchup = createVisitCatchup({ region: $("visit-catchup"), request, openArticle: openVisitEvidence });

function coverageAction(story, className, label) {
  const button = node("button", className, label);
  button.type = "button";
  button.setAttribute("aria-haspopup", "dialog");
  button.addEventListener("click", () => openCoverage(story, button));
  return button;
}

function showEditionFallback(edition) {
  edition.replaceChildren(
    node("span", "edition-coverage-label", "Developing stories"),
    node("p", "", "Explore the latest technology coverage in the Reading Room."),
  );
  edition.setAttribute("aria-busy", "false");
}

async function loadHeadlines() {
  const edition = $("edition-coverage");
  try {
    const overview = await readHomeOverview();
    if (!edition.isConnected) return;
    const data = overview?.headlines ?? await request("/api/headlines", { credentials: "omit" });
    if (!edition.isConnected) return;
    const mutes = readMutes(window.localStorage);
    const coverage = (data.coverage || []).filter(story => !mutedReason(story, mutes));
    const articles = withoutMuted(data.articles, mutes).shown;
    const signals = Array.isArray(data.signals) ? withoutMuted(data.signals, mutes).shown : data.signals;
    if (Array.isArray(signals)) renderSignals(signals);
    else void loadSignals();
    const container = $("headlines-content");
    const otherCoverage = coverage.slice(1);
    container.classList.toggle("with-coverage", otherCoverage.length > 0);
    container.replaceChildren();
    const lead = coverage[0];
    if (lead) {
      const title = node("h2", "", lead.title);
      title.dir = "auto";
      edition.replaceChildren(node("span", "edition-coverage-label", "Developing story"), title,
        coverageAction(lead, "edition-coverage-button", `See how ${lead.sources.length} outlets covered it`));
      edition.setAttribute("aria-busy", "false");
    } else {
      showEditionFallback(edition);
    }
    for (const story of otherCoverage) {
      const feature = node("article", "coverage-lead");
      const updated = node("time", "muted", `Updated ${readableTime(story.updated_at)}`);
      updated.dateTime = story.updated_at;
      const meta = node("div", "coverage-meta");
      meta.append(node("span", "source-badge chips", story.topic), updated);
      const search = node("a", "coverage-search", "Browse related coverage");
      search.setAttribute("aria-label", `Browse coverage: ${story.title}`);
      search.href = `/?${new URLSearchParams({ q: story.query, window: "7d", sort: "relevance" })}#reading-room`;
      const actions = node("div", "coverage-actions");
      actions.append(coverageAction(story, "button secondary", `See how ${story.sources.length} outlets covered it`), search);
      feature.append(meta, node("h3", "", story.title), node("p", "", story.summary), actions);
      container.append(feature);
    }
    if (articles.length) {
      const list = node("ul", "headline-list");
      for (const article of articles) {
        const item = node("li");
        const heading = node("h3");
        if (article.language) heading.lang = article.language;
        heading.append(externalLink(article.url, article.title));
        const date = node("time", "", relativeTime(article.published_at, article.publication_date_precision));
        date.dateTime = article.published_at;
        date.title = article.publication_date_precision ? date.textContent : readableTime(article.published_at);
        const attribution = node("p", "muted", `${[article.publisher, publisherRegion(article)].filter(Boolean).join(" · ")} · `);
        attribution.append(date);
        item.append(node("span", "headline-topic", article.topic_label), heading, attribution);
        list.append(item);
      }
      container.append(list);
    }
    $("headlines").hidden = !otherCoverage.length && !articles.length;
    updateRailStatus();
    renderDiscoveries(withoutMuted(overview?.discoveries || [], mutes).shown);
  } catch {
    // Browsing and search still work when the optional headlines request fails.
    if (edition.isConnected) void loadSignals();
  } finally {
    if (edition.isConnected && edition.getAttribute("aria-busy") === "true") {
      showEditionFallback(edition);
    }
  }
}

function renderDiscoveries(articles) {
  const list = $("discoveries-list");
  list.replaceChildren();
  for (const article of articles.slice(0, 6)) {
    const item = node("li");
    const heading = node("h3");
    if (article.language) heading.lang = article.language;
    heading.append(externalLink(article.url, article.title));
    const date = node("time", "", relativeTime(article.published_at, article.publication_date_precision));
    date.dateTime = article.published_at;
    const attribution = node("p", "muted", `${article.publisher || "Original source"} · `);
    attribution.append(date);
    item.append(heading, attribution);
    list.append(item);
  }
  $("discoveries").hidden = !list.childElementCount;
}

function updateRailStatus() {
  const message = $("rail-update-status");
  message.hidden = !$("headlines").hidden || !$("priority-signals").hidden;
  message.textContent = "No current coverage to show.";
}

function renderSignals(allSignals) {
  const articles = withoutMuted(allSignals, readMutes(window.localStorage)).shown;
  $("signals-content").replaceChildren(...articles.slice(0, 6).map((article) => {
    const item = node("article", "priority-signal");
    const open = node("button", "", article.title);
    open.type = "button";
    open.dir = "auto";
    open.addEventListener("click", () => openDossier(article, open));
    item.append(node("span", "signal-type", article.signal_reason), open,
      node("p", "muted", `${article.publisher} · ${relativeTime(article.published_at, article.publication_date_precision)}`));
    return item;
  }));
  $("priority-signals").hidden = !articles.length;
}

let signalsRequest;
async function loadSignals() {
  const rail = $("priority-signals");
  try {
    // One request per page, however many callers ask for the rail.
    signalsRequest ??= request("/api/signals", { credentials: "omit" }).finally(() => { signalsRequest = null; });
    const data = await signalsRequest;
    if (rail.isConnected) renderSignals(data.articles || []);
  } catch {
    // Headlines can still render if signals are unavailable.
  } finally {
    if (rail.isConnected) updateRailStatus();
  }
}

function renderCuriosity() {
  const container = $("curiosity-cards");
  const ids = state.mail?.curiosity_ids || [];
  renderCuriosityCards(container, state.curiosityCards, {
    pinnedIds: [...state.pins.keys()],
    scheduledIds: ids,
    verified: Boolean(state.mail?.verified),
    scheduledEnabled: Boolean(state.mail?.scheduled_enabled),
    visibleCount: state.curiosityVisibleCount,
    filter: state.curiosityFilter,
    // The server filters the collection; facets keep the counts for the whole collection.
    prefiltered: Boolean(state.curiosityFacets),
    facets: state.curiosityFacets,
    total: Math.min(state.curiosityTotal, state.curiosityCards.length),
    onFilter: async (filter) => {
      const companyChanged = filter.company !== state.curiosityFilter.company;
      const themeChanged = (filter.theme || "all") !== (state.curiosityFilter.theme || "all");
      state.curiosityFilter = filter;
      state.curiosityVisibleCount = 4;
      try {
        await fetchCuriosity();
      } catch {
        status("curiosity-status", "Curiosity Cards could not load for that filter. Try again.", true);
      }
      renderCuriosity();
      container.querySelector(themeChanged ? "[data-curiosity-theme]" : companyChanged
        ? "[data-curiosity-company]" : `[data-curiosity-origin="${filter.origin}"]`)?.focus();
    },
    onPin: (article) => {
      const wasPinned = state.pins.has(String(article.id));
      togglePin(article);
      if (!wasPinned && state.pins.has(String(article.id))) openBuilder("build", container);
      renderCuriosity();
    },
    onToggleScheduled: (article, selected) => {
      if (!state.mail?.verified) {
        state.curiosityPendingScheduledId = article.id;
        void beginCuriosityVerification(article);
        return;
      }
      void setCuriosityScheduled(article, !selected);
    },
    onShowMore: () => {
      state.curiosityVisibleCount += 4;
      renderCuriosity();
    },
  });
  $("curiosity-schedule-note").textContent = !state.mail?.verified
    ? "Verify an inbox to save cards for a scheduled brief. Source links always open with the publisher."
    : state.mail.scheduled_enabled
      ? "Selected cards will be included in your scheduled brief alongside the original links."
      : "Selections are saved privately. Enable scheduled delivery when you send a brief to receive them.";
  $("curiosity-check-scheduled").hidden = Boolean(state.mail?.verified) || !state.curiosityCards.length;
}

// The homepage shelf shows a few cards at a time, so one server page of the current filter is enough.
const CURIOSITY_SHELF_PAGE = 48;
let curiosityRequest = 0;

async function fetchCuriosity() {
  const ticket = ++curiosityRequest;
  const payload = await request(`/api/curiosity/cards?${curiosityCardsQuery(state.curiosityFilter, { limit: CURIOSITY_SHELF_PAGE })}`, { credentials: "omit" });
  if (ticket !== curiosityRequest) return;  // A newer filter change won.
  state.curiosityCards = Array.isArray(payload.cards) ? payload.cards : [];
  state.curiosityFacets = payload.facets || null;
  state.curiosityTotal = Number(payload.total) || state.curiosityCards.length;
}

async function loadCuriosity() {
  const container = $("curiosity-cards");
  bindCardTracking(container, "home");
  container.setAttribute("aria-busy", "true");
  try {
    await fetchCuriosity();
  } catch {
    status("curiosity-status", "Curiosity Cards could not load. Try refreshing the page.", true);
  } finally {
    container.setAttribute("aria-busy", "false");
    renderCuriosity();
  }
}

$("curiosity-check-scheduled").addEventListener("click", async (event) => {
  const button = event.currentTarget;
  button.disabled = true;
  try {
    state.mail = await request("/api/mail/config");
    renderCuriosity();
    status("curiosity-status", state.mail.verified
      ? "Your scheduled picks are marked on the cards."
      : "Choose a card to verify your inbox and include it in your brief.");
    if (button.hidden) $("curiosity-spotlight").focus({ preventScroll: true });
  } catch {
    status("curiosity-status", "Could not check your scheduled picks. Try again.", true);
  } finally {
    button.disabled = false;
  }
});

async function setCuriosityScheduled(article, selected) {
  const before = [...(state.mail?.curiosity_ids || [])];
  const next = new Set(before);
  selected ? next.add(article.id) : next.delete(article.id);
  if (next.size > Number(state.mail?.curiosity_selection_limit || 5)) {
    status("curiosity-status", "Choose up to five cards for your scheduled brief.", true);
    return false;
  }
  state.mail.curiosity_ids = [...next];
  renderCuriosity();
  try {
    const result = await request("/api/mail/curiosity", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ article_ids: state.mail.curiosity_ids }),
    });
    state.mail.curiosity_ids = result.curiosity_ids || [];
    status("curiosity-status", selected ? "Saved for your scheduled brief." : "Removed from your scheduled brief.");
    return true;
  } catch (error) {
    state.mail.curiosity_ids = before;
    status("curiosity-status", error.message, true);
    return false;
  } finally {
    renderCuriosity();
  }
}

async function beginCuriosityVerification(article) {
  if (state.pending || $("mail-dialog").open) return;
  mailOpener = document.activeElement;
  state.pending = { kind: "curiosity", statusId: "curiosity-status", email: "", cardId: article.id };
  try {
    state.mail = await request("/api/mail/config");
    renderCuriosity();
    if (!state.mail.enabled) throw new Error("Inbox verification is currently unavailable.");
    if (state.mail.verified) {
      await setCuriosityScheduled(article, true);
      state.pending = null;
      state.curiosityPendingScheduledId = "";
      return;
    }
    mailStep("request-code");
    $("mail-address").value = "";
    status("mail-status", "");
    $("mail-dialog").showModal();
    $("mail-address").focus();
  } catch (error) {
    state.pending = null;
    state.curiosityPendingScheduledId = "";
    status("curiosity-status", error.message, true);
    renderCuriosity();
  }
}
function readingFilters() {
  return {
    source: state.source,
    window: windows[state.hours],
    q: $("search").value.trim(),
    topic: state.topic,
    region: $("region").value,
    publisher: state.publisher,
    kind: $("kind").value,
    coverage: $("coverage").value,
    language: $("language").value === DEFAULT_LANGUAGE ? "" : $("language").value || "all",
    subject: $("subject").value,
    sort: $("sort").value === defaultSort(state.searching) ? "" : $("sort").value,
  };
}

function syncURL() {
  reflectSearchLinks();
  $("archive-search").hidden = !$("search").value.trim() || state.hours === 0 || state.view === "saved";
  const url = new URL(location.href);
  for (const [key, value] of Object.entries(readingFilters())) {
    if (key === "language" && value) url.searchParams.set(key, value);
    else if (!value || value === "all") url.searchParams.delete(key);
    else url.searchParams.set(key, value);
  }
  if (implicitHome && ["briefing", "catchup"].includes(state.view)) {
    url.searchParams.delete("window");
    url.searchParams.delete("view");
  } else {
    const { anchor, params } = workspaceFragment(url);
    const defaultWindow = state.hours === (state.view === "for-you" ? 168 : 24);
    const hasFilters = [...url.searchParams.keys()].some(key => !["view", "window"].includes(key));
    if (defaultWindow && !hasFilters) {
      url.searchParams.delete("view");
      url.searchParams.delete("window");
      params.set("view", state.view);
      setWorkspaceFragment(url, anchor || "reading-room", params);
    } else {
      url.searchParams.set("view", state.view);
      params.delete("view");
      setWorkspaceFragment(url, anchor, params);
    }
  }
  history.replaceState(null, "", url);
  reflectWorkspace();
  $("clear-search").hidden = !$("search").value;
  const currentQuery = $("search").value.trim().toLowerCase();
  for (const chip of $("trending-chips")?.children || []) {
    chip.setAttribute("aria-pressed", String(currentQuery && chip.dataset.query?.toLowerCase() === currentQuery));
  }
  const count = Number(state.source !== "all") + Number(Boolean(state.publisher)) +
    Number($("kind").value !== "all") + Number(Boolean($("coverage").value)) + Number($("language").value !== DEFAULT_LANGUAGE) + Number(Boolean($("subject").value));
  $("filter-count").hidden = !count;
  $("filter-count").textContent = count;
  $("filter-high-signal").setAttribute("aria-pressed", String($("coverage").value === "reporting"));
  $("filter-articles").setAttribute("aria-pressed", String($("coverage").value === "article"));
  $("filter-releases").setAttribute("aria-pressed", String($("coverage").value === "release"));
  const baseHours = state.view === "for-you" ? 168 : 24;
  $("reset-filters").hidden = editions.includes(state.view) ||
    (!count && !$("region").value && state.topic === "all" && state.hours === baseHours && !state.searching && $("sort").value === "latest");
  renderActiveFilters();
}

function renderActiveFilters() {
  const filters = $("active-filters");
  const selectLabel = (id) => $(id).selectedOptions[0]?.textContent;
  const publisher = state.sources.find((source) => source.id === state.publisher)?.label || state.publisher;
  const group = state.sources.find((source) => source.id === state.source)?.label ||
    ({ openai: "OpenAI", anthropic: "Anthropic", youtube: "YouTube", medium: "Medium", dev: "DEV Community" })[state.source] || state.source;
  const active = [
    [state.source !== "all" && group, () => { state.source = "all"; }],
    [state.publisher && publisher, () => { state.publisher = $("publisher").value = ""; }],
    [$("kind").value !== "all" && selectLabel("kind"), () => { $("kind").value = "all"; }],
    [$("coverage").value && selectLabel("coverage"), () => { $("coverage").value = ""; }],
    [$("language").value !== DEFAULT_LANGUAGE && selectLabel("language"), () => { $("language").value = DEFAULT_LANGUAGE; }],
    [$("subject").value && selectLabel("subject"), () => { $("subject").value = ""; }],
  ].filter(([label]) => label);
  filters.replaceChildren();
  filters.hidden = !active.length;
  for (const [label, reset] of active) {
    const button = node("button", "topic-chip", `${label} ×`);
    button.type = "button";
    button.setAttribute("aria-label", `Remove ${label} filter`);
    button.addEventListener("click", () => {
      reset();
      $("filter-toggle").focus();
      loadNews();
    });
    filters.append(button);
  }
}
function restoreURL() {
  const params = new URLSearchParams(location.search);
  const fragment = workspaceFragment().params;
  const fragmentView = fragment.get("view");
  if (!params.has("view") && views.includes(fragmentView)) params.set("view", fragmentView);
  for (const key of ["brief-list", "brief-card"])
    if (fragment.has(key)) params.set(key, fragment.get(key));
  state.source = params.get("source") || "all";
  state.publisher = params.get("publisher") || "";
  $("publisher").value = state.publisher;
  // A shared link with a source filter needs the directory for its labels; others never download it.
  if (state.publisher || state.source !== "all") void ensureSourceCatalog().catch(() => {});
  const windowValue = params.get("window");
  const selectedWindow = windowValue === "all" ? "0" :
    Object.keys(windows).find((hours) => windows[hours] === windowValue || hours === windowValue);
  state.hours = selectedWindow === undefined ? (params.get("view") === "for-you" ? 168 : 24) : Number(selectedWindow);
  state.topic = Object.hasOwn(state.topics, params.get("topic")) ? params.get("topic") : "all";
  $("search").value = (params.get("q") || "").slice(0, 150);
  state.searching = Boolean($("search").value.trim());
  $("region").value = params.get("region") || "";
  $("kind").value = params.get("kind") || "all";
  $("coverage").value = params.get("coverage") || "";
  const language = params.get("language");
  $("language").value = language === "all" ? "" : language || DEFAULT_LANGUAGE;
  $("subject").value = params.get("subject") || "";
  if ($("kind").selectedIndex === -1) $("kind").value = "all";
  if ($("coverage").selectedIndex === -1) $("coverage").value = "";
  if ($("language").selectedIndex === -1) $("language").value = DEFAULT_LANGUAGE;
  $("sort").value = params.get("sort") || defaultSort(state.searching);
  if ($("sort").selectedIndex === -1) $("sort").value = defaultSort(state.searching);
  if ($("region").selectedIndex === -1) $("region").value = "";
  $("clear-search").hidden = !$("search").value;
  state.view = entryView(params, lastCatchup || readingVisit.previousVisit);
  updateViewControls();
  reflectWorkspace();
}

function updateViewControls() {
  for (const peer of views)
    $(`view-${peer}`).setAttribute("aria-pressed", String(peer === state.view));
  $("feed-controls").hidden = editions.includes(state.view);
  $("sort").hidden = state.view !== "feed";
  $("refresh").hidden = editions.includes(state.view);
  $("personalization").hidden = state.view !== "for-you";
  $("briefing-intro").hidden = state.view !== "briefing";
  $("home-catchup").hidden = state.view !== "catchup";
  $("stories").hidden = state.view === "catchup";
  $("news-status").hidden = state.view === "catchup";
  $("source-health-button").parentElement.hidden = state.view === "catchup";
  $("story-results-line").hidden = state.view === "catchup";
  $("daily-delivery-slot").hidden = state.view !== "briefing";
  $("brief-research").hidden = state.view !== "briefing" || !$("brief-research-list").children.length;
  if (state.view !== "briefing") state.stopBrief?.();
  document.querySelector(".reading-stream-actions").hidden = state.view === "catchup";
}

function reflectWorkspace() {
  const isCatchup = state.view === "catchup";
  const labels = { feed: "All stories", briefing: "Today", catchup: "Catch up", "for-you": "For you", saved: "Saved stories" };
  $("reading-title").textContent = labels[state.view];
  $("feed-controls").hidden = $("refresh").hidden = !archiveViews.includes(state.view);
  $("sort").hidden = state.view !== "feed";
  $("personalization").hidden = state.view !== "for-you";
  $("briefing-intro").hidden = state.view !== "briefing";
  $("saved-library").hidden = state.view !== "saved";
  $("video-picks").hidden = state.view !== "feed" || $("kind").value !== "video" || state.searching;
  $("story-results-line").hidden = $("stories").hidden = $("story-keyboard-hints").hidden = isCatchup;
  $("read-action-notice").hidden = state.view === "saved" || isCatchup || !readBatch.size;
  if (isCatchup) $("show-more").hidden = true;
  for (const button of document.querySelectorAll("[data-workspace-view]")) {
    if (button.dataset.workspaceView === state.view) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  }
  for (const button of $("sidebar-topics").children)
    button.setAttribute("aria-pressed", String(state.view === "feed" && state.topic === button.dataset.topic));
}

function renderWorkspaceTopics() {
  $("sidebar-topics").replaceChildren(...Object.entries(state.topics).filter(([id]) => id !== "video").map(([id, label]) => {
    const button = node("button", "", label);
    button.type = "button";
    button.dataset.topic = id;
    button.addEventListener("click", () => {
      state.topic = id;
      if (state.view !== "feed") $("view-feed").click();
      else chooseTopic(id);
      closeWorkspaceMenu();
      $("reading-title").focus({ preventScroll: true });
      $("reading-title").scrollIntoView({ block: "start" });
    });
    return button;
  }));
  reflectWorkspace();
}

function closeWorkspaceMenu() {
  document.body.classList.remove("workspace-menu-open");
  $("workspace-menu").setAttribute("aria-expanded", "false");
}

$("workspace-menu").addEventListener("click", () => {
  const open = !document.body.classList.contains("workspace-menu-open");
  document.body.classList.toggle("workspace-menu-open", open);
  $("workspace-menu").setAttribute("aria-expanded", String(open));
});
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && document.body.classList.contains("workspace-menu-open")) {
    closeWorkspaceMenu();
    $("workspace-menu").focus();
  }
});
for (const button of document.querySelectorAll("[data-workspace-view]")) {
  button.addEventListener("click", () => {
    $(`view-${button.dataset.workspaceView}`).click();
    closeWorkspaceMenu();
    $("reading-title").focus({ preventScroll: true });
  });
}
function openHomeEdition(view) {
  const target = new URL(location.href);
  setWorkspaceFragment(target, "reading-room", workspaceFragment(target).params);
  history.replaceState(history.state, "", target);
  if (state.view === view) syncURL();
  else $(`view-${view}`).click();
  $("reading-title").focus({ preventScroll: true });
  $("reading-room").scrollIntoView({ block: "start" });
}
function reflectEditionInterests() {
  const topics = preferences.followedTopics();
  $("edition-followed").hidden = topics.length === 0;
  for (const button of $("edition-interest-options").children)
    button.setAttribute("aria-pressed", String(topics.includes(button.dataset.topic)));
}

const editionStart = $("edition-start");
if (lastCatchup || readingVisit.previousVisit) {
  editionStart.textContent = "What changed since your last visit?";
  editionStart.href = "/#reading-room?view=catchup";
  editionStart.dataset.editionView = "catchup";
}
for (const link of document.querySelectorAll("[data-edition-view]")) {
  link.addEventListener("click", (event) => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    openHomeEdition(link.dataset.editionView);
  });
}
for (const topic of ["ai", "software", "security", "startups", "chips", "research"]) {
  const label = state.topics[topic];
  const button = node("button", "button secondary edition-topic", label);
  button.type = "button";
  button.dataset.topic = topic;
  button.addEventListener("click", () => {
    preferences.toggleTopic(topic, label);
    $("edition-interest-status").textContent = $("personalization").querySelector("[role=status]").textContent;
  });
  $("edition-interest-options").append(button);
}
reflectEditionInterests();
$("home-catchup-browse").addEventListener("click", () => openHomeEdition("feed"));
$("daily-delivery-slot").append($("daily-delivery"));
if (revealDailyDelivery) $("daily-delivery").open = true;
$("briefing-email").addEventListener("click", () => {
  $("daily-delivery").open = true;
  $("hero-email").focus();
});
$("sidebar-save-view").addEventListener("click", () => {
  if (editions.includes(state.view)) $("view-feed").click();
  closeWorkspaceMenu();
  $("saved-views").open = true;
  $("saved-view-name").focus();
});

function chooseTopic(topic) {
  state.topic = topic;
  reflectFilters();
  loadNews();
}

function renderCoverageControls(data = {}) {
  if (data.topics) state.topics = topicOptions(data.topics);
  if (data.regions) state.regions = regionOptions(data.regions);
  if (data.coverage_types) state.coverageTypes = data.coverage_types;
  if (data.languages) state.languages = data.languages;
  fillOptions($("subject"), data.subjects || subjectLabels, "All subjects");
  fillOptions($("digest-subject"), data.subjects || subjectLabels, "All subjects");
  preferences.update(data.topics ? data : { topics: state.topics, subjects: subjectLabels });
  state.facets = data.facets || {};
  const counts = state.facets.topics;
  const topics = { all: "All topics", ...state.topics };
  for (const button of [...$("topics").children]) {
    if (!Object.hasOwn(topics, button.dataset.topic)) button.remove();
  }
  for (const [id, label] of Object.entries(topics)) {
    let button = $("topics").querySelector(`[data-topic="${CSS.escape(id)}"]`);
    if (!button) {
      button = node("button", "topic-chip");
      button.type = "button";
      button.dataset.topic = id;
      button.addEventListener("click", () => chooseTopic(id));
      $("topics").append(button);
    }
    const count = counts?.[id];
    button.setAttribute("aria-label", optionLabel(label, count));
    button.replaceChildren(document.createTextNode(label));
    if (Number.isInteger(count)) {
      const total = node("span", "topic-result-count", count.toLocaleString());
      total.setAttribute("aria-hidden", "true");
      button.append(total);
    }
  }
  fillOptions($("topic-mobile"), state.topics, "All topics", counts, state.topic);
  fillOptions($("region"), state.regions, "All regions", state.facets.regions);
  fillOptions($("language"), state.languages, "All languages", state.facets.languages);
  fillOptions($("digest-language"), state.languages, "All languages", undefined,
    state.digestLanguageReady ? $("digest-language").value : DEFAULT_LANGUAGE);
  state.digestLanguageReady = true;
  fillOptions($("coverage"), state.coverageTypes, "All source types");
  fillOptions($("digest-coverage"), state.coverageTypes, "All source types");
  fillOptions($("digest-topic"), state.topics, "All topics");
  fillOptions($("digest-region"), state.regions, "All regions");
  reflectTopic();
}
function renderSourceFilters() {
  const names = {
    all: "All sources",
    openai: "OpenAI",
    anthropic: "Anthropic",
    youtube: "YouTube",
    medium: "Medium",
    dev: "DEV Community",
  };
  for (const [id, label] of Object.entries(names)) {
    const count = state.counts[id] ?? (Object.hasOwn(state.counts, "all") ? 0 : null);
    let button = $("source-filters").querySelector(`[data-source="${id}"]`);
    if (!button) {
      button = node("button", "topic-chip");
      button.dataset.source = id;
      button.type = "button";
      button.addEventListener("click", () => {
        state.source = id;
        renderSourceFilters();
        loadNews();
      });
      $("source-filters").append(button);
    }
    button.textContent = `${label}${Number.isInteger(count) ? ` (${count})` : ""}`;
    button.setAttribute("aria-pressed", String(state.source === id));
  }
}
function savedSearchText(text) {
  return text.toLocaleLowerCase().normalize("NFD").replace(/\p{M}/gu, "");
}

function visibleStories() {
  if (state.view === "catchup") return [];
  if (state.view === "saved") {
    const terms = savedSearchText($("saved-search").value).trim().split(/\s+/).filter(Boolean);
    const reading = $("saved-read-filter").value;
    return [...saved.values()].reverse().filter((article) => {
      if (reading !== "all" && readStories.has(String(article.id)) !== (reading === "read")) return false;
      const searchable = [article.title, article.publisher, article.sourceName, article.author, article.topic_label,
        state.topics[article.topic || article.category]].filter(Boolean).join(" ");
      const normalized = savedSearchText(searchable);
      return terms.every(term => normalized.includes(term));
    });
  }
  if (state.view === "briefing") return state.briefing;
  if (state.view === "for-you") return state.recommendations;
  return state.articles;
}

function clearSavedSearch() {
  $("saved-search").value = "";
  $("saved-search-clear").hidden = true;
  $("saved-search").focus({ preventScroll: true });
  renderStories();
}

$("saved-search").addEventListener("input", () => {
  $("saved-search-clear").hidden = !$("saved-search").value;
  if (state.view === "saved") renderStories();
});
$("saved-search-clear").addEventListener("click", clearSavedSearch);
$("saved-read-filter").addEventListener("change", renderStories);

function renderStories() {
  if (state.view === "catchup") return;
  $("outage-links").hidden = state.topic !== "outages";
  const container = $("stories");
  container.replaceChildren();
  newStoryGlow?.disconnect();
  if (state.view === "catchup") {
    for (const id of ["show-more", "hide-read", "mark-all-read", "export-saved-md", "pin-all-saved"]) $(id).hidden = true;
    return;
  }
  const isSaved = state.view === "saved";
  const isForYou = state.view === "for-you";
  const isBriefing = state.view === "briefing";
  $("export-saved-md").hidden = !isSaved || !saved.size;
  $("pin-all-saved").hidden = !isSaved || !saved.size;
  const unfiltered = visibleStories();
  const mutes = readMutes(window.localStorage);
  const { shown: allArticles, hidden: hiddenByMutes } = isSaved ? { shown: unfiltered, hidden: 0 } : withoutMuted(unfiltered, mutes);
  renderMuteSummary(hiddenByMutes, mutes);
  if (isBriefing) renderBriefingProgress();
  const hideRead = $("hide-read").getAttribute("aria-pressed") === "true" && !isSaved;
  const articles = hideRead ? allArticles.filter(article => !readStories.has(String(article.id))) : allArticles;
  $("hide-read").hidden = isSaved;
  $("filter-high-signal").hidden = state.view !== "feed";
  $("filter-articles").hidden = state.view !== "feed";
  $("filter-releases").hidden = state.view !== "feed";
  $("mark-all-read").hidden = isSaved || !articles.some(article => !readStories.has(String(article.id)));
  if (!articles.length) {
    const empty = node("div", "empty reading-empty");
    const query = $("search").value.trim();
    empty.append(node("strong", "", hideRead && allArticles.length ? "You’re up to date with this selection" :
      isSaved ? (saved.size ? "No saved stories match" : "No saved stories yet") : isBriefing ? "Your briefing is waiting for recent coverage" :
        (isForYou ? "No stories in your personalized feed" : "No matching stories")));
    if (hideRead && allArticles.length) {
      const showRead = node("button", "button secondary", "Show read stories");
      showRead.type = "button";
      showRead.addEventListener("click", () => $("hide-read").click());
      empty.append(showRead);
    }
    empty.append(node("p", "", hideRead && allArticles.length ? "Show read stories to revisit this selection." :
      isBriefing ? "Browse all stories to explore other time windows and source types." :
      isSaved ? (saved.size ? "Clear the search and reading status to see your full list." : "Use Save on an article to keep it in your reading list.") :
      isForYou ? "Try a different search or widen your filters. For You also skips stories you have already opened." :
      query ? `Try a different search for “${query}”, or widen the time window.` :
        "Try a longer time window or a different topic, publisher region, or source."));
    const nextWindow = state.hours ? Object.keys(windows).map(Number).find((hours) => hours > state.hours) ?? 0 : undefined;
    if (isSaved && saved.size) {
      const reset = node("button", "button secondary", "Show all saved");
      reset.type = "button";
      reset.addEventListener("click", () => {
        $("saved-read-filter").value = "all";
        clearSavedSearch();
      });
      empty.append(reset);
    } else if (isSaved || isBriefing || (isForYou && nextWindow === undefined)) {
      const browse = node("button", "button secondary", "Browse latest stories");
      browse.type = "button";
      browse.addEventListener("click", () => {
        $("view-feed").focus();
        $("view-feed").click();
      });
      empty.append(browse);
    } else if (nextWindow !== undefined) {
      const expand = node("button", "button secondary", nextWindow ? `Search the last ${windows[nextWindow]}` : "Search the archive");
      expand.type = "button";
      expand.addEventListener("click", () => {
        const windowButton = $("window-controls").querySelector(`[data-hours="${nextWindow}"]`);
        windowButton.focus();
        windowButton.click();
      });
      empty.append(expand);
    }
    container.append(empty);
  }
  for (const article of articles) {
    const isRead = readStories.has(String(article.id));
    const card = node(
      "article",
      `story${state.pins.has(String(article.id)) ? " pinned" : ""}${isRead ? " is-read" : " is-unread"}`,
    );
    card.dataset.storyCardId = String(article.id);
    // The docking Signal Orb follows the region of the story being read.
    const storyRegion = article.region_id || regionId(article);
    if (storyRegion && storyRegion !== "Global") card.dataset.region = storyRegion;
    if (article.publisher) card.dataset.publisher = String(article.publisher).slice(0, 80);
    const main = node("div", "story-main");
    const top = node("div", "story-top");
    if (!isRead) {
      const dot = node("span", "unread-dot");
      dot.title = "Unread story";
      dot.setAttribute("aria-hidden", "true");
      top.append(dot);
    }
    const timestamp = article.publishedAt || article.published_at;
    const sinceVisit = Date.parse(readingVisit.previousVisit || "");
    const isNew = !isSaved && Number.isFinite(sinceVisit) && Date.parse(timestamp) > sinceVisit;
    if (isNew) {
      card.classList.add("story-new");
      if (!glowedStories.has(String(article.id))) newStoryGlow?.observe(card);
    }
    const topic = article.category || article.topic;
    const date = node("time", "", relativeTime(timestamp, article.publication_date_precision));
    date.title = article.publication_date_precision ? date.textContent : readableTime(timestamp);
    if (timestamp) date.dateTime = timestamp;
    const storySummary = article.cleanSummary || article.description || article.summary;
    const titleDirection = article.language === "ar" ? "rtl" : "auto";
    const excerptDirection = article.has_excerpt && article.summary_basis !== "ai_feed_summary" ? titleDirection : "auto";
    const whyItMatters = deriveWhyItMatters(article);
    const wordCount = (article.title + " " + (storySummary || "")).split(/\s+/).length;
    const readingTime = article.readingTimeMinutes || Math.max(1, Math.ceil(wordCount / 65));

    const badges = node("div", "story-meta-badges");
    if (isNew) {
      const tag = node("span", "story-new-tag", "New");
      tag.title = "Published since your last visit";
      badges.append(tag);
    }
    if (article.news_signals?.length) badges.append(node("span", "news-signal", article.news_signals[0].label));
    if (state.view === "for-you" && article.recommendation_reasons?.length) {
      badges.append(node("span", "for-you-badge", article.recommendation_reasons[0]));
    }
    badges.append(
      node(
        "span",
        `source-badge ${Object.hasOwn(state.topics, topic) ? topic : ""}`,
        state.topics[topic] || article.topic_label || "Technology",
      ),
      node("span", "meta-pill region-pill", publisherRegion(article)),
      node("span", "meta-pill read-time-pill", article.duration_seconds ? `${Math.max(1, Math.round(article.duration_seconds / 60))} min` :
        article.reading_access?.mode === "full_text" ? "Full article · permitted" :
        article.reading_time_basis === "publisher" ? `${readingTime} min read · excerpt` : article.has_excerpt ? "Excerpt" : "Headline & link"),
    );
    top.append(badges, date);
    if (article.coverage_count > 1) {
      const coverage = node("button", "coverage-count", `${article.coverage_count} ${article.coverage_count === 1 ? "publisher" : "publishers"}`);
      coverage.type = "button";
      coverage.title = [firstReportedText(article.coverage_summary), (article.coverage_publishers || []).join(" · ")].filter(Boolean).join("\n");
      coverage.addEventListener("click", () => openDossier(article, coverage));
      badges.append(coverage);
    }
    const heading = node("h3");
    heading.dir = titleDirection;
    if (article.language) heading.lang = article.language;
    const storyLink = node("a", "", article.title);
    storyLink.href = `/?article=${encodeURIComponent(article.id)}#reading-room`;
    storyLink.addEventListener("click", (event) => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      openDossier(article, storyLink);
    });
    heading.append(storyLink);
    const bottom = node("div", "story-bottom");
    const publisher = article.sourceName || article.publisher || "Original source";
    const sourceMark = node("span", "source-mark", publisher.replace(/^The\s+/i, "").slice(0, 1).toUpperCase());
    sourceMark.setAttribute("aria-hidden", "true");
    const attribution = node("div", "story-attribution");
    const sourceType = article.kind === "video" ? "Creator video" : article.kind === "podcast" ? "Podcast episode" : article.content_format === "newsletter" ? "Newsletter article" :
      state.coverageTypes[article.coverage] || coverageLabels[article.coverage];
    attribution.append(
      node("strong", "", publisher),
      node("span", "", [article.author, sourceType, publisherRegion(article), originalLanguage(article.language)].filter(Boolean).join(" · ")),
    );
    const byline = node("div", "story-byline");
    byline.append(sourceMark, attribution);
    bottom.append(byline);
    const pin = node(
      "button",
      "pin-button",
      state.pins.has(String(article.id)) ? "Pinned" : "Pin",
    );
    pin.type = "button";
    pin.dataset.pinId = String(article.id);
    pin.setAttribute(
      "aria-pressed",
      String(state.pins.has(String(article.id))),
    );
    pin.setAttribute(
      "aria-label",
      `${state.pins.has(String(article.id)) ? "Unpin" : "Pin"} ${article.title}`,
    );
    pin.addEventListener("click", () => togglePin(article));
    const isBookmarked = saved.has(String(article.id));
    const save = node("button", "pin-button save-button", isBookmarked ? "Saved" : "Save");
    save.type = "button";
    save.dataset.storyId = String(article.id);
    save.setAttribute("aria-pressed", String(isBookmarked));
    save.setAttribute("aria-label", `${isBookmarked ? "Remove saved story" : "Save story"}: ${article.title}`);
    save.title = isBookmarked ? "Remove from saved stories" : "Save in this browser";
    save.addEventListener("click", () => toggleSaved(article));
    pin.title = "Add this story to your email (up to 10)";

    const dossierBtn = node("button", "card-dossier-btn", "Details");
    dossierBtn.type = "button";
    dossierBtn.setAttribute("aria-label", `Details: ${article.title}`);
    dossierBtn.setAttribute("aria-haspopup", "dialog");
    dossierBtn.addEventListener("click", () => openDossier(article, dossierBtn));

    const actions = node("div", "story-actions");
    const original = externalLink(article.original_url || article.url, "Original ↗");
    original.className = "card-original-link";
    actions.append(original);
    actions.append(dossierBtn, save, pin);
    if (!isSaved) {
      const hide = node("button", "pin-button mute-button", "Hide…");
      hide.type = "button";
      hide.setAttribute("aria-label", `Hide stories like: ${article.title}`);
      hide.setAttribute("aria-haspopup", "dialog");
      hide.addEventListener("click", () => openMuteDialog(article, hide));
      actions.append(hide);
    }
    if (isForYou) {
      const more = node("button", "pin-button", "More like this");
      const mute = node("button", "pin-button", "Mute topic");
      more.type = mute.type = "button";
      more.setAttribute("aria-label", `More like this: ${article.title}`);
      mute.setAttribute("aria-label", `Mute topic: ${article.topic_label || article.topic}`);
      more.addEventListener("click", () => changeRecommendationFeedback("liked_ids", String(article.id), "We’ll show more stories on related subjects."));
      mute.addEventListener("click", () => changeRecommendationFeedback("muted_topics", article.topic, "Topic muted in For You."));
      actions.append(more, mute);
    }
    bottom.append(actions);
    main.append(top, heading);
    card.append(main);
    if (whyItMatters) {
      const perspectiveWrap = node("div", "story-perspectives");
      const tabGroup = node("div", "perspective-tabs");
      const tabSummary = node("button", "perspective-tab active", "Summary");
      tabSummary.type = "button";
      tabSummary.setAttribute("aria-pressed", "true");
      const tabWhy = node("button", "perspective-tab", "Why It Matters");
      tabWhy.type = "button";
      tabWhy.setAttribute("aria-pressed", "false");
      tabGroup.setAttribute("role", "group");
      tabGroup.setAttribute("aria-label", "Story perspective");
      tabGroup.append(tabSummary, tabWhy);

      const paragraph = node("p", "story-summary", storySummary || "Read original source for coverage details.");
      paragraph.dir = excerptDirection;
      if (article.language && article.has_excerpt) paragraph.lang = article.language;

      const why = node("div", "why-matters-box");
      why.hidden = true;
      why.textContent = whyItMatters;

      tabSummary.addEventListener("click", () => {
        tabSummary.classList.add("active");
        tabWhy.classList.remove("active");
        tabSummary.setAttribute("aria-pressed", "true");
        tabWhy.setAttribute("aria-pressed", "false");
        paragraph.hidden = false;
        why.hidden = true;
      });
      tabWhy.addEventListener("click", () => {
        tabWhy.classList.add("active");
        tabSummary.classList.remove("active");
        tabWhy.setAttribute("aria-pressed", "true");
        tabSummary.setAttribute("aria-pressed", "false");
        paragraph.hidden = true;
        why.hidden = false;
      });

      perspectiveWrap.append(tabGroup, paragraph, why);
      main.append(perspectiveWrap);
    } else if (storySummary) {
      const paragraph = node("p", "story-summary", storySummary);
      paragraph.dir = excerptDirection;
      if (article.language && article.has_excerpt) paragraph.lang = article.language;
      main.append(paragraph);
    }
    if (isBriefing) {
      const lines = whyLines(article.why);
      if (lines.length) {
        const box = node("dl", "brief-why");
        box.setAttribute("aria-label", "Why it matters");
        box.title = article.why.basis || "";
        for (const { label, text } of lines) box.append(node("dt", "", label), node("dd", "", text));
        main.append(node("p", "brief-why-heading", "Why it matters"), box);
      }
    }
    const coverageLine = coverageSummaryNode(article.coverage_summary);
    if (coverageLine) {
      if (/^[a-f0-9]{32}$/.test(article.development_id || "")) {
        const compare = node("a", "coverage-summary-link", "See how it was covered");
        compare.href = `/development.html?id=${article.development_id}`;
        coverageLine.append(" ", compare);
      }
      main.append(coverageLine);
    }
    if (permittedImage(article.thumbnail_url)) {
      const image = node("img", "story-thumbnail");
      image.alt = "";
      image.width = 320;
      image.height = 180;
      image.loading = "lazy";
      image.decoding = "async";
      image.referrerPolicy = "no-referrer";
      image.addEventListener("error", () => image.remove(), { once: true });
      image.src = article.thumbnail_url;
      card.append(image);
    }
    card.append(bottom);
    container.append(card);
  }
  $("show-more").hidden = state.view !== "feed" || !state.cursor;
  $("brief-from-view").hidden = state.view !== "feed" || !state.articles.length || !(state.topic !== "all" ||
    $("region").value || $("language").value !== DEFAULT_LANGUAGE || $("coverage").value || $("subject").value || state.publisher || state.source !== "all" || state.hours !== 24 || state.searching);
  const context = [
    state.topics[state.topic],
    $("region").value && state.regions[$("region").value],
    $("language").value !== DEFAULT_LANGUAGE && state.languages[$("language").value],
  ].filter(Boolean);
  if (isBriefing) {
    $("briefing-context").textContent = briefContext(articles.length, state.briefPlan, { hideRead, hiddenByMutes });
  }
  status(
    "news-status",
    isBriefing ? "" :
    isSaved ? `${saved.size} ${saved.size === 1 ? "story" : "stories"} saved on this browser` :
      isForYou ? `${state.recommendations.length} recommendations from ${state.recommendationCandidates.toLocaleString()} matching candidates · ${state.hours ? `Last ${windows[state.hours]}` : "Archive"}` :
      [`${state.articles.length ? `${state.articles.length} of ` : ""}${state.total.toLocaleString()} ${state.total === 1 ? "story" : "stories"}`, ...context,
        hideRead ? `${allArticles.length - articles.length} read stories hidden on this page` : ""].filter(Boolean).join(" · "),
  );
}
function togglePin(article) {
  const id = String(article.id);
  if (state.pins.has(id)) state.pins.delete(id);
  else {
    if (state.pins.size === 10) {
      status("news-status", "You can pin up to 10 stories. Remove one to add another.", true);
      status(
        "pin-status",
        "You can pin up to 10 stories. Remove one to add another.",
        true,
      );
      return;
    }
    state.pins.set(id, article);
  }
  if (state.pins.size > Number($("article-count").value))
    $("article-count").value = state.pins.size <= 5 ? "5" : "10";
  status("pin-status", "");
  renderPins();
  const restorePinFocus = document.activeElement?.dataset.pinId === id;
  renderStories();
  status("story-action-status", state.pins.has(id) ? `Story pinned for your email. ${state.pins.size} of 10.` : `Story unpinned. ${state.pins.size} of 10 pinned.`);
  if (restorePinFocus) $("stories").querySelector(`[data-pin-id="${CSS.escape(id)}"]`)?.focus({ preventScroll: true });
}
function renderPins() {
  const count = state.pins.size;
  $("selected-count").textContent = `${count} / 10`;
  $("mobile-pin-count").textContent = `${count} pinned`;
  $("mobile-builder").hidden = !count;
  $("pinned-bar-count").textContent =
    `${count} of 10 ${count === 1 ? "story" : "stories"} pinned for your email`;
  $("pinned-bar").hidden = !count;
  $("clear-pins").hidden = !count;
  $("selected-stories").replaceChildren();
  if (!count)
    $("selected-stories").append(
      node("p", "small", "Pin stories in the Reading Room to include them here."),
    );
  for (const article of state.pins.values()) {
    const row = node("div", "selected-item");
    row.append(node("span", "", article.title));
    const remove = node("button", "", "×");
    remove.type = "button";
    remove.setAttribute("aria-label", `Remove ${article.title}`);
    remove.addEventListener("click", () => {
      togglePin(article);
      ($("selected-stories").querySelector("button") || $("article-count")).focus();
    });
    row.append(remove);
    $("selected-stories").append(row);
  }
}
for (const id of ["clear-pins", "pinned-clear"])
  $(id).addEventListener("click", () => {
    state.pins.clear();
    renderPins();
    renderStories();
    status("pin-status", "Pinned selection cleared.");
    if (id === "clear-pins") $("article-count").focus();
    else $("nav-builder").focus({ preventScroll: true });
  });
renderPins();
function renderTrackedSources(count) {
  $("source-health-label").textContent = count
    ? `${count.toLocaleString()} ${count === 1 ? "feed" : "feeds"} tracked`
    : "Browse sources";
}

function updateSourceCatalog(sources) {
  if (!sources?.length) return;
  state.sources = sources;
  const enabled = sources.filter((s) => s.enabled).sort((a, b) => a.label.localeCompare(b.label));
  renderTrackedSources(enabled.length);
  for (const id of ["publisher", "digest-sources"]) {
    const select = $(id);
    const value = id === "publisher" ? state.publisher : select.value;
    if (select.options.length === enabled.length + 1 && enabled.every((s, index) =>
      select.options[index + 1].value === s.id && select.options[index + 1].text === s.label)) continue;
    select.replaceChildren();
    const option = node(
      "option",
      "",
      id === "publisher" ? "All publisher feeds" : "All sources",
    );
    option.value = id === "publisher" ? "" : "all";
    select.append(option);
    for (const source of enabled) {
      const item = node("option", "", source.label);
      item.value = source.id;
      select.append(item);
    }
    select.value = value;
    if (!select.value) select.value = id === "publisher" ? "" : "all";
  }
  renderDigestSources();
}

let sourceCatalogRequest;
function ensureSourceCatalog() {
  if (state.sources.length) return Promise.resolve();
  if (!sourceCatalogRequest) {
    sourceCatalogRequest = request("/api/sources", { credentials: "omit" }).then((catalog) => {
      if (!state.sources.length) {
        renderCoverageControls(catalog);
        updateSourceCatalog(catalog.sources);
      }
    }).finally(() => { sourceCatalogRequest = null; });
  }
  return sourceCatalogRequest;
}

function renderDigestSources() {
  const selection = $("digest-source-selection");
  selection.hidden = state.digestSources.size === 0;
  selection.replaceChildren();
  for (const id of state.digestSources) {
    const label = state.sources.find((source) => source.id === id)?.label || id;
    const remove = node("button", "topic-chip", `${label} ×`);
    remove.type = "button";
    remove.setAttribute("aria-label", `Remove ${label} from brief sources`);
    remove.addEventListener("click", () => {
      state.digestSources.delete(id);
      renderDigestSources();
      $("digest-sources").focus();
    });
    selection.append(remove);
  }
  $("digest-sources").options[0].textContent = state.digestSources.size ? "Choose another source" : "All sources";
}
$("digest-sources").addEventListener("change", (event) => {
  if (event.target.value !== "all") state.digestSources.add(event.target.value);
  event.target.value = "all";
  renderDigestSources();
});
function renderEditionFreshness(freshness) {
  $("edition-freshness").textContent = editionFreshnessText(freshness);
}

function renderHealth(freshness, catalog = state.sources) {
  state.feedFreshness = freshness;
  renderEditionFreshness(freshness);
  state.healthSources = catalog.filter((source) => source.enabled &&
    (state.view === "briefing" || (state.source === "all" || state.source === source.source || state.source === source.id) &&
    (!state.publisher || state.publisher === source.id) &&
    (!$("region").value || $("region").value === regionId(source)) &&
    (!$("language").value || !source.language || $("language").value === source.language) &&
    ($("kind").value === "all" || $("kind").value === source.kind) &&
    (!$("coverage").value || $("coverage").value === source.coverage)));
  $("updated").textContent = freshness?.checked_at
    ? `Latest source check ${readableTime(freshness.checked_at)}`
    : "";
  $("updated").hidden = !$("updated").textContent;
  $("next-source-sweep").textContent = nextSweepText(freshness);
  $("next-source-sweep").hidden = !$("next-source-sweep").textContent;
  if (!$("source-popover").hidden) renderHealthList();
}

function renderHealthList() {
  $("source-health-list").className = "source-health-list";
  $("source-health-list").replaceChildren();
  for (const s of state.healthSources) {
    const row = node("div", "health-source");
    row.append(node("strong", "", s.label));
    $("source-health-list").append(row);
  }
}

function newsParams() {
  const params = new URLSearchParams({
    hours: String(state.hours),
    source: state.source,
    topic: state.topic,
    region: $("region").value,
    publisher: state.publisher,
    q: $("search").value.trim(),
    kind: $("kind").value,
    sort: $("sort").value,
    limit: "12",
  });
  if ($("coverage").value) params.set("coverage", $("coverage").value);
  params.set("language", $("language").value || "all");
  if ($("subject").value) params.set("subject", $("subject").value);
  return params;
}

async function checkForUpdates() {
  if (state.view !== "feed" || document.hidden || $("mail-dialog").open || state.updateCheck ||
      $("stories").getAttribute("aria-busy") === "true" || !state.feedKey) return;
  const params = newsParams();
  if (state.feedKey !== params.toString()) return;
  const controller = new AbortController();
  state.updateCheck = controller;
  try {
    const probe = await request("/api/news/status", { signal: controller.signal }).catch(() => null);
    if (controller.signal.aborted || state.view !== "feed" || state.feedKey !== params.toString()) return;
    // A periodic comparison still catches archive edits and stories aging out of the window.
    if ((!probe?.checked_at || probe.checked_at === state.feedCheckedAt) &&
        Date.now() - state.lastFeedRead < 60 * 60_000) return;
    const data = await request(`/api/news?${params}&catalog=0`, { signal: controller.signal });
    if (controller.signal.aborted || state.view === "saved" || state.feedKey !== newsParams().toString()) return;
    state.feedCheckedAt = data.fetched_at || probe?.checked_at || null;
    state.lastFeedRead = Date.now();
    if ($("source-popover").hidden) renderHealth(data.freshness, data.sources);
    const visible = new Set(state.articles.map((story) => story.id));
    const currentIds = new Set(state.articles.slice(0, 12).map((story) => story.id));
    const different = data.articles.length !== currentIds.size || data.articles.some((story) => !currentIds.has(story.id));
    const unseen = data.articles.filter((story) => !visible.has(story.id)).length;
    $("news-update").hidden = !different;
    $("news-update-text").textContent = unseen ? "New stories are available." : "The story list has been updated.";
  } catch {
    // A background check must not replace the stories already on screen.
  } finally {
    if (state.updateCheck === controller) state.updateCheck = null;
  }
}

let authorCatalogLoaded = false;
function renderBriefingProgress() {
  const total = state.briefing.length;
  const continueButton = $("briefing-continue");
  $("briefing-progress").hidden = !total;
  continueButton.hidden = !total;
  if (!total) return;
  const read = state.briefing.filter(article => readStories.has(String(article.id))).length;
  $("briefing-progress-meter").max = total;
  $("briefing-progress-meter").value = read;
  $("briefing-progress-label").textContent = progressText(read, total, state.briefPlan);
  $("briefing-intro").classList.toggle("is-caught-up", read === total);
  $("briefing-mark-all").hidden = read === total;
  continueButton.textContent = read === total ? "Browse latest stories" : read ? "Continue briefing" : "Start reading";
}

$("briefing-continue").addEventListener("click", () => {
  if (state.view !== "briefing") return;
  const next = state.briefing.find(article => !readStories.has(String(article.id)));
  if (next) openDossier(next, $("briefing-continue"));
  else {
    $("view-feed").click();
    $("reading-title").focus({ preventScroll: true });
  }
});

async function loadBriefing() {
  state.controller?.abort();
  state.updateCheck?.abort();
  const controller = state.controller = new AbortController();
  $("stories").setAttribute("aria-busy", "true");
  $("briefing-pin").hidden = true;
  $("briefing-progress").hidden = true;
  $("briefing-continue").hidden = true;
  status("news-status", "Preparing your daily briefing…");
  syncURL();
  state.briefPlan = briefPlan();
  try {
    const data = await request(state.briefPlan.path, { signal: controller.signal, credentials: "omit" });
    if (state.controller !== controller || state.view !== "briefing") return;
    state.briefing = data.articles;
    renderBriefResearch(data.research || []);
    $("briefing-listen").hidden = !data.articles.length;
    // The morning email's "Listen" link: browsers need a tap to start audio, so bring the button forward.
    const params = new URLSearchParams(location.search);
    if (params.get("listen") === "1" && data.articles.length) {
      params.delete("listen");
      history.replaceState(history.state, "", `${location.pathname}${params.size ? `?${params}` : ""}${location.hash}`);
      $("briefing-listen").scrollIntoView({ block: "center", behavior: "smooth" });
      $("briefing-listen").focus({ preventScroll: true });
    }
    if (!lastCatchup && data.articles.length) {
      lastCatchup = Date.now();
      markCatchupCheckpoint(window.localStorage, lastCatchup);
    }
    if (data.freshness) {
      if (!state.sources.length) renderTrackedSources(data.freshness.counts?.enabled);
      renderHealth(data.freshness);
    }
    $("briefing-pin").hidden = !data.articles.length;
    renderStories();
    if (revealDailyDelivery) {
      revealDailyDelivery = false;
      $("daily-delivery").scrollIntoView?.({ block: "start" });
    }
  } catch (error) {
    if (state.controller !== controller || error.name === "AbortError") return;
    state.briefing = [];
    const retry = node("button", "button secondary", "Try again");
    retry.type = "button";
    retry.addEventListener("click", loadBriefing);
    const empty = node("div", "empty reading-empty");
    empty.append(node("strong", "", "The briefing is temporarily unavailable"), retry);
    $("stories").replaceChildren(empty);
    status("news-status", error.message, true);
  } finally {
    if (state.controller === controller) $("stories").setAttribute("aria-busy", "false");
  }
}

$("briefing-pin").addEventListener("click", () => {
  const candidates = state.briefing.filter(article => !state.pins.has(String(article.id)));
  if (candidates.length + state.pins.size > 10) {
    status("story-action-status", "Free up pin slots to include the entire briefing.", true);
    return;
  }
  for (const article of candidates) state.pins.set(String(article.id), article);
  if (state.pins.size > Number($("article-count").value))
    $("article-count").value = state.pins.size <= 5 ? "5" : "10";
  renderPins();
  renderStories();
  openBuilder("build", $("briefing-pin"));
});

function renderBriefResearch(papers) {
  const list = $("brief-research-list");
  list.replaceChildren(...papers.map(paper => {
    const item = node("li");
    const link = externalLink(paper.url, paper.title);
    link.dir = "auto";
    item.append(link, node("span", "muted", ` · ${paper.publisher}`));
    return item;
  }));
  $("brief-research").hidden = !papers.length || state.view !== "briefing";
}

function renderMuteSummary(hidden, mutes) {
  const total = muteCount(mutes);
  $("mute-summary").hidden = !total || state.view === "saved";
  $("mute-summary-text").textContent = hidden ?
    `${hidden} ${hidden === 1 ? "story" : "stories"} hidden by your mutes.` :
    `${total} ${total === 1 ? "mute" : "mutes"} active.`;
}

let muteReturnFocus = null;
function renderMuteList() {
  const mutes = readMutes(window.localStorage);
  const buttons = [];
  for (const [field, label] of [["topics", "Topic"], ["publishers", "Publisher"], ["keywords", "Mentions"]]) {
    for (const value of mutes[field]) {
      const name = field === "topics" ? state.topics[value] || value : value;
      const button = node("button", "pin-button", `Show ${label.toLowerCase()}: ${name} ✕`);
      button.type = "button";
      button.addEventListener("click", () => {
        removeMute(window.localStorage, field, value);
        status("mute-status", `${name} will show again.`);
        afterMuteChange();
      });
      buttons.push(button);
    }
  }
  if (!buttons.length) buttons.push(node("p", "small", "Nothing is hidden."));
  $("mute-list").replaceChildren(...buttons);
}

function afterMuteChange() {
  renderMuteList();
  renderStories();
  void loadHeadlines();
}

function openMuteDialog(article, trigger) {
  muteReturnFocus = trigger || null;
  const choices = [];
  const topic = article?.topic || article?.category;
  if (topic) choices.push(["topics", topic, `Hide topic: ${state.topics[topic] || article.topic_label || topic}`]);
  if (article?.publisher) choices.push(["publishers", article.publisher, `Hide publisher: ${article.publisher}`]);
  $("mute-choices").replaceChildren(...choices.map(([field, value, label]) => {
    const button = node("button", "button secondary", label);
    button.type = "button";
    button.addEventListener("click", () => {
      addMute(window.localStorage, field, value);
      status("mute-status", "Hidden. Undo it below at any time.");
      afterMuteChange();
    });
    return button;
  }));
  $("mute-keyword").value = "";
  status("mute-status", "");
  renderMuteList();
  $("mute-dialog").showModal?.();
}

$("mute-keyword-add").addEventListener("click", () => {
  const keyword = $("mute-keyword").value.trim();
  if (keyword.length < 2) {
    status("mute-status", "Enter at least two characters.", true);
    return;
  }
  addMute(window.localStorage, "keywords", keyword);
  $("mute-keyword").value = "";
  status("mute-status", `Stories mentioning “${keyword}” are hidden.`);
  afterMuteChange();
});
$("mute-keyword").addEventListener("keydown", event => {
  if (event.key === "Enter") {
    event.preventDefault();
    $("mute-keyword-add").click();
  }
});
$("mute-manage").addEventListener("click", () => openMuteDialog(null, $("mute-manage")));
$("mute-dialog").addEventListener("close", () => muteReturnFocus?.focus?.({ preventScroll: true }));

$("briefing-mark-all").addEventListener("click", () => $("mark-all-read").click());

// Play previously published clips when available, otherwise read the brief with the browser voice.
let briefSpeech = null;
let briefPlayer = null;
let briefListen = 0;
function stopBriefSpeech() {
  briefListen++;
  window.speechSynthesis?.cancel();
  briefPlayer?.stop();
  briefPlayer = null;
  briefSpeech = null;
  $("briefing-listen").setAttribute("aria-pressed", "false");
  $("briefing-listen").textContent = "Listen";
  $("briefing-voice-note").hidden = true;
}
state.stopBrief = () => {
  if (briefSpeech || briefPlayer || $("briefing-listen").getAttribute("aria-pressed") === "true") stopBriefSpeech();
};
function speakBriefWithBrowser(stories) {
  const script = "speechSynthesis" in window ? speechScript(stories, state.briefPlan) : "";
  if (!script) {
    stopBriefSpeech();
    return;
  }
  briefSpeech = new SpeechSynthesisUtterance(script);
  briefSpeech.lang = "en";
  briefSpeech.voice = pickVoice(window.speechSynthesis.getVoices(), "en");
  briefSpeech.rate = 0.97;
  briefSpeech.addEventListener("end", stopBriefSpeech);
  briefSpeech.addEventListener("error", stopBriefSpeech);
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(briefSpeech);
}
$("briefing-listen").addEventListener("click", async () => {
  if ($("briefing-listen").getAttribute("aria-pressed") === "true") return stopBriefSpeech();
  const stories = visibleStories();
  if (!stories.length) return;
  const listen = ++briefListen;
  $("briefing-listen").setAttribute("aria-pressed", "true");
  $("briefing-listen").textContent = "Stop";
  const clips = briefPlaylist(await loadBriefAudio(state.briefPlan), stories);
  if (listen !== briefListen) return; // Stopped while the narration was loading.
  if (!clips) return speakBriefWithBrowser(stories);
  $("briefing-voice-note").hidden = false;
  briefPlayer = playClips(clips, {
    onEnd: stopBriefSpeech,
    onError: (heard) => {
      briefPlayer = null;
      $("briefing-voice-note").hidden = true;
      if (heard) stopBriefSpeech();
      else speakBriefWithBrowser(stories);
    },
  });
});

$("hide-read").addEventListener("click", () => {
  const active = $("hide-read").getAttribute("aria-pressed") !== "true";
  $("hide-read").setAttribute("aria-pressed", String(active));
  try { localStorage.setItem("informa-hide-read", String(active)); } catch {}
  renderStories();
});
try { $("hide-read").setAttribute("aria-pressed", String(localStorage.getItem("informa-hide-read") === "true")); } catch {}

function renderRecommendationFeedback() {
  const feedback = readFeedback();
  const list = $("recommendation-feedback-list");
  list.replaceChildren();
  for (const [field, prefix, values] of [["companies", "Unfollow", feedback.companies], ["muted_topics", "Unmute", feedback.muted_topics]]) {
    for (const value of values) {
      const label = field === "muted_topics" ? state.topics[value] || value : value;
      const button = node("button", "pin-button", `${prefix} ${label}`);
      button.type = "button";
      button.addEventListener("click", () => changeRecommendationFeedback(field, value, `${label} removed from this list.`));
      list.append(button);
    }
  }
}

function changeRecommendationFeedback(field, value, message) {
  if (!value) return;
  toggleFeedback(field, value);
  status("recommendation-feedback-status", message);
  renderRecommendationFeedback();
  loadRecommendations();
}

$("company-follow-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const input = $("company-follow-name");
  const company = input.value.trim();
  if (company.length < 2 || !/^[\p{L}\p{N} &.,+_'\-]+$/u.test(company) || !/[\p{L}\p{N}]/u.test(company)) {
    status("recommendation-feedback-status", "Enter a company name.", true);
    return;
  }
  if (readFeedback().companies.some((value) => value.toLowerCase() === company.toLowerCase())) {
    status("recommendation-feedback-status", "You already follow this company.");
    return;
  }
  changeRecommendationFeedback("companies", company, `Following ${company}.`);
  input.value = "";
});

async function loadRecommendations() {
  state.controller?.abort();
  state.updateCheck?.abort();
  const controller = new AbortController();
  state.controller = controller;
  $("stories").setAttribute("aria-busy", "true");
  $("refresh").disabled = true;
  $("show-more").hidden = true;
  status("news-status", "Finding stories that match your filters…");
  renderRecommendationFeedback();
  syncURL();
  try {
    if (!state.sources.length) {
      await ensureSourceCatalog();
      if (state.controller !== controller) return;
    }
    if (!authorCatalogLoaded) request("/api/authors", { signal: controller.signal }).then((authors) => {
      if (state.controller !== controller) return;
      preferences.update(authors);
      authorCatalogLoaded = true;
    }).catch(() => {});
    const { q, sort, limit, hours, ...filters } = Object.fromEntries(newsParams());
    const selected = preferences.request();
    const signals = [["topics", "topic"], ["subjects", "subject"], ["sources", "publication"], ["authors", "author"]]
      .filter(([key]) => selected[key].length)
      .map(([key, label]) => `${selected[key].length} ${label}${selected[key].length === 1 ? "" : "s"}`);
    if (preferences.usesSavedStories() && saved.size) signals.push("saved stories");
    $("reading-interests-summary").textContent = signals.length ?
      `Ranked using your choices in this browser: ${signals.join(", ")}.` :
      "Choose topics, publications, or authors below to shape these recommendations.";
    const data = await request("/api/recommendations", { method: "POST",
      headers: { "Content-Type": "application/json" }, signal: controller.signal,
      body: JSON.stringify({ ...selected, q, scope: { ...filters, hours: Number(hours) }, exclude_ids: [...readStories].slice(-100),
        feedback: readFeedback(),
        ...(preferences.usesSavedStories() && { saved_ids: [...saved.keys()].slice(-8) }) }) });
    if (state.controller !== controller || state.view !== "for-you") return;
    state.recommendations = data.articles;
    state.recommendationCandidates = data.total_candidates;
    renderStories();
  } catch (error) {
    if (state.controller === controller && error.name !== "AbortError") {
      const empty = node("div", "empty reading-empty");
      const retry = node("button", "button secondary", "Try again");
      retry.type = "button";
      retry.addEventListener("click", () => loadRecommendations());
      empty.append(node("strong", "", "Recommendations are temporarily unavailable"), retry);
      $("stories").replaceChildren(empty);
      status("news-status", error.message, true);
    }
  } finally {
    if (state.controller === controller) {
      $("stories").setAttribute("aria-busy", "false");
      $("refresh").disabled = false;
    }
  }
}

async function loadHomeCatchup() {
  state.controller?.abort();
  const controller = state.controller = new AbortController();
  const results = $("home-catchup-results");
  const mark = $("home-catchup-mark");
  const browse = $("home-catchup-browse");
  visibleCatchup = [];
  $("catchup-useful").hidden = true;
  results.replaceChildren();
  mark.hidden = true;
  browse.hidden = true;
  const since = lastCatchup || Date.parse(readingVisit.previousVisit);
  if (!since) {
    status("home-catchup-status", "Next time you visit, this shows what changed since now. For today, start with the daily briefing.");
    browse.hidden = false;
    return;
  }
  status("home-catchup-status", "Checking for new developments…");
  try {
    const data = await request("/api/intelligence/catchup", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(homeCatchupRequest(window.localStorage, since, readFeedback(), followedTechnologies(), preferences.followedTopics().filter(id => Object.hasOwn(topicOptions(), id)))),
      signal: controller.signal,
    });
    if (state.controller !== controller || state.view !== "catchup") return;
    const helpers = { node, externalLink, openDossier, developmentLink, appendClaimEvidence, relativeTime, readableTime,
      topicLabel: (id) => topicOptions()[id] || "" };
    for (const event of data.events || []) {
      const card = catchupCard(event, helpers);
      if (!card) continue;
      visibleCatchup.push(event);
      results.append(card);
    }
    mark.hidden = !results.childElementCount;
    $("catchup-useful").hidden = !results.childElementCount;
    browse.hidden = results.childElementCount > 0;
    renderEditionFreshness(data.coverage_freshness);
    status("home-catchup-status", results.childElementCount
      ? `${visibleCatchup.length} new or updated ${visibleCatchup.length === 1 ? "development" : "developments"} in your catch-up.`
      : "No new developments found in the available archive.");
  } catch (error) {
    if (state.controller !== controller || error.name === "AbortError") return;
    status("home-catchup-status", error.message, true);
    browse.hidden = false;
    const retry = node("button", "button secondary", "Try again");
    retry.type = "button";
    retry.addEventListener("click", loadHomeCatchup);
    results.append(retry);
  }
}

$("home-catchup-mark").addEventListener("click", () => {
  if (!visibleCatchup.length) return;
  try { markDevelopmentsSeen(visibleCatchup); }
  catch { status("home-catchup-status", "This browser could not save your reading progress.", true); return; }
  $("reading-title").focus();
  loadHomeCatchup();
});

async function loadNews(append = false, force = false) {
  if (state.view === "catchup") {
    renderStories();
    return Promise.allSettled([
      loadHomeCatchup(),
      visitCatchup.show({ since: readingVisit.previousVisit, persistent: readingVisit.persistent }),
    ]);
  }
  visitCatchup.hide();
  if (state.view === "briefing") return loadBriefing();
  if (state.view === "saved") {
    state.controller?.abort();
    state.updateCheck?.abort();
    $("stories").setAttribute("aria-busy", "false");
    renderStories();
    return;
  }
  clearTimeout(searchTimer);
  const searching = Boolean($("search").value.trim());
  if ($("sort").value === defaultSort(state.searching)) $("sort").value = defaultSort(searching);
  state.searching = searching;
  if (state.view === "for-you") return loadRecommendations();
  const params = newsParams();
  const feedKey = params.toString();
  state.controller?.abort();
  state.updateCheck?.abort();
  const controller = new AbortController();
  state.controller = controller;
  $("stories").setAttribute("aria-busy", "true");
  $("show-more").disabled = $("refresh").disabled = true;
  status("news-status", append ? "Loading more stories…" : "Loading stories…");
  if (!append) {
    $("news-update").hidden = true;
    $("show-more").hidden = true;
    if (state.feedKey !== feedKey) {
      state.articles = [];
      $("brief-from-view").hidden = true;
    }
  }
  if (!state.articles.length) {
    $("stories").replaceChildren(...Array.from({ length: 3 }, () => {
      const card = node("div", "story-skeleton");
      card.setAttribute("aria-hidden", "true");
      card.append(node("span"), node("span"), node("span"));
      return card;
    }));
  }
  syncURL();
  try {
    if (append && state.cursor) params.set("cursor", state.cursor);
    if (force) params.set("force", "true");
    const data = await request(`/api/news?${params}&catalog=0`, {
      signal: controller.signal,
    });
    if (state.controller !== controller || state.view === "saved") return;
    const focusMore = append && (document.activeElement === $("show-more") || document.activeElement === document.body);
    const previousSize = append ? state.articles.length : 0;
    if (append) {
      const known = new Set(state.articles.map((article) => article.id));
      state.articles.push(...data.articles.filter((article) => !known.has(article.id)));
    } else {
      state.articles = data.articles;
      state.feedCheckedAt = data.fetched_at || null;
      state.lastFeedRead = Date.now();
    }
    state.cursor = data.next_cursor;
    state.feedKey = feedKey;
    state.total = data.total;
    state.counts = data.source_counts || {};
    renderCoverageControls(data);
    updateSourceCatalog(data.sources);
    renderStories();
    renderSourceFilters();
    renderActiveFilters();
    renderHealth(data.freshness);
    if (focusMore) $("stories").children[previousSize]?.querySelector("h3 a")?.focus();
  } catch (error) {
    if (state.controller === controller && error.name !== "AbortError" && state.view !== "saved") {
      if (!append && force && state.articles.length) $("show-more").hidden = !state.cursor;
      if (!append && (!force || !state.articles.length)) {
        const retry = node("button", "button secondary", "Try again");
        retry.type = "button";
        retry.addEventListener("click", () => loadNews());
        const empty = node("div", "empty news-empty");
        empty.append(node("strong", "", "Stories are temporarily unavailable"), retry);
        $("stories").replaceChildren(empty);
        $("show-more").hidden = true;
        state.articles = [];
        state.cursor = null;
        state.feedKey = "";
      }
      if (append && error.status === 400) {
        state.cursor = null;
        $("show-more").hidden = true;
        $("news-update").hidden = false;
        $("news-update-text").textContent = "This page expired. Reload the story list to continue.";
        $("show-updates").focus();
      }
      status("news-status", error.name === "TimeoutError" ? "Stories took too long to load. Try again." : error.message, true);
    }
  } finally {
    if (state.controller === controller) {
      $("stories").setAttribute("aria-busy", "false");
      $("show-more").disabled = $("refresh").disabled = false;
    }
  }
}
$("topic-mobile").addEventListener("change", () => chooseTopic($("topic-mobile").value || "all"));
for (const chip of document.querySelectorAll(".domain-chip")) {
  chip.addEventListener("click", () => {
    const domain = chip.dataset.domain;
    if (state.view !== "feed") $("view-feed").click();
    chooseTopic(state.topic === domain ? "all" : domain);
    $("reading-room").scrollIntoView({ block: "start", behavior: "smooth" });
  });
}
for (const button of $("window-controls").children)
  button.addEventListener("click", () => {
    state.hours = Number(button.dataset.hours);
    for (const peer of $("window-controls").children)
      peer.setAttribute("aria-pressed", String(peer === button));
    loadNews();
  });
for (const id of ["region", "kind", "coverage", "language", "subject"]) $(id).addEventListener("change", () => loadNews());
$("sort").addEventListener("change", () => {
  state.searching = Boolean($("search").value.trim());
  loadNews();
});
$("publisher").addEventListener("change", () => {
  state.publisher = $("publisher").value;
  loadNews();
});
$("filter-toggle").addEventListener("click", () => {
  $("extra-filters").hidden = !$("extra-filters").hidden;
  $("filter-toggle").setAttribute("aria-expanded", String(!$("extra-filters").hidden));
  // The 1,400-source directory loads only when a reader opens the filters (see docs/VERCEL-CPU-BUDGET.md).
  if (!$("extra-filters").hidden) void ensureSourceCatalog().catch(() => {});
});
let searchTimer;
for (const view of views) {
  $(`view-${view}`).addEventListener("click", () => {
    if (state.view === view) return;
    implicitHome = false;
    clearTimeout(searchTimer);
    state.controller?.abort();
    state.updateCheck?.abort();
    state.view = view;
    updateViewControls();
    if (view !== "catchup") visitCatchup.hide();
    $("stories").setAttribute("aria-busy", "false");
    syncURL();
    if (view === "catchup") return void loadNews();
    renderStories();
    if (view !== "saved" && (view !== "feed" || state.feedKey !== newsParams().toString())) loadNews();
  });
}
$("reset-filters").addEventListener("click", () => {
  clearTimeout(searchTimer);
  state.topic = state.source = "all";
  state.publisher = "";
  state.hours = state.view === "for-you" ? 168 : 24;
  state.searching = false;
  for (const id of ["search", "region", "publisher", "coverage", "subject"]) $(id).value = "";
  $("language").value = DEFAULT_LANGUAGE;
  $("kind").value = "all";
  $("sort").value = "latest";
  reflectFilters();
  $("search").focus();
  loadNews();
});
$("search").addEventListener("input", () => {
  $("archive-search").hidden = !$("search").value.trim() || state.hours === 0 || state.view === "saved";
  clearTimeout(searchTimer);
  $("clear-search").hidden = !$("search").value;
  searchTimer = setTimeout(() => loadNews(), 250);
});
$("story-search").addEventListener("submit", (event) => {
  event.preventDefault();
  loadNews();
});
$("clear-search").addEventListener("click", () => {
  clearTimeout(searchTimer);
  $("search").value = "";
  loadNews();
  $("search").focus();
});
const suggestionKinds = { topic: "topic", subject: "subject", publisher: "publisher feed", author: "author" };
function selectValue(id, value, label = value) {
  if (!value) return;
  if (![...$(id).options].some((option) => option.value === value)) $(id).append(new Option(label, value));
  $(id).value = value;
}
// Applies a confirmed smart-search reading: the keywords stay in the box and each implied filter is set.
function applyInterpretation(item) {
  const filters = item.filters || {};
  $("search").value = item.terms.slice(0, 150);
  state.searching = Boolean(item.terms);
  if (Object.hasOwn(state.topics, filters.topic)) state.topic = filters.topic;
  if (Object.hasOwn(windows, filters.hours)) state.hours = filters.hours;
  if (filters.region) selectValue("region", filters.region);
  if (filters.coverage) selectValue("coverage", filters.coverage);
  if (filters.subject) selectValue("subject", filters.subject);
  if (filters.publisher) { selectValue("publisher", filters.publisher); state.publisher = filters.publisher; }
  if (filters.sort) selectValue("sort", filters.sort);
  $("clear-search").hidden = !$("search").value;
  reflectFilters();
  loadNews();
  status("story-action-status", `Smart search applied: ${item.labels.join(", ") || item.label}.`);
}
createSearchSuggestions({
  input: $("search"),
  list: $("search-suggestions"),
  request,
  onSelect(item) {
    clearTimeout(searchTimer);
    if (item.kind === "interpretation") {
      applyInterpretation(item);
      return;
    }
    if (item.kind === "author") {
      $("search").value = item.label;
    } else {
      $("search").value = "";
      if (item.kind === "topic") state.topic = item.id;
      if (item.kind === "subject") {
        if (![...$("subject").options].some((option) => option.value === item.id)) $("subject").append(new Option(item.label, item.id));
        $("subject").value = item.id;
      }
      if (item.kind === "publisher") {
        if (![...$("publisher").options].some((option) => option.value === item.id)) $("publisher").append(new Option(item.label, item.id));
        $("publisher").value = state.publisher = item.id;
      }
    }
    // loadNews() moves the sort between relevance and latest as the query changes.
    $("clear-search").hidden = !$("search").value;
    reflectFilters();
    loadNews();
    status("story-action-status", `Showing stories for the ${suggestionKinds[item.kind] || item.kind} ${item.label}.`);
  },
});
$("show-more").addEventListener("click", () => loadNews(true));
$("archive-search").addEventListener("click", () => {
  state.hours = 0;
  reflectFilters();
  loadNews();
});
$("brief-from-view").addEventListener("click", () => {
  $("digest-topic").value = state.topic === "all" ? "" : state.topic;
  $("digest-region").value = $("region").value;
  $("digest-language").value = $("language").value;
  $("digest-coverage").value = $("coverage").value;
  $("digest-subject").value = $("subject").value;
  $("digest-window").value = String([12, 24, 168, 720].includes(state.hours) ? state.hours : 720);
  const source = state.publisher || (state.source !== "all" ? state.source : "");
  state.digestSources.clear();
  if (source) state.digestSources.add(source);
  renderDigestSources();
  const query = $("search").value.trim();
  if (query) $("focus").value = query;
  const custom = Boolean(source || query || $("coverage").value);
  if (custom) $("coverage-options").open = true;
  if (custom || $("region").value || $("subject").value || $("language").value !== DEFAULT_LANGUAGE ||
      $("digest-window").value !== "24") $("more-options").open = true;
  openBuilder();
});
$("show-updates").addEventListener("click", async () => {
  await loadNews();
  ($("stories").querySelector("h3 a") || $("search")).focus();
});
async function loadTrending({ refresh = false } = {}) {
  try {
    const overview = refresh ? null : await readHomeOverview();
    const items = overview?.trending ?? (await request("/api/trending", { credentials: "omit" })).trending ?? [];
    state.trending = items;
    if (!items.length) {
      $("trending-bar").hidden = true;
      return;
    }
    const container = $("trending-chips");
    container.replaceChildren();
    for (const item of items) {
      const chip = node("button", "trending-chip");
      chip.type = "button";
      chip.dataset.query = item.query || item.tag;
      chip.dataset.topic = item.category || "";
      chip.setAttribute("aria-pressed", String($("search").value.toLowerCase() === (item.query || item.tag).toLowerCase()));
      // Show where the coverage comes from: official sites first, then independent newsrooms.
      const official = Number(item.official_source_count) || 0;
      const outlets = Number(item.source_count) || 0;
      const officialNames = (item.official_publishers || []).slice(0, 2);
      const name = node("span", "trending-name", item.tag);
      if (item.momentum === "rising") name.append(node("span", "trending-rising", "Rising"));
      const meta = node("span", "trending-meta");
      if (official) meta.append(node("span", "official-mark", `${official} official`));
      if (outlets) meta.append(node("span", "", `${outlets} ${outlets === 1 ? "publisher" : "publishers"}`));
      meta.append(node("span", "", `${item.count} ${item.count === 1 ? "story" : "stories"}`));
      const text = node("span", "trending-text");
      text.append(name, meta);
      if (officialNames.length) text.append(node("span", "trending-official-names", `From ${officialNames.join(" and ")}`));
      chip.append(text);
      chip.setAttribute("aria-label", `${item.tag}: ${item.count} ${item.count === 1 ? "story" : "stories"} from ${outlets} ${outlets === 1 ? "publisher" : "publishers"}` +
        (official ? `, including ${official} official ${official === 1 ? "source" : "sources"}${officialNames.length ? ` such as ${officialNames.join(" and ")}` : ""}` : "") +
        ". Show these stories.");
      chip.title = official ? "Includes reports published on official sites" : "Reported by independent publishers";
      chip.addEventListener("click", () => {
        const query = item.query || item.tag;
        const isActive = $("search").value.toLowerCase() === query.toLowerCase();
        if (isActive) {
          $("search").value = "";
          $("clear-search").hidden = true;
          chip.setAttribute("aria-pressed", "false");
        } else {
          $("search").value = query;
          $("clear-search").hidden = false;
          for (const c of container.children) c.setAttribute("aria-pressed", "false");
          chip.setAttribute("aria-pressed", "true");
        }
        state.searching = Boolean($("search").value.trim());
        if (state.view !== "feed") $("view-feed").click();
        // Show the matching stories in the Reading Room once they load.
        Promise.resolve(loadNews()).finally(() => $("reading-room")?.scrollIntoView({ block: "start" }));
      });
      container.append(chip);
    }
    $("trending-bar").hidden = false;
  } catch {
    // Optional enhancement
  }
}

setInterval(checkForUpdates, 15 * 60_000);
$("refresh").addEventListener("click", () => {
  loadNews(false, true);
  loadTrending({ refresh: true });
});
function showHealth(show) {
  $("source-popover").hidden = !show;
  $("source-health-button").setAttribute("aria-expanded", String(show));
  if (!show) return;
  if (state.sources.length) {
    renderHealthList();
    return;
  }
  $("source-health-list").textContent = "Loading sources…";
  void ensureSourceCatalog().then(() => {
    if (!$("source-popover").hidden) renderHealth(state.feedFreshness);
  }).catch(() => {
    if (!$("source-popover").hidden) $("source-health-list").textContent = "Open the source directory to see all publishers.";
  });
}
$("source-health-button").addEventListener("click", () => showHealth($("source-popover").hidden));
$("source-popover-close").addEventListener("click", () => {
  showHealth(false);
  $("source-health-button").focus();
});
document.addEventListener("pointerdown", (event) => {
  if (!event.target.closest(".source-health")) showHealth(false);
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    const restoreHealthFocus = $("source-popover").contains(document.activeElement);
    showHealth(false);
    if (restoreHealthFocus) $("source-health-button").focus();
  }
});
const builderMedia = matchMedia("(max-width: 1023px)");
const mobile = () => builderMedia.matches;
const drawerIsolation = new Set();
let drawerOpener;
function isolateBuilder() {
  for (let child = $("composer"); child !== document.body; child = child.parentElement) {
    for (const sibling of child.parentElement.children) {
      if (sibling === child || sibling.inert || ["sheet-backdrop", "mail-dialog"].includes(sibling.id)) continue;
      sibling.inert = true;
      drawerIsolation.add(sibling);
    }
  }
}
function setTab(tab, focus = false) {
  const changed = state.tab !== tab;
  state.tab = tab;
  for (const name of ["build", "preview"]) {
    const selected = name === tab;
    const button = $(`${name}-tab`);
    button.setAttribute("aria-selected", String(selected));
    button.tabIndex = selected ? 0 : -1;
    if (selected && focus) button.focus();
  }
  $("build-panel").hidden = mobile() && tab !== "build";
  $("preview-section").hidden = mobile() && tab !== "preview";
  if (mobile() && changed) $("composer").scrollTop = 0;
  if (tab === "build" && $("composer").classList.contains("open")) {
    void ensureSourceCatalog().catch(() => {});
  }
}
function openBuilder(tab = "build", trigger = document.activeElement) {
  if (!$("composer").classList.contains("open")) {
    drawerOpener = trigger;
    $("composer").scrollTop = 0;
  }
  $("composer").classList.add("open");
  setTab(tab);
  $("sheet-backdrop").hidden = false;
  for (const id of ["mobile-builder", "nav-builder"])
    $(id).setAttribute("aria-expanded", "true");
  document.body.classList.add("sheet-open");
  $("composer").setAttribute("role", "dialog");
  $("composer").setAttribute("aria-modal", "true");
  isolateBuilder();
  $("close-builder").focus({ preventScroll: true });
}
function closeBuilder(restoreFocus = true) {
  if (!$("composer").classList.contains("open")) return;
  $("composer").classList.remove("open");
  $("sheet-backdrop").hidden = true;
  for (const id of ["mobile-builder", "nav-builder"])
    $(id).setAttribute("aria-expanded", "false");
  document.body.classList.remove("sheet-open");
  $("composer").removeAttribute("role");
  $("composer").removeAttribute("aria-modal");
  for (const sibling of drawerIsolation) sibling.inert = false;
  drawerIsolation.clear();
  if (restoreFocus)
    (drawerOpener?.getClientRects().length ? drawerOpener : $("nav-builder")).focus({ preventScroll: true });
  drawerOpener = null;
}
for (const id of ["nav-builder", "mobile-builder", "pinned-build"])
  $(id).addEventListener("click", (event) => openBuilder("build", event.currentTarget));
for (const link of document.querySelectorAll('a[href="#composer"]'))
  link.addEventListener("click", event => {
    event.preventDefault();
    openBuilder("build", link);
  });
for (const id of ["close-builder", "sheet-backdrop"])
  $(id).addEventListener("click", () => closeBuilder());
$("empty-build").addEventListener("click", () => {
  setTab("build");
  $("digest-topic").focus();
});
for (const tab of ["build", "preview"])
  $(`${tab}-tab`).addEventListener("click", () => setTab(tab));
document.querySelector(".builder-tabs").addEventListener("keydown", (event) => {
  if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) {
    event.preventDefault();
    setTab(
      event.key === "Home"
        ? "build"
        : event.key === "End"
          ? "preview"
          : state.tab === "build"
            ? "preview"
            : "build",
      true,
    );
  }
});
builderMedia.addEventListener("change", () => {
  setTab(state.tab);
});
$("composer").addEventListener("keydown", (event) => {
  if (!$("composer").classList.contains("open") || $("mail-dialog").open) return;
  if (event.key === "Escape") {
    event.preventDefault();
    closeBuilder();
    return;
  }
  if (event.key !== "Tab") return;
  const items = [
    ...$("composer").querySelectorAll("button,a[href],input,select,textarea,summary"),
  ].filter(
    (el) => !el.disabled && el.tabIndex >= 0 && el.getClientRects().length,
  );
  const first = items[0],
    last = items.at(-1);
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault();
    first.focus();
  }
});
function focusPreview() {
  if (mobile() && !$("composer").classList.contains("open")) return;
  $("preview-title").focus({ preventScroll: true });
  $("preview-title").scrollIntoView({ block: "nearest" });
}
function renderDigest() {
  const digest = state.digest.digest;
  $("copy-fallback").hidden = true;
  $("preview-empty").hidden = true;
  $("preview-content").hidden = false;
  $("preview").replaceChildren();
  $("preview-title").textContent =
    digest.edition === "world"
      ? "Global tech brief"
      : "Personalized tech brief";
  const count = digest.articles.length;
  $("preview-tab").setAttribute("aria-label", count === 1 ? "Preview, 1 story" : "Preview, " + count + " stories");
  $("preview-basis").textContent = digest.synthesis?.degraded
    ? "Some AI processing was unavailable. Publisher excerpts or headline-only entries are labeled below."
    : state.digest.source_basis || "Based on publisher feed titles and excerpts.";
  $("preview-count").textContent = String(count);
  if (digest.introduction) {
    $("preview").append(
      node("p", "email-greeting", digest.introduction.greeting),
      node("p", "email-intro", digest.introduction.introduction),
    );
  }
  for (const [index, a] of digest.articles.entries()) {
    const item = node("section", "digest-item");
    const citation = node("div", "digest-meta");
    citation.append(
      node("span", "digest-rank", String(index + 1)),
      node("span", "", [a.publisher || a.sourceName || a.article_type || "Source", a.author].filter(Boolean).join(" · ")),
      node("span", "digest-topic", a.topic_label || "Technology"),
    );
    const region = publisherRegion(a);
    if (region) citation.append(node("span", "", region));
    const heading = node("h3", "", a.title);
    if (a.language) heading.lang = a.language;
    item.append(
      citation,
      heading,
      node("p", "", a.cleanSummary || a.summary || ""),
    );
    if (a.whyItMatters && !a.keyTakeaway)
      item.append(
        node("p", "reason", `Why it matters · ${a.whyItMatters}`),
      );
    if (a.keyTakeaway) {
      const takeaway = node("p", "reason");
      takeaway.append(node("strong", "", "Key takeaway. "), document.createTextNode(a.keyTakeaway));
      item.append(takeaway);
    }
    if (a.change_sources?.length) {
      const changes = node("ul", "timeline-entries");
      for (const source of a.change_sources) {
        const row = node("li");
        row.append(externalLink(source.url, `${source.title} · ${source.publisher}`));
        if (source.excerpt) row.append(node("p", "", source.excerpt));
        changes.append(row);
      }
      item.append(node("h4", "", "New since your last brief"), changes);
    }
    const evidence = a.claim_evidence || (a.publisher_excerpt ? [{ ...a, excerpt: a.publisher_excerpt }] : []);
    for (const source of evidence) item.append(sourceEvidence(document, source, "", externalLink));
    const provenance = { ai_feed_summary: "AI summary of publisher feed", publisher_excerpt: "Publisher excerpt",
      headline_only: "Headline only", ai_evidence_explanation: "AI explanation of publisher evidence" };
    const sourceRow = node("div", "digest-source-row");
    sourceRow.append(externalLink(a.sourceUrl || a.url, "Read source ↗"));
    const development = developmentLink(a.development_id);
    if (development) {
      const link = node("a", "", "View story timeline");
      link.href = development;
      sourceRow.append(link);
    }
    if (provenance[a.summary_basis]) sourceRow.append(node("span", "", provenance[a.summary_basis]));
    item.append(sourceRow);
    $("preview").append(item);
  }
  if (digest.quick_hits?.length) {
    const section = node("section", "digest-item");
    const links = node("ul", "quick-hits");
    for (const hit of digest.quick_hits) {
      const row = node("li");
      row.append(externalLink(hit.url, hit.title), document.createTextNode(` · ${hit.publisher}`));
      links.append(row);
    }
    section.append(node("h3", "", "Quick hits"), links);
    $("preview").append(section);
  }
  setTab("preview");
  status("email-status", "");
}
function generationStage(stage) {
  $("generation-stages").hidden = false;
  for (const item of $("generation-stages").children) {
    const current = Number(item.dataset.stage);
    item.classList.toggle("complete", current < stage);
    item.classList.toggle("active", current === stage);
    if (current === stage) item.setAttribute("aria-current", "step");
    else item.removeAttribute("aria-current");
  }
  status(
    "digest-status",
    [
      "",
      "Filtering and deduplicating stories…",
      "Preparing publisher excerpts…",
      "Formatting the preview…",
    ][stage] || "Preparing your brief…",
  );
}
async function streamDigest(body) {
  const response = await fetch("/api/digest?stream=true", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/x-ndjson",
    },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(115_000),
  });
  if (!response.ok) {
    let data;
    try {
      data = await response.json();
    } catch {}
    throw new Error(
      data?.detail || "Could not prepare your brief. Please try again.",
    );
  }
  if (!response.headers.get("content-type")?.includes("ndjson"))
    return response.json();
  const reader = response.body.getReader(),
    decoder = new TextDecoder();
  let buffer = "",
    result;
  function consume(line) {
    if (!line.trim()) return;
    const event = JSON.parse(line);
    if (event.error) throw new Error(event.error);
    if (event.stage) generationStage(event.stage);
    if (event.result) result = event.result;
  }
  while (true) {
    const chunk = await reader.read();
    buffer += decoder.decode(chunk.value || new Uint8Array(), {
      stream: !chunk.done,
    });
    const lines = buffer.split("\n");
    buffer = lines.pop();
    for (const line of lines) consume(line);
    if (chunk.done) break;
  }
  if (buffer) consume(buffer);
  if (!result)
    throw new Error(
      "The connection ended before your brief was ready. Please try again.",
    );
  return result;
}
async function composeBrief(body, isWorld) {
  if (state.composing) return null;
  state.composing = true;
  const button = $(isWorld ? "world-brief" : "generate"),
    message = isWorld ? "world-status" : "digest-status";
  const label = [...button.childNodes];
  $("world-brief").disabled = $("world-preview").disabled = $("generate").disabled = true;
  button.textContent = "Preparing your brief…";
  button.setAttribute("aria-busy", "true");
  status(
    message,
    isWorld ? "Selecting today’s global stories…" : "Preparing your selection…",
  );
  if (!isWorld) {
    $("generation-stages").hidden = false;
    for (const item of $("generation-stages").children) {
      item.classList.remove("active", "complete");
      item.removeAttribute("aria-current");
    }
  }
  try {
    state.digest = isWorld
      ? await jsonPost("/api/digest", body)
      : await streamDigest(body);
    renderDigest();
    if (state.digest.digest.articles.length) readerMilestone("first_brief");
    if (!isWorld) {
      for (const item of $("generation-stages").children) {
        item.classList.remove("active");
        item.classList.add("complete");
        item.removeAttribute("aria-current");
      }
    }
    status(
      message,
      `${state.digest.digest.articles.length} stories, ready to read.`,
    );
    return state.digest;
  } catch (error) {
    status(message, error.name === "TimeoutError" ? "The brief took too long to prepare. Please try again." : error.message, true);
    return null;
  } finally {
    state.composing = false;
    $("world-brief").disabled = $("world-preview").disabled = $("generate").disabled = false;
    button.replaceChildren(...label);
    button.removeAttribute("aria-busy");
  }
}
function personalBriefBody() {
  const body = {
    edition: "personal",
    name: $("reader-name").value.trim() || "Reader",
    focus: $("focus").value.trim(),
    ...($("digest-topic").value ? { topic: $("digest-topic").value } : {}),
    ...($("digest-region").value ? { region: $("digest-region").value } : {}),
    ...($("digest-language").value ? { language: $("digest-language").value } : {}),
    ...($("digest-coverage").value ? { coverage: $("digest-coverage").value } : {}),
    ...($("digest-subject").value ? { subject: $("digest-subject").value } : {}),
    pinned_ids: [...state.pins.keys()],
    top_n: Number($("article-count").value),
    hours: Number($("digest-window").value),
    ...(state.digestSources.size ? { sources: [...state.digestSources] } : {}),
  };
  if (body.pinned_ids.length > body.top_n) {
    status(
      "digest-status",
      "Choose a brief length large enough for your pinned stories.",
      true,
    );
    $("article-count").focus();
    return null;
  }
  return body;
}
$("digest-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const body = personalBriefBody();
  if (!body) return;
  const brief = await composeBrief(body, false);
  if (brief) focusPreview();
});
// The email box sits at the top of the panel: one click prepares the brief and starts inbox verification.
function syncBuilderEmail() {
  $("preview-email").value = $("builder-email").value.trim();
  $("preview-subscribe").checked = $("builder-subscribe").checked;
}
$("builder-email").addEventListener("input", syncBuilderEmail);
$("builder-subscribe").addEventListener("change", syncBuilderEmail);
$("preview-email").addEventListener("input", () => { $("builder-email").value = $("preview-email").value; });
$("preview-subscribe").addEventListener("change", () => { $("builder-subscribe").checked = $("preview-subscribe").checked; });
syncBuilderEmail();
$("builder-send").addEventListener("click", async (event) => {
  const field = $("builder-email");
  const email = field.value.trim();
  if (!email || !field.checkValidity()) {
    status("digest-status", email ? "Enter a valid email address." : "Enter your email address first.", true);
    field.focus();
    return;
  }
  const body = personalBriefBody();
  if (!body) return;
  const trigger = event.currentTarget;
  const brief = await composeBrief(body, false);
  if (!brief) return;
  syncBuilderEmail();
  await beginDelivery({
    kind: "email",
    email,
    subscribe: $("builder-subscribe").checked,
    statusId: "digest-status",
    preview: brief,
    trigger,
  });
});
$("delivery-developer").addEventListener("click", () => {
  $("delivery-developer").hidden = true;
  $("delivery-email").closest(".delivery-tabs").hidden = false;
  $("delivery-webhook").click();
  $("webhook-url").focus();
});
// The owner shortcut is for the site owner only: it appears with ?owner=1 in the address.
$("delivery-owner").hidden = !new URLSearchParams(location.search).has("owner");
function composeWorldBrief() {
  return composeBrief(
    {
      edition: "world",
      hours: 24,
      top_n: 5,
      ...(state.view === "briefing" && state.briefing.length && {
        pinned_ids: state.briefing.slice(0, 5).map(story => String(story.id)),
      }),
      persona: "executive",
      style: "executive",
    },
    true,
  );
}
$("world-preview").addEventListener("click", async (event) => {
  const trigger = event.currentTarget;
  if (await composeWorldBrief()) {
    openBuilder("preview", trigger);
    focusPreview();
  }
});
$("world-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const email = $("hero-email").value.trim(),
    subscribe = $("hero-subscribe").checked;
  const digest = await composeWorldBrief();
  if (!digest) return;
  $("preview-email").value = email;
  $("preview-subscribe").checked = subscribe;
  await beginDelivery({
    kind: "email",
    email,
    subscribe,
    statusId: "world-status",
    preview: digest,
  });
});
function download(content, type, filename) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const link = node("a");
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
$("copy").addEventListener("click", async () => {
  const markdown = state.digest.digest.markdown;
  try {
    await navigator.clipboard.writeText(markdown);
  } catch {
    const fallback = $("copy-fallback");
    fallback.value = markdown;
    fallback.hidden = false;
    fallback.focus();
    fallback.select();
    status("email-status", "Clipboard access was unavailable. Copy the selected Markdown manually.");
    return;
  }
  $("copy-fallback").hidden = true;
  status("email-status", "Markdown copied to your clipboard.");
});
$("download").addEventListener("click", () => {
  download(
    state.digest.digest.html,
    "text/html;charset=utf-8",
    "informa-ai.html",
  );
  status("email-status", "HTML downloaded.");
});
$("download-eml").addEventListener("click", () => {
  const html = state.digest.digest.html;
  const encoded = btoa(
    Array.from(new TextEncoder().encode(html), (byte) =>
      String.fromCharCode(byte),
    ).join(""),
  );
  const eml = `Subject: Informa AI Technology Brief\r\nMIME-Version: 1.0\r\nContent-Type: text/html; charset=UTF-8\r\nContent-Transfer-Encoding: base64\r\n\r\n${encoded.match(/.{1,76}/g).join("\r\n")}\r\n`;
  download(eml, "message/rfc822", "informa-ai.eml");
  status("email-status", "Email file downloaded. Open it in your email app.");
});
for (const mode of ["desktop", "mobile"])
  $(`preview-${mode}`).addEventListener("click", () => {
    $("preview").classList.toggle("preview-narrow", mode === "mobile");
    for (const peer of ["desktop", "mobile"])
      $(`preview-${peer}`).setAttribute("aria-pressed", String(peer === mode));
  });
$("preview-theme").addEventListener("click", () => {
  const dark = $("preview").classList.toggle("preview-dark");
  $("preview-theme").setAttribute("aria-pressed", String(dark));
  $("preview-theme").textContent = dark ? "Light preview" : "Dark preview";
});
for (const mode of ["email", "webhook"])
  $(`delivery-${mode}`).addEventListener("click", () => {
    state.delivery = mode;
    $("preview-send-form").hidden = mode !== "email";
    $("webhook-form").hidden = mode !== "webhook";
    for (const peer of ["email", "webhook"])
      $(`delivery-${peer}`).setAttribute("aria-pressed", String(peer === mode));
  });
let captchaLoader;
let mailVerification;
let mailBusy = false;
let mailOpener;
const deliveryButtons = ["send", "webhook-send", "delivery-owner", "builder-send"];
function toggleDeliveryButtons(disabled) {
  for (const id of deliveryButtons) $(id).disabled = disabled;
}
function mailStep(step) {
  for (const id of ["request-code", "verify-code", "send-brief", "owner-email-form"])
    $(id).hidden = id !== step;
  const owner = step === "owner-email-form";
  const destination = state.pending?.kind === "webhook" ? "your webhook" : "your inbox";
  $("mail-title").textContent = owner ? "Send to owner inbox" : step === "send-brief" ? "Deliver your brief" : "Verify your inbox";
  $("mail-explanation").textContent = owner
    ? "Delivery goes to the server owner’s configured inbox."
    : step === "request-code"
      ? "We’ll send a six-digit code to this address before delivering the brief to " + destination + "."
      : step === "verify-code"
        ? "Enter the code sent to " + state.pending?.email + ". It expires after 10 minutes."
        : "Your inbox is verified. Retry delivery to " + destination + ".";
}
function loadTurnstile() {
  if (window.turnstile) return Promise.resolve(window.turnstile);
  captchaLoader ??= new Promise((resolve, reject) => {
    const script = node("script");
    const fail = () => {
      clearTimeout(timer);
      delete window.onBriefTurnstileLoad;
      script.remove();
      captchaLoader = undefined;
      reject(new Error("The bot check could not load. Please try again."));
    };
    const timer = setTimeout(fail, 12000);
    window.onBriefTurnstileLoad = () => {
      if (typeof window.turnstile?.render !== "function") {
        fail();
        return;
      }
      clearTimeout(timer);
      delete window.onBriefTurnstileLoad;
      resolve(window.turnstile);
    };
    script.src =
      "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit&onload=onBriefTurnstileLoad";
    script.onerror = fail;
    document.head.append(script);
  });
  return captchaLoader;
}
async function verifyMailBrowser(signal) {
  const turnstile = await loadTurnstile();
  if (signal.aborted) return null;
  let widget, timer;
  try {
    return await new Promise((resolve, reject) => {
      const failed = () => {
        reject(new Error("The security check could not finish. Try sending the verification code again."));
        return true;
      };
      timer = setTimeout(failed, 90000);
      signal.addEventListener("abort", () => resolve(null), { once: true });
      widget = turnstile.render("#mail-captcha", {
        sitekey: state.mail.site_key,
        action: "verify_email",
        "response-field": false,
        retry: "never",
        "refresh-expired": "never",
        "refresh-timeout": "never",
        callback: resolve,
        "expired-callback": failed,
        "timeout-callback": failed,
        "unsupported-callback": failed,
        "error-callback": failed,
      });
    });
  } finally {
    clearTimeout(timer);
    if (widget != null) turnstile.remove(widget);
  }
}
async function performDelivery() {
  const pending = state.pending;
  if (!pending) throw new Error("Prepare a brief before sending.");
  const result = await jsonPost(
    pending.kind === "webhook" ? "/api/mail/workspace" : "/api/mail/send",
    pending.kind === "webhook"
      ? { preview_id: pending.preview.preview_id, url: pending.url }
      : {
          preview_id: pending.preview.preview_id,
          email: pending.email,
          subscribe: pending.subscribe,
          timezone,
        },
  ).catch((error) => {
    if (pending.kind !== "webhook" && [409, 502].includes(error.status))
      deliveryStatus.track(pending.preview.preview_id);
    throw error;
  });
  const message =
    result.message ||
    (pending.kind === "webhook"
      ? "Your webhook accepted the brief."
      : "Your brief was accepted for delivery.");
  const schedule = result.subscribed
    ? ` Daily delivery is enabled for 8 AM (${timezone}).`
    : "";
  status(pending.statusId, message + schedule);
  status("email-status", message + schedule);
  if (pending.kind !== "webhook") deliveryStatus.track(pending.preview.preview_id);
  state.pending = null;
  if ($("mail-dialog").open) $("mail-dialog").close();
  return result;
}
async function beginDelivery(pending) {
  if (state.pending || $("mail-dialog").open) return;
  mailOpener = pending.trigger || document.activeElement;
  state.pending = pending;
  toggleDeliveryButtons(true);
  status(pending.statusId, "Checking inbox verification…");
  try {
    state.mail = await request("/api/mail/config");
    renderCuriosity();
    if (!state.mail.enabled || !pending.preview?.preview_id) {
      throw new Error(
        "Email verification is currently unavailable. You can copy or download your brief.",
      );
    }
    if (
      state.mail.verified &&
      normalizeEmail(state.mail.verified_email) ===
        normalizeEmail(pending.email)
    ) {
      status(
        pending.statusId,
        pending.kind === "webhook"
          ? "Posting your brief…"
          : "Sending your brief…",
      );
      await performDelivery();
      return;
    }
    mailStep("request-code");
    $("mail-address").value = pending.email;
    status("mail-status", "");
    $("mail-dialog").showModal();
    $("mail-address").focus();
  } catch (error) {
    status(
      $("mail-dialog").open ? "mail-status" : pending.statusId,
      error.message,
      true,
    );
  } finally {
    if (!$("mail-dialog").open) {
      state.pending = null;
      toggleDeliveryButtons(false);
    }
  }
}
$("preview-send-form").addEventListener("submit", (event) => {
  event.preventDefault();
  beginDelivery({
    kind: "email",
    email: $("preview-email").value.trim(),
    subscribe: $("preview-subscribe").checked,
    statusId: "email-status",
    preview: state.digest,
    trigger: event.submitter,
  });
});
$("webhook-form").addEventListener("submit", (event) => {
  event.preventDefault();
  let url;
  try {
    url = new URL($("webhook-url").value.trim());
  } catch {}
  if (url?.protocol !== "https:" || url.username || url.password) {
    status("email-status", "Use an HTTPS webhook URL without embedded credentials.", true);
    $("webhook-url").focus();
    return;
  }
  beginDelivery({
    kind: "webhook",
    email: $("webhook-email").value.trim(),
    url: url.href,
    statusId: "email-status",
    preview: state.digest,
    trigger: event.submitter,
  });
});
$("delivery-owner").addEventListener("click", (event) => {
  if (state.pending || $("mail-dialog").open) return;
  mailOpener = event.currentTarget;
  mailStep("owner-email-form");
  status("mail-status", "");
  $("mail-dialog").showModal();
  $("owner-key").focus();
});
$("mail-close").addEventListener("click", () => $("mail-dialog").close());
$("mail-dialog").addEventListener("cancel", (event) => {
  if (mailBusy) event.preventDefault();
});
$("mail-dialog").addEventListener("close", () => {
  if ($("mail-dialog").open) return;
  mailVerification?.abort();
  $("mail-code").value = "";
  $("owner-key").value = "";
  if (state.pending) {
    if (state.pending.kind === "curiosity")
      status("curiosity-status", "Inbox verification was closed. Your card selection was not changed.");
    else status(state.pending.statusId, "Your brief is ready. Verify your email when you want to send it.");
    state.curiosityPendingScheduledId = "";
    state.pending = null;
  }
  toggleDeliveryButtons(false);
  if (mailOpener?.getClientRects().length && !mailOpener.disabled) mailOpener.focus({ preventScroll: true });
  mailOpener = null;
});
async function runMailAction(task, message) {
  if (mailBusy) return;
  mailBusy = true;
  const buttons = $("mail-dialog").querySelectorAll("button");
  for (const button of buttons) button.disabled = true;
  status("mail-status", message);
  try {
    await task();
  } catch (error) {
    status("mail-status", error.message, true);
  } finally {
    for (const button of buttons) button.disabled = false;
    mailBusy = false;
  }
}
function submitMail(event, task, message) {
  event.preventDefault();
  return runMailAction(task, message);
}
$("request-code").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (mailVerification || mailBusy || !$("mail-dialog").open || !state.pending) return;
  const verification = new AbortController();
  mailVerification = verification;
  const field = $("mail-address");
  const button = $("request-code").querySelector('button[type="submit"]');
  const email = field.value.trim();
  button.disabled = true;
  field.disabled = true;
  status("mail-status", "Completing the browser security check…");
  try {
    const token = await verifyMailBrowser(verification.signal);
    if (!token || verification.signal.aborted || !$("mail-dialog").open) return;
    await runMailAction(async () => {
      await jsonPost("/api/mail/challenge", {
        email,
        captcha: token,
      });
      if (state.pending) state.pending.email = email;
      field.value = email;
      mailStep("verify-code");
      $("mail-code").focus();
      status(
        "mail-status",
        "Check your inbox for the six-digit verification code.",
      );
    }, "Requesting verification code…");
  } catch (error) {
    if (!verification.signal.aborted && $("mail-dialog").open) status("mail-status", error.message, true);
  } finally {
    button.disabled = false;
    field.disabled = false;
    mailVerification = null;
  }
});
$("verify-code").addEventListener("submit", (event) =>
  submitMail(event, async () => {
    await jsonPost("/api/mail/verify", { code: $("mail-code").value });
    $("mail-code").value = "";
    if (state.pending?.kind === "curiosity") {
      state.mail = await request("/api/mail/config");
      const article = state.curiosityCards.find((item) => item.id === state.curiosityPendingScheduledId);
      const saved = article ? await setCuriosityScheduled(article, true) : false;
      state.curiosityPendingScheduledId = "";
      state.pending = null;
      $("mail-dialog").close();
      if (!article || saved) status("curiosity-status", article
        ? "Inbox verified and card saved for your scheduled brief."
        : "Inbox verified. Choose a card to include in your scheduled brief.");
      renderCuriosity();
      return;
    }
    mailStep("send-brief");
    status("mail-status", "Inbox verified. Sending your prepared brief…");
    await performDelivery();
  }, "Verifying code…"),
);
$("send-brief").addEventListener("submit", (event) =>
  submitMail(event, performDelivery, "Delivering your brief…"),
);
for (const id of ["different-email", "resend-code"])
  $(id).addEventListener("click", () => runMailAction(async () => {
    await jsonPost("/api/mail/logout", {});
    deliveryStatus.clear();
    $("mail-code").value = "";
    mailStep("request-code");
    $("mail-address").focus();
    if (id === "different-email") $("mail-address").select();
    status("mail-status", "");
  }, "Resetting verification…"));
$("owner-email-form").addEventListener("submit", (event) =>
  submitMail(event, async () => {
    const preview = state.pending?.preview || state.digest;
    if (!preview) throw new Error("Prepare a brief first.");
    const result = await request("/api/email", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${$("owner-key").value}`,
      },
      body: JSON.stringify({
        digest: preview.digest,
        signature: preview.signature,
        expires: preview.expires,
      }),
    });
    state.pending = null;
    $("owner-key").value = "";
    $("mail-dialog").close();
    status(
      "email-status",
      result.message || "The brief was accepted for delivery.",
    );
  }, "Sending to owner inbox…"),
);
function reflectTopic() {
  for (const button of $("topics").children)
    button.setAttribute("aria-pressed", String(button.dataset.topic === state.topic));
  for (const chip of document.querySelectorAll(".domain-chip"))
    chip.setAttribute("aria-pressed", String(chip.dataset.domain === state.topic));
  $("topic-mobile").value = state.topic === "all" ? "" : state.topic;
  $("outage-links").hidden = state.topic !== "outages";
}
function reflectFilters() {
  $("archive-search").hidden = !$("search").value.trim() || state.hours === 0 || state.view === "saved";
  reflectTopic();
  reflectWorkspace();
  for (const button of $("window-controls").children)
    button.setAttribute("aria-pressed", String(Number(button.dataset.hours) === state.hours));
  renderSourceFilters();
}
renderCoverageControls();
renderWorkspaceTopics();
restoreURL();
reflectFilters();
reflectSavedCount();
initSavedViews($("saved-views"), {
  onChange(views) {
    $("sidebar-saved-views").replaceChildren(...views.map((view, index) => {
      const button = node("button", "", view.name);
      button.type = "button";
      button.title = view.name;
      button.addEventListener("click", () => {
        if (state.view !== "feed") $("view-feed").click();
        $("saved-views-list").querySelectorAll(".saved-view-open")[index]?.click();
        closeWorkspaceMenu();
        $("reading-title").focus({ preventScroll: true });
      });
      return button;
    }));
    $("sidebar-save-view").textContent = views.length ? "+ Save current view" : "+ Create a monitoring view";
  },
  readView() {
    return new URLSearchParams(Object.entries(readingFilters()).filter(([key, value]) => value && (value !== "all" || key === "language")));
  },
  applyView(params) {
    clearTimeout(searchTimer);
    const url = new URL(location.href);
    for (const key of Object.keys(readingFilters())) {
      const value = params.get(key);
      if (value) url.searchParams.set(key, value);
      else url.searchParams.delete(key);
    }
    for (const key of ["source", "publisher"]) {
      const value = url.searchParams.get(key);
      const available = state.sources.some((source) => source.id === value || (key === "source" && source.source === value));
      if (value && state.sources.length && !available) url.searchParams.delete(key);
    }
    url.hash = "reading-room";
    history.pushState(null, "", url);
    restoreURL();
    reflectFilters();
    loadNews();
  },
});
setTab("build");
// Curiosity Cards hand off a reading list or a single card to the same brief selection.
async function addCuriosityToBrief(id, isList) {
  if (!(isList ? /^[a-z0-9-]{1,80}$/ : /^[A-Za-z0-9][A-Za-z0-9._:-]{0,95}$/).test(id)) return;
  const label = isList ? "reading list" : "Curiosity Card";
  try {
    let selection;
    try {
      const payload = await request(`/api/curiosity/${isList ? "collections" : "cards"}/${encodeURIComponent(id)}`);
      selection = isList ? payload.list : payload.card;
    } catch (error) {
      if (error?.status !== 404) throw error;
    }
    if (!selection) {
      status("pin-status", `That ${label} is no longer available.`, true);
      return;
    }
    const cards = isList ? selection.cards : [selection];
    let added = 0;
    let skipped = 0;
    for (const card of Array.isArray(cards) ? cards : []) {
      const key = String(card?.id || "");
      if (!key || state.pins.has(key)) continue;
      if (state.pins.size >= 10) { skipped += 1; continue; }
      state.pins.set(key, card);
      added += 1;
    }
    if (state.pins.size > Number($("article-count").value))
      $("article-count").value = state.pins.size <= 5 ? "5" : "10";
    renderPins();
    renderStories();
    renderCuriosity();
    openBuilder("build", $("nav-builder"));
    const message = added
      ? (isList ? `Added ${added} ${added === 1 ? "story" : "stories"} from “${selection.title}” to your brief.`
        : `Added “${selection.title}” to your brief.`)
      : (skipped ? "Your brief is full." : isList ? "This reading list is already in your brief." : "This card is already in your brief.");
    status("pin-status", skipped ? `${message} ${skipped} ${skipped === 1 ? "story" : "stories"} did not fit. A brief holds up to 10.` : message);
  } catch {
    status("pin-status", `The ${label} could not load. Try again from Curiosity Cards.`, true);
  }
}
function openWorkspaceAnchor() {
  const url = new URL(location.href);
  const { anchor, params } = workspaceFragment(url);
  const list = params.get("brief-list") || url.searchParams.get("brief-list");
  const card = params.get("brief-card") || url.searchParams.get("brief-card");
  if (list || card) {
    for (const key of ["brief-list", "brief-card"]) {
      url.searchParams.delete(key);
      params.delete(key);
    }
    setWorkspaceFragment(url, "composer", params);
    history.replaceState(history.state, "", url);
    syncURL();
    void addCuriosityToBrief(list || card, Boolean(list));
  }
  if (anchor === "composer" || list || card) openBuilder("build", $("nav-builder"));
  if (params.size && ["reading-room", "personalization"].includes(anchor))
    $(anchor).scrollIntoView({ block: "start" });
}
window.addEventListener("load", openWorkspaceAnchor, { once: true });
loadNews().then(() => openLinkedArticle());
loadHeadlines();
loadTrending();
const curiosityShelf = $("curiosity-spotlight");
if ("IntersectionObserver" in window) {
  const observer = new window.IntersectionObserver(([entry]) => {
    if (!entry.isIntersecting) return;
    observer.disconnect();
    void loadCuriosity();
  });
  observer.observe(curiosityShelf);
} else {
  void loadCuriosity();
}
deliveryStatus.restore();
window.addEventListener("hashchange", openWorkspaceAnchor);
window.addEventListener("popstate", () => {
  clearTimeout(searchTimer);
  restoreURL();
  reflectFilters();
  loadNews().then(() => openLinkedArticle());
});

for (const [id, type] of [["filter-high-signal", "reporting"], ["filter-articles", "article"], ["filter-releases", "release"]]) {
  $(id).addEventListener("click", () => {
    $("coverage").value = $("coverage").value === type ? "" : type;
    loadNews();
  });
}

$("mark-all-read").addEventListener("click", () => {
  readBatch = new Set(visibleStories().map(article => String(article.id)).filter(id => !readStories.has(id)));
  if (!readBatch.size) return;
  for (const id of readBatch) readStories.add(id);
  const persisted = persistReadStories();
  renderStories();
  $("read-action-notice").hidden = false;
  status("read-action-message", `${readBatch.size} ${readBatch.size === 1 ? "story" : "stories"} marked as read${persisted ? "." : " for this session."}`);
  $("undo-mark-read").focus({ preventScroll: true });
});
$("undo-mark-read").addEventListener("click", () => {
  for (const id of readBatch) readStories.delete(id);
  readBatch.clear();
  persistReadStories();
  $("read-action-notice").hidden = true;
  renderStories();
  status("story-action-status", "Previous reading status restored.");
  ($("mark-all-read").hidden ? $("reading-title") : $("mark-all-read")).focus({ preventScroll: true });
});

function publishedExcerpt(article) {
  if (article.summary_basis === "headline_only" || article.has_excerpt === false) return "";
  return (article.cleanSummary || article.description || article.summary || "").trim();
}

function storyMarkdown(article) {
  const href = externalLink(article.sourceUrl || article.url, "").getAttribute("href");
  const publisher = article.sourceName || article.publisher || "Source";
  const lines = [`## ${article.title}`, `Publisher: ${publisher}`];
  if (href) lines.push(`Source: <${href}>`);
  const excerpt = publishedExcerpt(article);
  if (excerpt) lines.push("", excerpt);
  const why = deriveWhyItMatters(article);
  if (why) lines.push("", `Why it matters: ${why}`);
  const takeaway = deriveKeyTakeaway(article);
  if (takeaway) lines.push(`Key takeaway: ${takeaway}`);
  return lines.join("\n");
}

$("export-saved-md").addEventListener("click", () => {
  if (!saved.size) return;
  download(
    ["# Informa AI saved stories", ...[...saved.values()].reverse().map(storyMarkdown)].join("\n\n"),
    "text/markdown;charset=utf-8",
    "informa-ai-saved-stories.md",
  );
  status("story-action-status", `Exported ${saved.size} saved stories.`);
});

$("pin-all-saved").addEventListener("click", () => {
  const newPins = [...saved.values()].reverse()
    .filter((article) => !state.pins.has(String(article.id))).slice(0, 10 - state.pins.size);
  for (const article of newPins) state.pins.set(String(article.id), article);
  if (state.pins.size > Number($("article-count").value))
    $("article-count").value = state.pins.size <= 5 ? "5" : "10";
  renderPins();
  renderStories();
  status("story-action-status", newPins.length ? `Pinned ${newPins.length} saved stories. ${state.pins.size} of 10 pins in use.` :
    state.pins.size === 10 ? "All 10 pin slots are in use." : "Your saved stories are already pinned.");
});

const dossier = { article: null, articles: [], index: 0, trigger: null, openerId: "", controller: null };
const storyQuestion = createStoryQuestion(request, () => ({ article: dossier.article, coverage: dossier.coverage || [] }), externalLink);
const quickStoryActions = document.querySelector(".story-quick-actions");
for (const id of ["dossier-share-btn", "dossier-pin-btn", "dossier-follow-story"])
  quickStoryActions.append($(id));

function syncFollowActions() {
  if (!dossier.article) return;
  const article = dossier.article;
  const followingStory = followedStories().includes(dossier.developmentId);
  $("dossier-follow-story").hidden = !dossier.developmentId;
  const development = developmentLink(dossier.developmentId);
  $("dossier-development").hidden = !development;
  if (development) $("dossier-development").href = development;
  $("dossier-follow-story").textContent = followingStory ? "Following story" : "Follow story";
  $("dossier-follow-story").setAttribute("aria-pressed", String(followingStory));
  const followed = preferences.follows("authors", article.author_key);
  $("dossier-follow-author").hidden = !article.author_key;
  $("dossier-follow-author").textContent = followed ? "Following author" : "Follow author";
  $("dossier-follow-author").setAttribute("aria-pressed", String(followed));
  const publication = preferences.follows("sources", article.source_id || article.source);
  $("dossier-follow-publication").textContent = publication ? "Following publication" : "Follow publication";
  $("dossier-follow-publication").setAttribute("aria-pressed", String(publication));
}

function renderDossierLinks(id, stories) {
  $(id).replaceChildren(...stories.map((story) => {
    const button = node("button", "related-story");
    button.type = "button";
    const title = node("strong", "", story.title);
    title.lang = story.language || "";
    title.dir = story.language === "ar" ? "rtl" : "auto";
    button.append(title, node("span", "", `${story.publisher} · ${relativeTime(story.published_at, story.publication_date_precision)}`));
    if (story.related_reason) button.append(node("span", "related-reason", story.related_reason));
    button.addEventListener("click", () => {
      const existing = dossier.articles.findIndex((item) => item.id === story.id);
      if (existing < 0) dossier.articles.push(story);
      dossier.index = existing < 0 ? dossier.articles.length - 1 : existing;
      renderDossier();
      $("dossier-title").focus({ preventScroll: true });
    });
    return button;
  }));
  $(`${id}-section`).hidden = !stories.length;
}

async function loadArticleDetails(article, details) {
  dossier.controller?.abort();
  const controller = dossier.controller = new AbortController();
  dossier.coverage = [];
  renderDossierLinks("dossier-related", []);
  renderDossierLinks("dossier-matches", []);
  try {
    const data = details || await request(`/api/articles/${encodeURIComponent(article.id)}`, { signal: controller.signal });
    if (dossier.controller !== controller || dossier.article?.id !== article.id) return;
    Object.assign(article, { author: data.article.author, author_key: data.article.author_key,
      author_url: data.article.author_url, reading_access: data.article.reading_access });
    preferences.update({ articles: [data.article] });
    syncFollowActions();
    $("dossier-reading-access").textContent = data.article.reading_access?.label || "Publisher excerpt";
    $("dossier-reading-notice").textContent = data.reading_notice;
    const highlights = data.summary?.highlights || [];
    $("dossier-highlights").hidden = !highlights.length;
    $("dossier-highlights-basis").textContent = data.summary?.limited_source ?
      "Selected sentences from the publisher excerpt" : "Selected sentences from the article shared with permission";
    $("dossier-highlights-list").replaceChildren(...highlights.map((text) => {
      const line = node("li", "", text);
      line.lang = data.article.language || "";
      line.dir = "auto";
      return line;
    }));
    $("dossier-indexed-by").textContent = (data.also_indexed_by || []).map((entry) => entry.label).join(", ");
    $("dossier-indexed-by-row").hidden = !$("dossier-indexed-by").textContent;
    const references = (data.article.references || []).filter((reference) => reference.url !== data.article.url);
    $("dossier-references").hidden = !references.length;
    $("dossier-reference-list").replaceChildren(...references.map((reference) => {
      const line = node("li");
      line.append(externalLink(reference.url, reference.label));
      return line;
    }));
    const body = $("dossier-full-body");
    body.replaceChildren();
    body.hidden = !data.reading?.html;
    if (data.reading?.html) {
      body.append(node("h3", "dossier-section-title", "Full article"),
        node("p", "dossier-reading-notice", `Shared with permission · ${data.reading.attribution}`),
        ...readingContent(data.reading.html));
    }
    dossier.coverage = data.coverage || [];
    dossier.developmentId = data.development_id || null;
    syncFollowActions();
    const coverageIds = new Set(dossier.coverage.map((story) => story.id));
    renderDossierLinks("dossier-matches", dossier.coverage);
    renderDossierLinks("dossier-related", (data.related || []).filter((story) => !coverageIds.has(story.id)));
  } catch (error) {
    if (error.name !== "AbortError" && dossier.article?.id === article.id)
      status("dossier-feedback", "Related coverage could not be loaded. The original source remains available.");
  }
}

async function openLinkedArticle() {
  const id = new URLSearchParams(location.search).get("article");
  if (!id || $("dossier-drawer").open) return;
  const local = [...state.articles, ...state.recommendations, ...saved.values()].find((article) => article.id === id);
  if (local) return openDossier(local, $("cmd-palette-btn"));
  try {
    const data = await request(`/api/articles/${encodeURIComponent(id)}`);
    if (new URLSearchParams(location.search).get("article") === id)
      openDossier(data.article, $("cmd-palette-btn"), data);
  } catch (error) {
    status("news-status", error.message, true);
  }
}

let evidenceOpenId = 0;
async function openVisitEvidence(id, trigger) {
  const opening = ++evidenceOpenId;
  const details = await request(`/api/articles/${encodeURIComponent(id)}`);
  if (opening !== evidenceOpenId || state.view !== "catchup" || !trigger.isConnected) return;
  if (!details.article) throw new Error("This report is no longer in the archive.");
  openDossier(details.article, trigger, details);
}

function openDossier(article, trigger, details) {
  if (!article || $("dossier-drawer").open) return;
  dossier.trigger = trigger;
  dossier.openerId = String(article.id);
  dossier.articles = visibleStories().slice();
  dossier.index = dossier.articles.findIndex((story) => String(story.id) === String(article.id));
  if (dossier.index < 0) {
    dossier.articles = [article];
    dossier.index = 0;
  }
  renderDossier(details);
  $("dossier-drawer").showModal();
  countUse("story_dossier", "open");
  readerMilestone("first_story");
  $("dossier-title").focus({ preventScroll: true });
}

function renderDossier(details) {
  storyQuestion.reset();
  resetEnglishPreview();
  dossier.developmentId = null;
  $("dossier-references").hidden = true;
  const article = dossier.article = dossier.articles[dossier.index];
  $("dossier-impact").replaceChildren(impactPanel(article.id));
  markAsRead(article.id);
  if (state.view === "briefing") renderBriefingProgress();
  const topic = article.category || article.topic;
  const coverage = article.kind === "video" ? "Creator video" : article.kind === "podcast" ? "Podcast episode" : article.content_format === "newsletter" ? "Newsletter article" : state.coverageTypes[article.coverage] || coverageLabels[article.coverage];
  const publisher = article.sourceName || article.publisher || "Original source";
  const region = publisherRegion(article);
  const timestamp = article.publishedAt || article.published_at;
  const href = externalLink(article.original_url || article.sourceUrl || article.url, "").getAttribute("href");
  const summary = publishedExcerpt(article);
  const basis = article.summary_basis === "ai_feed_summary" ? "AI summary of publisher feed" : "Publisher excerpt";

  $("dossier-index").textContent = `Story ${dossier.index + 1} of ${dossier.articles.length}`;
  $("dossier-prev").disabled = dossier.index === 0;
  $("dossier-next").disabled = dossier.index === dossier.articles.length - 1;
  $("dossier-topic").textContent = state.topics[topic] || article.topic_label || "Technology";
  $("dossier-topic").className = `source-badge ${Object.hasOwn(state.topics, topic) ? topic : ""}`;
  $("dossier-coverage").textContent = coverage || "";
  $("dossier-coverage").hidden = !coverage;
  $("dossier-reading-access").textContent = article.reading_access?.label || (article.has_excerpt ? "Publisher excerpt" : "Headline & link");
  $("dossier-contribute").href = `/contribute.html?article=${encodeURIComponent(article.id)}`;
  $("dossier-research").href = `/research.html?article=${encodeURIComponent(article.id)}`;
  syncFollowActions();

  $("dossier-title").textContent = article.title;
  $("dossier-title").lang = article.language || "";
  $("dossier-title").dir = article.language === "ar" ? "rtl" : "auto";
  $("dossier-source-mark").textContent = publisher.replace(/^The\s+/i, "").slice(0, 1).toUpperCase();
  $("dossier-publisher").textContent = publisher;
  $("dossier-provenance").textContent = originalLanguage(article.language);
  $("dossier-author").textContent = article.author ? `By ${article.author}` : "";
  $("dossier-author").hidden = !article.author;
  $("dossier-tags").replaceChildren(...(article.subjects || []).filter((id) => subjectLabels[id]).map((id) => {
    const link = node("a", "meta-pill", subjectLabels[id]);
    link.href = `/?${new URLSearchParams({ subject: id, window: "7d" })}#reading-room`;
    return link;
  }));
  const discussion = externalLink(article.discussion_url, "").getAttribute("href");
  $("dossier-discussion").hidden = !discussion;
  if (discussion) $("dossier-discussion").href = discussion;
  else $("dossier-discussion").removeAttribute("href");
  $("dossier-time").textContent = timestamp ? relativeTime(timestamp, article.publication_date_precision) : "";
  $("dossier-time").dateTime = timestamp || "";
  $("dossier-time").title = article.publication_date_precision ? $("dossier-time").textContent : timestamp ? readableTime(timestamp) : "";
  $("dossier-external-link").hidden = !href;
  if (href) $("dossier-external-link").href = href;
  else $("dossier-external-link").removeAttribute("href");

  $("dossier-basis").textContent = summary ? basis : "Headline only";
  $("dossier-summary").textContent = summary || "Open the original publication for details.";
  $("dossier-reading-notice").textContent = summary ?
    "Publisher-supplied excerpt. Read the original for the complete article, images, and any subscriber content." :
    "Headline and source link only. The full article has not been retrieved or summarized.";
  $("dossier-summary").lang = summary && article.summary_basis !== "ai_feed_summary" ?
    article.excerpt_language && article.excerpt_language !== "und" ? article.excerpt_language : article.language || "" : "";
  $("dossier-summary").dir = "auto";
  $("dossier-translate").hidden = !globalThis.Translator?.create ||
    !previewSegments(article, summary).some(({ text, language }) => text && language && language !== "en");
  $("dossier-full-body").hidden = true;
  $("dossier-full-body").replaceChildren();
  $("dossier-highlights").hidden = true;
  $("dossier-highlights").open = false;
  $("dossier-highlights-list").replaceChildren();
  $("dossier-indexed-by-row").hidden = true;
  $("dossier-indexed-by").textContent = "";
  const effectiveWhy = deriveWhyItMatters(article);
  $("dossier-why-section").hidden = !effectiveWhy;
  $("dossier-why-text").textContent = effectiveWhy || "";
  const effectiveTakeaway = deriveKeyTakeaway(article);
  $("dossier-takeaways-section").hidden = !effectiveTakeaway;
  $("dossier-takeaways-list").replaceChildren(...(effectiveTakeaway ? [node("li", "", effectiveTakeaway)] : []));
  $("dossier-audit-url").textContent = href ? new URL(href).hostname : "Unavailable";
  $("dossier-audit-region").textContent = region || "Unspecified";
  $("dossier-topic-link").hidden = !Object.hasOwn(state.topics, topic);
  $("dossier-topic-link").href = `/?${new URLSearchParams({ topic, window: "7d" })}#reading-room`;
  status("dossier-feedback", "");
  syncDossierActions();
  $("dossier-drawer").querySelector(".dossier-body").scrollTop = 0;
  const url = new URL(location.href);
  url.searchParams.set("article", article.id);
  history.replaceState(null, "", url);
  loadArticleDetails(article, details);
}

function syncDossierActions() {
  if (!dossier.article) return;
  const isPinned = state.pins.has(String(dossier.article.id));
  const isSaved = saved.has(String(dossier.article.id));
  $("dossier-pin-btn").setAttribute("aria-pressed", String(isPinned));
  $("dossier-save-btn").setAttribute("aria-pressed", String(isSaved));
  $("dossier-pin-btn").textContent = isPinned ? "Pinned" : "Pin to my email";
  $("dossier-save-btn").textContent = isSaved ? "Saved" : "Save story";
  syncDossierAudio();
}

function moveDossier(offset) {
  const next = dossier.index + offset;
  if (next < 0 || next >= dossier.articles.length) return;
  dossier.index = next;
  renderDossier();
  $("dossier-title").focus({ preventScroll: true });
}

let englishPreviewController;

function resetEnglishPreview() {
  englishPreviewController?.abort();
  englishPreviewController = null;
  const button = $("dossier-translate");
  button.disabled = false;
  button.textContent = "Show English preview";
  button.setAttribute("aria-expanded", "false");
  $("dossier-translation-status").textContent = "";
  $("dossier-english-preview").hidden = true;
  $("dossier-english-preview").replaceChildren();
}

$("dossier-translate").addEventListener("click", async () => {
  const article = dossier.article;
  const translator = globalThis.Translator;
  if (!article || !translator?.create) return;
  const button = $("dossier-translate");
  const feedback = $("dossier-translation-status");
  const panel = $("dossier-english-preview");
  const show = (visible) => {
    panel.hidden = !visible;
    button.textContent = visible ? "Hide English preview" : "Show English preview";
    button.setAttribute("aria-expanded", String(visible));
  };
  if (panel.hasChildNodes()) {
    show(panel.hidden);
    feedback.textContent = "";
    return;
  }
  const controller = englishPreviewController = new AbortController();
  button.disabled = true;
  feedback.textContent = "Preparing English preview…";
  try {
    const segments = await translatePreview(previewSegments(article, publishedExcerpt(article)), {
      translator, signal: controller.signal,
    });
    if (controller.signal.aborted) return;
    const copy = segments.flatMap(({ text, language }, index) => {
      if (!text || language !== "en") return [];
      const element = node(index === 0 ? "h4" : "p", "dossier-text", text);
      element.lang = "en";
      return element;
    });
    panel.replaceChildren(node("p", "dossier-reading-notice", "Machine-translated preview"), ...copy);
    show(true);
    feedback.textContent = "English preview ready.";
  } catch {
    if (controller.signal.aborted) return;
    feedback.textContent = "English preview is unavailable on this device. You can still open the publisher’s article.";
  } finally {
    if (!controller.signal.aborted) button.disabled = false;
  }
});

$("dossier-close").addEventListener("click", () => $("dossier-drawer").close());
$("dossier-drawer").addEventListener("close", () => {
  storyQuestion.reset();
  resetEnglishPreview();
  dossier.controller?.abort();
  if ($("hide-read").getAttribute("aria-pressed") === "true" && state.view !== "saved" ||
      state.view === "saved" && $("saved-read-filter").value !== "all") renderStories();
  const url = new URL(location.href);
  url.searchParams.delete("article");
  history.replaceState(null, "", url);
  const fallback = $("stories").querySelector(`[data-story-card-id="${CSS.escape(dossier.openerId)}"] .card-dossier-btn`) ||
    (state.view === "saved" ? $("saved-search") : $("reading-title"));
  const trigger = dossier.trigger?.isConnected && dossier.trigger.getClientRects().length ? dossier.trigger : fallback;
  (trigger || $("cmd-palette-btn")).focus({ preventScroll: true });
  dossier.article = null;
  dossier.articles = [];
  dossier.trigger = null;
});
$("dossier-drawer").addEventListener("keydown", (event) => {
  if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || event.isComposing) return;
  if (event.target instanceof HTMLElement && (event.target.isContentEditable || event.target.closest("input, textarea, select"))) return;
  if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
    event.preventDefault();
    moveDossier(event.key === "ArrowLeft" ? -1 : 1);
  }
});
$("dossier-prev").addEventListener("click", () => moveDossier(-1));
$("dossier-next").addEventListener("click", () => moveDossier(1));
$("dossier-follow-author").addEventListener("click", () => {
  status("dossier-feedback", preferences.toggleAuthor(dossier.article));
  syncFollowActions();
});
$("dossier-follow-publication").addEventListener("click", () => {
  status("dossier-feedback", preferences.togglePublication(dossier.article));
  syncFollowActions();
});
$("dossier-follow-story").addEventListener("click", () => {
  if (!dossier.developmentId) return;
  try {
    const active = !followedStories().includes(dossier.developmentId);
    saveStoryFollow(dossier.developmentId, active);
    syncFollowActions();
    status("dossier-feedback", active ? "Story followed in your Research Desk. Save your Tech Radar to your verified inbox to include it in email catch-ups." : "Story removed from your followed list.");
  } catch (error) {
    status("dossier-feedback", error.message === "You can follow up to 40 stories." ? error.message : "Following could not be saved in this browser.", true);
  }
});
window.addEventListener("storage", () => { if (dossier.article) syncFollowActions(); });
$("dossier-coverage-brief").addEventListener("click", () => {
  if (!dossier.article || !dossier.coverage.length) return;
  const newPins = [dossier.article, ...dossier.coverage].filter((story) => !state.pins.has(String(story.id)));
  if (state.pins.size + newPins.length > 10) {
    status("dossier-feedback", "Free up pin slots in your brief to add this coverage.", true);
    return;
  }
  for (const story of newPins) state.pins.set(String(story.id), story);
  if (state.pins.size > Number($("article-count").value))
    $("article-count").value = state.pins.size <= 5 ? "5" : "10";
  renderPins();
  renderStories();
  $("dossier-drawer").close();
  openBuilder("build", $("nav-builder"));
  status("pin-status", `${state.pins.size} stories pinned for your email.`);
});
$("dossier-pin-btn").addEventListener("click", () => {
  if (!state.pins.has(String(dossier.article.id)) && state.pins.size >= 10) {
    status("dossier-feedback", "All 10 pin slots are in use.", true);
    return;
  }
  togglePin(dossier.article);
  syncDossierActions();
});
$("dossier-save-btn").addEventListener("click", () => {
  if (!saved.has(String(dossier.article.id)) && saved.size >= 100) {
    status("dossier-feedback", "You can keep up to 100 saved stories.", true);
    return;
  }
  toggleSaved(dossier.article);
  syncDossierActions();
});
$("dossier-copy-btn").addEventListener("click", async () => {
  const article = dossier.article;
  try {
    await navigator.clipboard.writeText(storyMarkdown(article));
    if (dossier.article === article) status("dossier-feedback", "Copied story as Markdown.");
  } catch {
    if (dossier.article === article) status("dossier-feedback", "Clipboard access was unavailable.", true);
  }
});
$("dossier-share-btn")?.addEventListener("click", async () => {
  const article = dossier.article;
  if (!article) return;
  const href = `${location.origin}/?article=${encodeURIComponent(article.id)}#reading-room`;
  const title = article.title;
  if (navigator.share) {
    try {
      await navigator.share({ title, url: href });
      if (dossier.article === article) status("dossier-feedback", "Story shared.");
      return;
    } catch (err) {
      if (err.name === "AbortError") return;
    }
  }
  try {
    await navigator.clipboard.writeText(href);
    if (dossier.article === article) status("dossier-feedback", "Story link copied to clipboard.");
  } catch {
    if (dossier.article === article) status("dossier-feedback", "Clipboard access was unavailable.", true);
  }
});
$("dossier-font-btn")?.addEventListener("click", () => {
  const isLarge = $("dossier-summary").classList.toggle("large-reading-text");
  $("dossier-why-text")?.classList.toggle("large-reading-text", isLarge);
  $("dossier-full-body")?.classList.toggle("large-reading-text", isLarge);
  $("dossier-font-btn").setAttribute("aria-pressed", String(isLarge));
  status("dossier-feedback", isLarge ? "Reading font enlarged." : "Standard font size.");
});

const audio = { playlist: [], index: 0, origin: null, utterance: null, timer: null, status: "", generation: 0 };
const speechAvailable = Boolean(window.speechSynthesis) && typeof window.SpeechSynthesisUtterance === "function";

function syncDossierAudio() {
  const current = audio.playlist[audio.index];
  const isActive = Boolean(dossier.article && current && String(dossier.article.id) === String(current.id) &&
    ["starting", "playing", "paused"].includes(audio.status));
  $("dossier-listen-btn").hidden = !speechAvailable;
  $("dossier-listen-btn").textContent = isActive ? (audio.status === "paused" ? "Resume" : "Pause") : "Listen";
  $("dossier-listen-btn").disabled = isActive && audio.status === "starting";
  $("dossier-stop-btn").hidden = !isActive;
}

function renderAudio() {
  const article = audio.playlist[audio.index];
  $("audio-player-bar").hidden = !article;
  $("audio-story-title").textContent = article?.title || "";
  $("audio-story-title").lang = article?.language || "";
  const labels = { starting: "Starting audio", playing: "Playing", paused: "Paused",
    error: "Narration is unavailable for this story" };
  $("audio-status").textContent = article && labels[audio.status] ?
    `${labels[audio.status]}${audio.playlist.length > 1 ? ` · ${audio.index + 1} of ${audio.playlist.length}` : ""}` : "";
  $("audio-prev-btn").hidden = $("audio-next-btn").hidden = audio.playlist.length < 2;
  $("audio-prev-btn").disabled = audio.index === 0;
  $("audio-next-btn").disabled = audio.index >= audio.playlist.length - 1;
  $("audio-play-pause-btn").hidden = audio.status === "error";
  $("audio-play-pause-btn").disabled = audio.status === "starting";
  $("audio-play-pause-btn").textContent = audio.status === "paused" ? "Resume" : "Pause";
  syncDossierAudio();
}

function cancelSpeech() {
  clearTimeout(audio.timer);
  audio.utterance = null;
  if (audio.element) {
    audio.element.pause();
    audio.element = null;
  }
  window.speechSynthesis?.cancel();
}

// Previously published brief clips remain playable through the archived audio manifests.
let narratedStories = null;
async function narratedClips() {
  if (!narratedStories || Date.now() - narratedStories.at > 10 * 60_000) {
    narratedStories = { at: Date.now(), clips: await storyClips().catch(() => new Map()) };
  }
  return narratedStories.clips;
}

function playStoryClip(index, url, fallback) {
  const element = new Audio(url);
  audio.element = element;
  const current = () => audio.element === element;
  element.addEventListener("playing", () => {
    if (!current()) return;
    clearTimeout(audio.timer);
    audio.status = "playing";
    renderAudio();
  });
  element.addEventListener("ended", () => {
    if (!current()) return;
    audio.element = null;
    if (audio.index + 1 < audio.playlist.length) speakStory(audio.index + 1);
    else stopAudio();
  });
  const failed = () => {
    if (!current()) return;
    audio.element = null;
    fallback();
  };
  element.addEventListener("error", failed);
  element.play()?.catch?.(failed);
}

function stopAudio() {
  const currentFocus = document.activeElement;
  const restoreFocus = $("audio-player-bar").contains(currentFocus);
  const stoppedInDossier = currentFocus === $("dossier-stop-btn");
  audio.generation++;
  cancelSpeech();
  audio.playlist = [];
  audio.status = "";
  renderAudio();
  if (stoppedInDossier) $("dossier-listen-btn").focus();
  if (restoreFocus) {
    const trigger = audio.origin?.getClientRects().length ? audio.origin : $("cmd-palette-btn");
    trigger.focus({ preventScroll: true });
  }
}

function speakStory(index) {
  cancelSpeech();
  audio.index = index;
  const article = audio.playlist[index];
  audio.status = "starting";
  renderAudio();
  const clip = audio.clips?.get(String(article.id));
  if (clip) {
    audio.timer = setTimeout(() => speakStoryWithBrowser(article), 9_000);
    playStoryClip(index, clip, () => speakStoryWithBrowser(article));
    return;
  }
  speakStoryWithBrowser(article);
}

function speakStoryWithBrowser(article) {
  cancelSpeech();
  if (!speechAvailable) {
    audio.status = "error";
    renderAudio();
    return;
  }
  const excerpt = publishedExcerpt(article);
  const publisher = article.sourceName || article.publisher;
  const utterance = new SpeechSynthesisUtterance([article.title, publisher, excerpt].filter(Boolean).join(". "));
  utterance.lang = article.language || document.documentElement.lang;
  utterance.voice = pickVoice(window.speechSynthesis.getVoices(), utterance.lang);
  utterance.rate = 0.97;
  audio.utterance = utterance;
  audio.status = "starting";
  renderAudio();

  function fail() {
    if (audio.utterance !== utterance) return;
    cancelSpeech();
    audio.status = "error";
    renderAudio();
    if (dossier.article && String(dossier.article.id) === String(article.id)) {
      status("dossier-feedback", "Your browser could not narrate this story. A speech voice may be unavailable.", true);
      $("dossier-listen-btn").focus();
    }
  }

  audio.timer = setTimeout(fail, 9_000);
  utterance.onstart = () => {
    if (audio.utterance !== utterance) return;
    clearTimeout(audio.timer);
    audio.status = "playing";
    renderAudio();
  };
  utterance.onend = () => {
    if (audio.utterance !== utterance) return;
    if (audio.index + 1 < audio.playlist.length) speakStory(audio.index + 1);
    else stopAudio();
  };
  utterance.onerror = fail;
  try {
    window.speechSynthesis.speak(utterance);
  } catch {
    fail();
  }
}

async function startAudio(articles, trigger) {
  const playlist = articles.filter((article) => article?.title);
  if (!playlist.length) return;
  const generation = ++audio.generation;
  audio.playlist = playlist;
  audio.origin = trigger;
  audio.index = 0;
  audio.status = "starting";
  renderAudio();
  audio.clips = await narratedClips();
  if (generation !== audio.generation) return; // Stopped or replaced while the clips were loading.
  speakStory(0);
}

function toggleAudioPause() {
  if (audio.status === "paused") {
    if (audio.element) audio.element.play()?.catch?.(() => {});
    else window.speechSynthesis.resume();
    audio.status = "playing";
  } else if (audio.status === "playing") {
    if (audio.element) audio.element.pause();
    else window.speechSynthesis.pause();
    audio.status = "paused";
  }
  renderAudio();
}

$("dossier-listen-btn").addEventListener("click", (event) => {
  const article = dossier.article;
  if (String(audio.playlist[audio.index]?.id) === String(article.id) && ["playing", "paused"].includes(audio.status)) {
    toggleAudioPause();
  } else {
    status("dossier-feedback", "");
    startAudio([article], event.currentTarget);
  }
});
$("dossier-stop-btn").addEventListener("click", stopAudio);
$("audio-play-pause-btn").addEventListener("click", toggleAudioPause);
$("audio-stop-btn").addEventListener("click", stopAudio);
$("audio-prev-btn").addEventListener("click", () => { if (audio.index > 0) speakStory(audio.index - 1); });
$("audio-next-btn").addEventListener("click", () => { if (audio.index + 1 < audio.playlist.length) speakStory(audio.index + 1); });

$("world-audio-btn").hidden = !speechAvailable;
$("world-audio-btn").addEventListener("click", async (event) => {
  const button = event.currentTarget;
  const generation = ++audio.generation;
  button.disabled = true;
  status("world-status", "Preparing today's audio brief…");
  try {
    const result = await jsonPost("/api/digest", { edition: "world", hours: 24, top_n: 5 });
    if (generation !== audio.generation) return;
    startAudio(result.digest.articles, button);
    status("world-status", "");
  } catch (error) {
    if (generation === audio.generation) status("world-status", error.message || "Audio brief unavailable. Try again.", true);
  } finally {
    if (generation !== audio.generation && $("world-status").textContent === "Preparing today's audio brief…")
      status("world-status", "");
    button.disabled = false;
  }
});

const commandInput = $("command-input");
let commandItems = [];
let commandIndex = 0;

function openFeedCommand(configure) {
  if (state.view !== "feed") $("view-feed").click();
  configure();
  reflectFilters();
  loadNews();
  $("search").focus({ preventScroll: true });
  $("reading-room").scrollIntoView({ block: "start", behavior: "instant" });
}

function listCommands() {
  const actions = [
    { label: "Open Research Desk", run: () => { location.href = "/research.html"; } },
    { label: "Email me the news (build a brief)", run: () => $("nav-builder").click() },
    { label: "Read the daily briefing", run: () => $("view-briefing").click() },
    { label: "Catch up since your last visit", run: () => {
      $("view-catchup").click();
      $("reading-title").focus({ preventScroll: true });
      $("reading-room").scrollIntoView({ block: "start", behavior: "instant" });
    } },
    { label: "Preview the Global Top 5", run: () => $("world-preview").click() },
    { label: "Email the Global Top 5", run: () => {
      $("view-briefing").click();
      $("world-form").closest("details").open = true;
      $("hero-email").focus();
    } },
    { label: "Switch to For You recommendations", run: () => {
      $("view-for-you").click();
      $("reading-title").focus({ preventScroll: true });
      $("reading-room").scrollIntoView({ block: "start", behavior: "instant" });
    }},
    { label: "Browse saved stories", run: () => {
      $("view-saved").click();
      $("reading-title").focus({ preventScroll: true });
      $("reading-room").scrollIntoView({ block: "start", behavior: "instant" });
    }},
    { label: "Browse sources", run: () => { location.href = "/sources.html"; } },
    { label: "Switch between light and dark", run: () => {
      const theme = $("site-theme");
      theme.value = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      theme.dispatchEvent(new Event("change"));
    }},
    { label: "Browse independent reporting", run: () => openFeedCommand(() => { $("coverage").value = "reporting"; }) },
  ];
  if (saved.size) actions.push({ label: "Export saved stories as Markdown", run: () => $("export-saved-md").click() });
  if (speechAvailable && !$("world-audio-btn").disabled) {
    actions.push({ label: "Listen to the Global Top 5", run: () => $("world-audio-btn").click() });
  }
  const topics = Object.entries(state.topics).map(([id, label]) => ({
    label, run: () => openFeedCommand(() => { state.topic = id; }),
  }));
  const regions = Object.entries(state.regions).map(([id, label]) => ({
    label, run: () => openFeedCommand(() => { $("region").value = id; }),
  }));
  const layouts = [
    { label: "Show story cards", run: () => setLayout("cards", true) },
    { label: "Show compact story list", run: () => setLayout("list", true) },
  ];
  const commands = [["Actions", actions], ["Layout", layouts], ["Topics", topics], ["Publisher regions", regions]];
  if (state.trending?.length) {
    const trendingCommands = state.trending.map((item) => ({
      label: `#${item.tag} (${item.count} stories)`,
      run: () => openFeedCommand(() => {
        $("search").value = item.query || item.tag;
        state.searching = true;
      }),
    }));
    commands.splice(3, 0, ["Trending topics", trendingCommands]);
  }
  return commands;
}

function normalizeCommand(value) {
  return value.normalize("NFKD").replace(/\p{Diacritic}/gu, "").toLowerCase();
}

function renderCommandResults(query) {
  const terms = normalizeCommand(query).split(/\s+/).filter(Boolean);
  const matches = (label) => terms.every((term) => normalizeCommand(label).includes(term));
  const groups = listCommands().map(([group, items]) => [group, items.filter((item) => matches(`${group} ${item.label}`))]);
  if (query) {
    const stories = visibleStories().filter((article) => matches(article.title)).slice(0, 5).map((article) => ({
      label: article.title, language: article.language, run: () => openDossier(article, $("cmd-palette-btn")),
    }));
    groups.unshift(["Current stories", stories]);
    groups.push(["Archive", [{ label: `Search all stories for “${query}”`, run: () => openFeedCommand(() => {
      state.topic = state.source = "all";
      state.publisher = "";
      for (const id of ["region", "publisher", "coverage", "language"]) $(id).value = "";
      $("kind").value = "all";
      $("sort").value = "relevance";
      $("search").value = query;
      state.hours = 168;
    }) }]]);
  }

  const results = $("command-results");
  results.replaceChildren();
  commandItems = [];
  for (const [name, items] of groups) {
    if (!items.length) continue;
    const group = node("div");
    group.setAttribute("role", "group");
    group.setAttribute("aria-label", name);
    const heading = node("p", "command-group-heading", name);
    heading.setAttribute("aria-hidden", "true");
    group.append(heading);
    for (const item of items) {
      const option = node("div", "command-item", item.label);
      const index = commandItems.length;
      option.id = `command-option-${index}`;
      option.setAttribute("role", "option");
      option.setAttribute("aria-selected", "false");
      if (item.language) option.lang = item.language;
      option.addEventListener("click", () => runCommand(item));
      option.addEventListener("pointermove", (event) => {
        if (event.pointerType === "mouse") selectCommand(index);
      });
      commandItems.push({ ...item, option });
      group.append(option);
    }
    results.append(group);
  }
  commandInput.setAttribute("aria-expanded", String(commandItems.length > 0));
  selectCommand(0);
}

function selectCommand(index, scroll = false) {
  commandItems[commandIndex]?.option.setAttribute("aria-selected", "false");
  commandIndex = index;
  const option = commandItems[index]?.option;
  if (!option) {
    commandInput.removeAttribute("aria-activedescendant");
    return;
  }
  option.setAttribute("aria-selected", "true");
  commandInput.setAttribute("aria-activedescendant", option.id);
  if (scroll) option.scrollIntoView({ block: "nearest" });
}

function openCommandPalette() {
  const dialog = $("command-dialog");
  if (dialog.open) return;
  commandInput.value = "";
  renderCommandResults("");
  dialog.showModal();
  commandInput.focus();
}

function runCommand(item) {
  $("command-dialog").close();
  item.run();
}

$("cmd-palette-btn").querySelector("kbd").textContent = /Mac/i.test(navigator.platform) ? "⌘ K" : "Ctrl K";
function reflectSearchLinks() {
  const query = { q: $("search").value, hours: state.hours, topic: state.topic };
  $("search-developments").href = searchLink("developments", query);
  $("research-search-link").href = searchLink("analyze", query);
}
$("search").addEventListener("input", reflectSearchLinks);
reflectSearchLinks();
$("cmd-palette-btn").addEventListener("click", openCommandPalette);
$("command-close").addEventListener("click", () => $("command-dialog").close());
$("command-dialog").addEventListener("close", () => {
  commandInput.setAttribute("aria-expanded", "false");
  commandInput.removeAttribute("aria-activedescendant");
});

for (const id of ["command-dialog", "coverage-dialog", "dossier-drawer"]) {
  $(id).addEventListener("click", (event) => {
    const dialog = event.currentTarget;
    if (event.target !== dialog) return;
    const { left, right, top, bottom } = dialog.getBoundingClientRect();
    if (event.clientX < left || event.clientX > right || event.clientY < top || event.clientY > bottom) dialog.close();
  });
}

commandInput.addEventListener("input", () => renderCommandResults(commandInput.value.trim()));
commandInput.addEventListener("keydown", (event) => {
  if (event.isComposing || !commandItems.length) return;
  if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    event.preventDefault();
    const increment = event.key === "ArrowDown" ? 1 : -1;
    selectCommand((commandIndex + increment + commandItems.length) % commandItems.length, true);
  } else if (event.key === "Enter") {
    event.preventDefault();
    runCommand(commandItems[commandIndex]);
  }
});

window.addEventListener("keydown", (event) => {
  if (event.defaultPrevented || event.isComposing) return;
  // Browser autofill dispatches keydown events without a key.
  const key = String(event.key || "").toLowerCase();
  const palette = $("command-dialog");
  if ((event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey && key === "k") {
    if ($("mail-dialog").open || $("dossier-drawer").open || $("coverage-dialog").open || $("composer").classList.contains("open")) return;
    event.preventDefault();
    if (palette.open) palette.close();
    else openCommandPalette();
    return;
  }
  if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || palette.open) return;
  const card = event.target.closest?.(".story[data-story-card-id]");
  if (!card || !$("stories").contains(card)) return;
  if (key === "j" || key === "k") {
    const next = key === "j" ? card.nextElementSibling : card.previousElementSibling;
    if (next?.classList.contains("story")) {
      event.preventDefault();
      next.querySelector(".card-dossier-btn")?.focus();
    }
  } else if (key === "p" || key === "s") {
    event.preventDefault();
    const storyId = CSS.escape(card.dataset.storyCardId);
    card.querySelector(key === "p" ? "[data-pin-id]" : ".save-button").click();
    if (!card.isConnected) {
      const replacement = $("stories").querySelector(`[data-story-card-id="${storyId}"] .card-dossier-btn`);
      (replacement || $("view-saved")).focus({ preventScroll: true });
    }
  }
});

if (new URLSearchParams(location.search).get("ai-catchup") === "1") {
  try {
    const preview = JSON.parse(sessionStorage.getItem("informa-ai-catchup-preview"));
    sessionStorage.removeItem("informa-ai-catchup-preview");
    if (preview?.digest?.edition === "catchup" && /^[A-Za-z0-9_-]{24,80}$/.test(preview.preview_id || "") &&
        Number(preview.expires) > Date.now() / 1000 && Array.isArray(preview.digest.articles)) {
      state.digest = preview;
      renderDigest();
      openBuilder("preview", $("world-preview"));
      status("email-status", "Your personalized catch-up is ready. Verify your inbox to send it.");
    }
  } catch { /* Continue to the Reading Room if the temporary handoff is missing or expired. */ }
}
