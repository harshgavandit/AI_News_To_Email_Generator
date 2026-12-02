// Reader mutes: hide topics, publishers or keywords everywhere on the reading surfaces.
// Choices stay in this browser (localStorage); nothing is sent to the server.
const KEY = "informa-mutes-v1";
const LIMITS = { topics: 12, publishers: 30, keywords: 30 };

function clean(value) {
  return String(value ?? "").replace(/\s+/g, " ").trim().slice(0, 60);
}

export function readMutes(storage) {
  let data = {};
  try { data = JSON.parse(storage.getItem(KEY)) || {}; } catch {}
  const list = (field) => [...new Set((Array.isArray(data[field]) ? data[field] : []).map(clean).filter(Boolean))]
    .slice(0, LIMITS[field]);
  return { topics: list("topics"), publishers: list("publishers"), keywords: list("keywords") };
}

function save(storage, mutes) {
  try { storage.setItem(KEY, JSON.stringify(mutes)); } catch {}
  return mutes;
}

export function addMute(storage, field, value) {
  const mutes = readMutes(storage);
  const entry = clean(value);
  if (!LIMITS[field] || !entry) return mutes;
  if (field === "keywords" && entry.length < 2) return mutes;
  if (!mutes[field].some(existing => existing.toLowerCase() === entry.toLowerCase())) mutes[field].push(entry);
  mutes[field] = mutes[field].slice(-LIMITS[field]);
  return save(storage, mutes);
}

export function removeMute(storage, field, value) {
  const mutes = readMutes(storage);
  if (!LIMITS[field]) return mutes;
  mutes[field] = mutes[field].filter(existing => existing.toLowerCase() !== clean(value).toLowerCase());
  return save(storage, mutes);
}

export function muteCount(mutes) {
  return mutes.topics.length + mutes.publishers.length + mutes.keywords.length;
}

function keywordPattern(keyword) {
  const escaped = keyword.toLowerCase().replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  return new RegExp(`(^|[^\\p{L}\\p{N}])${escaped}($|[^\\p{L}\\p{N}])`, "u");
}

// Returns the reason a story is hidden, or "" when it should show.
export function mutedReason(article, mutes) {
  if (!article || !muteCount(mutes)) return "";
  const topic = String(article.topic || article.category || "");
  if (topic && mutes.topics.includes(topic)) return `topic`;
  const publisher = String(article.publisher || article.sourceName || "").toLowerCase();
  if (publisher && mutes.publishers.some(name => name.toLowerCase() === publisher)) return "publisher";
  const text = `${article.title || ""} ${article.cleanSummary || article.description || ""}`.toLowerCase();
  if (mutes.keywords.some(keyword => keywordPattern(keyword).test(text))) return "keyword";
  return "";
}

export function withoutMuted(articles, mutes) {
  const shown = [];
  let hidden = 0;
  for (const article of articles || []) {
    if (mutedReason(article, mutes)) hidden += 1;
    else shown.push(article);
  }
  return { shown, hidden };
}
