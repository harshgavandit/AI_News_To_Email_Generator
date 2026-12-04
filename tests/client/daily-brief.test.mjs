import assert from "node:assert/strict";
import test from "node:test";
import { briefContext, briefPlan, isWeekend, progressText, speechScript, whyLines } from "../../public/daily-brief.js";
import { addMute, mutedReason, muteCount, readMutes, removeMute, withoutMuted } from "../../public/reader-mutes.js";

function memoryStorage() {
  const data = new Map();
  return { getItem: key => data.get(key) ?? null, setItem: (key, value) => data.set(key, String(value)) };
}

test("weekdays get today's top 10 and weekends the week's top 15", () => {
  const wednesday = new Date(2026, 11, 2, 9);
  const saturday = new Date(2026, 11, 5, 9);
  assert.equal(isWeekend(wednesday), false);
  assert.deepEqual(briefPlan(wednesday), { hours: 24, limit: 10, label: "the last 24 hours", path: "/api/briefing?limit=10" });
  assert.equal(briefPlan(saturday).path, "/api/briefing?hours=168&limit=15");
});

test("the brief can be finished and says so", () => {
  const plan = briefPlan(new Date(2026, 11, 2));
  assert.equal(progressText(3, 10, plan), "3 of 10 read");
  assert.match(progressText(10, 10, plan), /^You’re caught up · all 10 stories read/);
  assert.match(progressText(15, 15, briefPlan(new Date(2026, 11, 6))), /this week/);
  assert.equal(briefContext(10, plan, { hiddenByMutes: 2 }), "10 most significant stories from the last 24 hours · 2 hidden by your mutes.");
  assert.equal(briefContext(0, plan), "The most significant stories from the last 24 hours.");
});

test("why it matters shows only the parts the server provided, in reading order", () => {
  assert.deepEqual(whyLines({ happened: "A thing happened.", relevant_to: "", action: "Patch it.", reach: "Reported by 3 independent publishers." }), [
    { label: "What happened", text: "A thing happened." },
    { label: "What to do", text: "Patch it." },
    { label: "Coverage", text: "Reported by 3 independent publishers." },
  ]);
  assert.deepEqual(whyLines(null), []);
});

test("the spoken brief reads headlines and what happened, then signs off", () => {
  const script = speechScript([{ title: "Cloud outage", publisher: "BBC", why: { happened: "Sites went down." } }],
    briefPlan(new Date(2026, 11, 2)));
  assert.match(script, /^Here's your Informa brief for the last 24 hours: one story\. First, Cloud outage\. Sites went down\. That's from BBC\./);
  assert.match(script, /You’re caught up\.$/);
  assert.equal(speechScript([], briefPlan()), "");
});

test("mutes hide topics, publishers and whole-word keywords, and can be undone", () => {
  const storage = memoryStorage();
  addMute(storage, "topics", "startups");
  addMute(storage, "publishers", "Gizmodo");
  addMute(storage, "keywords", "crypto");
  addMute(storage, "keywords", "Crypto");
  addMute(storage, "keywords", "x");
  const mutes = readMutes(storage);
  assert.equal(muteCount(mutes), 3);
  assert.equal(mutedReason({ topic: "startups", title: "A raise" }, mutes), "topic");
  assert.equal(mutedReason({ publisher: "gizmodo", title: "Phones" }, mutes), "publisher");
  assert.equal(mutedReason({ title: "Crypto exchange halts withdrawals" }, mutes), "keyword");
  assert.equal(mutedReason({ title: "Cryptography standards update" }, mutes), "");
  const { shown, hidden } = withoutMuted([{ title: "crypto news" }, { title: "Kubernetes 1.36" }], mutes);
  assert.equal(hidden, 1);
  assert.equal(shown[0].title, "Kubernetes 1.36");
  removeMute(storage, "keywords", "CRYPTO");
  assert.equal(readMutes(storage).keywords.length, 0);
});

test("broken or oversized stored mutes are ignored safely", () => {
  const storage = memoryStorage();
  storage.setItem("informa-mutes-v1", "{not json");
  assert.deepEqual(readMutes(storage), { topics: [], publishers: [], keywords: [] });
  storage.setItem("informa-mutes-v1", JSON.stringify({ keywords: Array.from({ length: 50 }, (_, i) => `word${i}`), topics: "ai" }));
  const mutes = readMutes(storage);
  assert.equal(mutes.keywords.length, 30);
  assert.deepEqual(mutes.topics, []);
});
