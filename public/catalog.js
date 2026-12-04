const topicLabels = {
  ai: "AI & Machine Learning",
  startups: "Startups & Venture",
  security: "Cybersecurity & Privacy",
  software: "Software & Cloud",
  chips: "Chips & Hardware",
  bigtech: "Tech Companies",
  games: "Games & Gaming",
  research: "Research & Science",
  industry: "Industry & Policy",
  outages: "Service Outages",
  video: "Video",
};

const regionLabels = {
  Global: "Global publishers",
  APAC: "Asia-Pacific",
  EU: "Europe",
  Africa: "Africa",
  MENA: "Middle East & North Africa",
  LatAm: "Latin America",
  NA: "North America",
};

export const subjectLabels = {
  agents: "AI agents & orchestration", llms: "LLMs & inference", "generative-ai": "Generative AI",
  "machine-learning": "Machine learning & MLOps", devops: "DevOps & reliability",
  programming: "Programming", cloud: "Cloud & infrastructure", "open-source": "Open source",
  funding: "Funding & venture capital", acquisitions: "Mergers & acquisitions",
  quantum: "Quantum computing", robotics: "Robotics", data: "Data & databases",
  web: "Web development", mobile: "Mobile technology", space: "Space technology", climate: "Climate & energy tech",
};

export const languageOptions = {
  en: "English",
  fr: "French",
  de: "German",
  ja: "Japanese",
  ko: "Korean",
  "pt-BR": "Portuguese (Brazil)",
  "es-MX": "Spanish (Mexico)",
  "es-ES": "Spanish (Spain)",
  "es-419": "Spanish (Latin America)",
  nl: "Dutch",
  "zh-CN": "Chinese (Simplified)",
  "zh-TW": "Chinese (Traditional)",
  ar: "Arabic",
  fa: "Persian",
  vi: "Vietnamese",
  th: "Thai",
  tr: "Turkish",
  pl: "Polish",
  und: "Not specified",
};

export const coverageLabels = {
  reporting: "Independent reporting",
  publisher: "Publisher update",
  discussion: "Community discussion",
  article: "Articles & tutorials",
  release: "Release notes",
  advisory: "Security advisory",
  preprint: "Research preprint",
  journal: "Research journal",
  status: "Official status",
};

export function topicOptions(topics) {
  if (!topics) return topicLabels;
  // Keep the same editorial order even when the API changes its object order.
  return Object.fromEntries(
    Object.keys({ ...topicLabels, ...topics }).filter((id) => Object.hasOwn(topics, id))
      .map((id) => [id, topics[id]]),
  );
}

export function regionOptions(regions) {
  return regions ? { ...regions, ...(regions.Global ? { Global: regionLabels.Global } : {}) } : regionLabels;
}

export function regionId(record) {
  return record.region_id || ({
    Asia: "APAC",
    India: "APAC",
    Europe: "EU",
    "Latin America": "LatAm",
    "North America": "NA",
    "Middle East": "MENA",
    "Middle East & North Africa": "MENA",
  })[record.region] || record.region;
}

const languageNames = new Intl.DisplayNames(undefined, { type: "language" });

export function originalLanguage(language) {
  if (language === "und") return "Language undetermined";
  if (typeof language !== "string" || /^en(?:-|$)/i.test(language)) return "";
  try {
    return languageNames.of(language);
  } catch {
    return "";
  }
}

export function optionLabel(label, count) {
  return Number.isInteger(count) ? `${label} (${count.toLocaleString()})` : label;
}

export function fillOptions(select, options, allLabel, counts, selected = select.value) {
  const entries = [["", allLabel], ...Object.entries(options)];
  for (const [index, [id, label]] of entries.entries()) {
    let option = select.options[index];
    if (!option) {
      option = document.createElement("option");
      select.add(option);
    }
    option.value = id;
    option.textContent = optionLabel(label, counts?.[id || "all"]);
  }
  select.options.length = entries.length;
  select.value = Object.hasOwn(options, selected) ? selected : "";
}
