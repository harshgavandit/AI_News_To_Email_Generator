"""Extract trending technology topics, companies, and keywords from recent reporting."""
from datetime import UTC, datetime, timedelta
import re
from collections import Counter, defaultdict
from app.coverage import topic_for
from app.discovery import search_text
from app.intelligence import GENERIC_TERMS, deduplicate, references
from app.sources import BY_ID



ACRONYMS = {"ai", "aws", "gpu", "gpus", "cpu", "ios", "llm", "llms", "api", "apis", "ev", "evs", "vr", "ar", "uk", "us",
            "eu", "5g", "6g", "nasa", "ibm", "amd", "tsmc", "sec", "ftc", "fcc", "pc", "tv", "ui", "ux", "saas", "m&a"}


# arXiv subject codes arrive as tags ("cs.LG"); readers see the field's name.
ARXIV = {"cs.lg": "Machine learning research", "cs.ai": "AI research", "cs.cl": "Language AI research",
         "cs.cv": "Computer vision research", "cs.ro": "Robotics research", "cs.cr": "Security research",
         "stat.ml": "Machine learning research", "cs.ne": "Neural computing research", "cs.se": "Software engineering research",
         "cs.dc": "Distributed computing research", "cs.hc": "Human-computer interaction research", "cs.ir": "Search research"}


def display_tag(tag, spellings=None):
    """How publishers write the tag most often; all-lowercase tags get title case and known acronyms."""
    best = (spellings or Counter()).most_common(1)[0][0] if spellings else tag
    # Search text drops punctuation ("cs lg"), so check the publisher's own spelling too.
    for form in (best.casefold(), tag.casefold(), tag.casefold().replace(" ", ".")):
        if form in ARXIV:
            return ARXIV[form]
        if re.fullmatch(r"[a-z]+\.[a-z]{2}", form):
            prefix, field = form.split(".")
            return f"{prefix}.{field.upper()}"
    if best != best.lower():
        return best
    return " ".join(word.upper() if word in ACRONYMS else word[:1].upper() + word[1:] for word in best.split())

# First-party and primary sources: company newsrooms, security advisories, release notes, status pages and research.
OFFICIAL_COVERAGE = frozenset({"publisher", "advisory", "release", "status", "journal", "preprint"})


def provenance(matching):
    """Who reported a trend: official and primary sources, independent newsrooms, and everything else."""
    families = {"official": set(), "reporting": set(), "other": set()}
    official_labels = Counter()
    for article in matching:
        source = BY_ID.get(article.get("source_id"))
        family = publisher_family(article)
        if not family:
            continue
        coverage = source.coverage if source else ""
        kind = "official" if coverage in OFFICIAL_COVERAGE else "reporting" if coverage == "reporting" else "other"
        families[kind].add(family)
        if kind == "official":
            official_labels[source.label] += 1
    return {"official_source_count": len(families["official"]), "reporting_source_count": len(families["reporting"]),
            "other_source_count": len(families["other"]),
            "official_publishers": [label for label, _ in official_labels.most_common(3)]}


def publisher_family(article):
    source = BY_ID.get(article.get("source_id"))
    return source.publisher_family if source else article.get("source") or article.get("source_id")


TRENDING_PATTERNS = (
    ("MongoDB & Analytics", "software", r"\bmongodb\b|\bfirebolt\b|\bdatabricks\b|\bsnowflake\b"),
    ("IPOs & Public Markets", "startups", r"\bipo\b|\binitial public offering\b|\bprospectus\b"),
    ("Earnings & Results", "bigtech", r"\bearnings\b|\bquarterly results\b|\bfinancial results\b"),
    ("Qwen & Alibaba AI", "ai", r"\bqwen[\w.-]*\b|\balibaba\b"),
    ("Microsoft Ignite", "bigtech", r"\bignite\b"),
    ("OpenAI", "ai", r"\bopenai\b|chatgpt"),
    ("NVIDIA", "chips", r"\bnvidia\b|geforce|blackwell|hopper"),
    ("Anthropic", "ai", r"\banthropic\b|claude"),
    ("DeepSeek", "ai", r"\bdeepseek\b"),
    ("Google DeepMind", "ai", r"\bdeepmind\b|gemini"),
    ("Zero-Day & Exploits", "security", r"\bzero[ -]day|0[ -]day|cve-\d{4}"),
    ("Ransomware & Breaches", "security", r"\bransomware\b|data breach"),
    ("Kubernetes & Cloud", "software", r"\bkubernetes\b|k8s|cloud[- ]native"),
    ("PostgreSQL & Databases", "software", r"\bpostgresql\b|postgres|vector db|sqlite"),
    ("Rust & Systems", "software", r"\brust\b(?:\s+(?:compiler|code|crate|foundation|memory))?"),
    ("Linux & Open Source", "software", r"\blinux\b|open[ -]source"),
    ("Semiconductors & TSMC", "chips", r"\btsmc\b|foundr(?:y|ies)|lithography|semiconductor"),
    ("Venture & Funding", "startups", r"\bseries [a-e]\b|funding round|seed round|venture capital"),
    ("Mergers & Acquisitions", "startups", r"\bacqui(?:res|red|sition)\b|\bmergers?\b"),
    ("Robotics", "research", r"\brobotics\b|\bhumanoid robots?\b"),
    ("Space Technology", "industry", r"\bsatellites?\b|\bspaceflight\b|\bspacex\b"),
    ("Y Combinator", "startups", r"\by combinator\b|\byc\b"),
    ("Quantum Computing", "research", r"\bquantum\b"),
    ("Apple", "bigtech", r"\bapple\b|iphone|macbook"),
    ("Microsoft", "bigtech", r"\bmicrosoft\b|copilot|azure"),
    ("Meta AI", "ai", r"\bmeta ai\b|llama"),
    ("DevOps & Containers", "software", r"\bdocker\b|containers?|ci/cd"),
    ("Agents & Tooling", "ai", r"\bagentic\b|ai agents?|tool[ -]use|mcp\b"),
)
COMPILED_PATTERNS = [(label, category, re.compile(pattern, re.I))
                     for label, category, pattern in TRENDING_PATTERNS]
