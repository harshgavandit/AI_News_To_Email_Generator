// A brief a reader can finish: today's top 10 on weekdays, the week's top 15 at weekends.
export function isWeekend(date = new Date()) {
  const day = date.getDay();
  return day === 0 || day === 6;
}

export function briefPlan(date = new Date()) {
  return isWeekend(date)
    ? { hours: 168, limit: 15, label: "this week", path: "/api/briefing?hours=168&limit=15" }
    : { hours: 24, limit: 10, label: "the last 24 hours", path: "/api/briefing?limit=10" };
}

export function briefContext(count, plan, { hideRead = false, hiddenByMutes = 0 } = {}) {
  if (!count) return `The most significant stories from ${plan.label}.`;
  const parts = [`${count} most significant ${count === 1 ? "story" : "stories"} from ${plan.label}`];
  if (hideRead) parts.push("read stories hidden");
  if (hiddenByMutes) parts.push(`${hiddenByMutes} hidden by your mutes`);
  return `${parts.join(" · ")}.`;
}

export function progressText(read, total, plan) {
  if (!total) return "";
  if (read >= total) {
    return plan.hours === 168
      ? `You’re caught up · all ${total} stories from this week read.`
      : `You’re caught up · all ${total} stories read. The next brief arrives at 8 AM.`;
  }
  return `${read} of ${total} read`;
}

// The parts of "why it matters" in reading order, skipping anything the server left empty.
export function whyLines(why) {
  if (!why || typeof why !== "object") return [];
  return [
    ["What happened", why.happened],
    ["Relevant to", why.relevant_to],
    ["What to do", why.action],
    ["Coverage", why.reach],
  ].filter(([, text]) => typeof text === "string" && text.trim()).map(([label, text]) => ({ label, text: text.trim() }));
}

// Text for the browser's built-in speech synthesis: headline and what happened, in order.
// Written for the ear: spoken transitions instead of "Story 1", and the publisher named naturally.
export function speechScript(articles, plan) {
  const list = articles || [];
  const stories = list.map((article, index) => {
    const lead = index === 0 ? "First," : index === list.length - 1 && list.length > 1 ? "And finally," : index % 2 ? "Next," : "Also,";
    const title = String(article.title || "").replace(/[.!?]+$/, "");
    const happened = String(article.why?.happened || "").trim();
    const detail = happened && happened.toLowerCase() !== title.toLowerCase() ? ` ${happened.replace(/\s*…$/, ".")}` : "";
    return `${lead} ${title}.${detail} That's from ${article.publisher}.`;
  });
  if (!stories.length) return "";
  const count = stories.length === 1 ? "one story" : `${stories.length} stories`;
  return [`Here's your Informa brief for ${plan.label}: ${count}.`, ...stories, "That’s the brief. You’re caught up."]
    .join(" ");
}