GENERIC_TAGS = GENERIC_TERMS | {"ai", "dev", "programming", "webdev", "beginners", "discuss", "career",
                               "tech", "news", "tutorials", "community", "articles", "developer tools"}


def extract_trending(articles, *, hours=48, limit=10):
    now = datetime.now(UTC)
    cutoff = now - timedelta(hours=hours)
    midpoint = now - timedelta(hours=hours / 2)
    pool = []
    for a in articles:
        try:
            pub = datetime.fromisoformat(a["published_at"])
            if cutoff <= pub <= now:
                pool.append(a)
        except (ValueError, KeyError, TypeError):
            continue
    pool = deduplicate(pool)
    newest_ids = {article["id"] for article in pool if datetime.fromisoformat(article["published_at"]) > midpoint}

    def momentum(matching):
        recent = {publisher_family(row) for row in matching if row["id"] in newest_ids}
        previous = {publisher_family(row) for row in matching if row["id"] not in newest_ids}
        recent.discard(None)
        previous.discard(None)
        rise = len(recent) - len(previous)
        return {"recent_source_count": len(recent), "previous_source_count": len(previous),
                "momentum": "rising" if len(recent) >= 3 and rise >= 2 and len(recent) * 2 >= len(previous) * 3 else "steady"}

    results = []
    curated_tags = set()
    for label, category, matcher in COMPILED_PATTERNS:
        matched = [(a, matcher.search(" ".join([a.get("title", ""), a.get("cleanSummary") or a.get("description") or ""])))
                   for a in pool]
        matches = [(a, match) for a, match in matched if match]
        # Use a term that actually occurs in the source text. Editorial labels
        # such as "Venture & Funding" are not themselves searchable phrases.
        queries = Counter(search_text(match[0]) for _, match in matches)
        query = queries.most_common(1)[0][0] if queries else ""
        matching = [a for a, _ in matches if all(term in search_text(
            f"{a.get('title', '')} {a.get('description', '')}") for term in query.split())]
        count = len(matching)
        if count > 0:
            curated_tags.update(queries)
            results.append({
                "tag": label,
                "category": category,
                "count": count,
                "query": query,
                "source_count": len({publisher_family(a) for a in matching}),
                "basis": "recent_mentions",
                **momentum(matching),
                **provenance(matching),
            })

    advisory_mentions = defaultdict(list)
    for article in pool:
        for identifier in references(article):
            advisory_mentions[identifier].append(article)
    for identifier, mentions in advisory_mentions.items():
        publishers = {publisher_family(item) for item in mentions if publisher_family(item)}
        if len(publishers) < 2:
            continue
        results.append({"tag": identifier, "category": "security", "count": len(mentions),
                        "query": search_text(identifier), "source_count": len(publishers), "basis": "shared_advisory",
                        **momentum(mentions), **provenance(mentions)})

    observed = defaultdict(list)
    spellings = defaultdict(Counter)
    for article in pool:
        # Archive and API feeds expose these tags through the same search document as the headline.
        tags = set()
        for original in article.get("tags", ()):
            tag = search_text(original)
            tags.add(tag)
            spellings[tag][" ".join(str(original).split())] += 1
        for tag in sorted(tags - GENERIC_TAGS - curated_tags):
            if 3 <= len(tag) <= 40 and len(tag.split()) <= 4 and any(char.isalpha() for char in tag):
                observed[tag].append(article)
    for tag, mentions in observed.items():
        publishers = {publisher_family(article) for article in mentions if publisher_family(article)}
        if len(publishers) >= 3:
            category = Counter(topic_for(article) for article in mentions).most_common(1)[0][0]
            results.append({"tag": display_tag(tag, spellings[tag]), "category": category, "count": len(mentions), "query": tag,
                            "source_count": len(publishers), "basis": "publisher_tags", **momentum(mentions),
                            **provenance(mentions)})

    results.sort(key=lambda row: (row["momentum"] != "rising", -row["source_count"], -row["count"], row["query"]))
    return {
        "trending": results[:limit],
        "total_analyzed": len(pool),
        "window_hours": hours,
        "momentum_window_hours": hours / 2,
        "updated_at": now.isoformat(),
    }
