"""What a reader sees first: significance ranking, English-first rules and "why it matters".

Reader research (Reuters Institute Digital News Report 2025; developer discussions on how
people keep up with tech news) points the same way: fewer, more important stories, a brief
that can be finished, and context that makes a story easier to follow without inventing
facts. This module keeps those rules in one place for the daily brief, the Global Top 5,
the morning email and the front-page rail.

Everything here is deterministic and built from publisher records: headlines, excerpts,
source metadata and Informa's own topic labels. No model call is made.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
import re

from app.article_language import article_language, is_not_foreign_article
from app.news_signals import COMMERCE, impact_score, story_signals
from app.sources import BY_ID
from app.story_coverage import coverage_match, headline

# News and official updates lead. Papers are listed separately, never as top news.
FRONT_COVERAGE = frozenset({"reporting", "publisher", "advisory", "release"})
RESEARCH_COVERAGE = frozenset({"preprint", "journal"})
COVERAGE_WEIGHT = {"reporting": 6, "advisory": 6, "publisher": 3, "release": 1}
# Each additional independent publisher family adds weight, up to six of them.
CORROBORATION_WEIGHT = 5
CORROBORATION_CAP = 6
SHORTLIST = 300
SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'“])")
SUBJECT_LABELS = {
    "agents": "AI agent builders",
    "llms": "teams running language models",
    "generative-ai": "generative AI users",
    "machine-learning": "ML teams",
    "devops": "DevOps and SRE teams",
    "programming": "developers",
    "cloud": "cloud and infrastructure teams",
    "open-source": "open-source maintainers and users",
    "funding": "founders and investors",
    "acquisitions": "customers of the companies involved",
    "quantum": "quantum computing researchers",
    "robotics": "robotics teams",
    "data": "data and database teams",
    "web": "web developers",
    "mobile": "mobile users and app developers",
    "space": "the space industry",
    "climate": "climate and energy tech teams",
}
TOPIC_AUDIENCE = {
    "security": "security teams",
    "outages": "teams that depend on the affected service",
    "chips": "hardware buyers and chip designers",
    "startups": "founders and investors",
    "bigtech": "users of the company's products",
    "games": "players and game developers",
    "ai": "teams building with AI",
    "software": "developers",
    "research": "researchers",
    "industry": "the technology industry",
}
ACTIONS = {
    "security": "Check the publisher's advisory for affected versions and patch if you use it.",
    "outage": "If you depend on this service, check its status page before troubleshooting your own systems.",
}
RELEASE_ACTION = "Read the release notes before upgrading."
# A patch is advice only for stories about something that can be patched, not for security policy,
# arrests, funding or breaches of a company's own systems.
PATCHABLE = re.compile(r"\b(?:cve-\d|vulnerabilit|zero-day|0-day|exploit|patch|flaw|security update|advisory)", re.I)


def english_reader(article: Mapping) -> bool:
    """Whether an English-first surface should show this story.

    Headlines in another script never show. A source reviewed as English is trusted for
    short Latin-script headlines, because detectors misread them (for example "A European
    startup secures a customer" as Romanian); longer ones must not be detected as another
    language. Other sources must be detected as English or undetermined.
    """
    title = str(article.get("title") or "")
    letters = [char for char in title if char.isalpha()]
    if (
        letters
        and sum(char.isascii() or "À" <= char <= "ɏ" for char in letters) / len(letters)
        < 0.8
    ):
        return False
    source = BY_ID.get(article.get("source_id"))
    if (
        source
        and source.language.casefold().split("-", 1)[0] == "en"
        and not article.get("editor_language")
    ):
        # Detection is only reliable on longer headlines; short ones follow the source review.
        return len(title.split()) < 8 or article_language(article) in ("en", "und")
    return is_not_foreign_article(article)


def coverage_of(article: Mapping) -> str:
    source = BY_ID.get(article.get("source_id"))
    return source.coverage if source else str(article.get("coverage") or "publisher")


def family_of(article: Mapping) -> str:
    source = BY_ID.get(article.get("source_id"))
    return source.publisher_family if source else str(article.get("publisher") or "")


def _age_hours(article: Mapping, now: datetime) -> float:
    try:
        return max(
            0.0,
            (now - datetime.fromisoformat(article["published_at"])).total_seconds()
            / 3600,
        )
    except (KeyError, TypeError, ValueError):
        return 72.0


def base_score(article: Mapping, now: datetime) -> float:
    """Importance before cross-publisher matching: material signals, coverage type and recency."""
    if COMMERCE.search(str(article.get("title") or "")):
        return -20.0
    return (
        impact_score(article)
        + COVERAGE_WEIGHT.get(coverage_of(article), 0)
        + max(0.0, 12 - _age_hours(article, now) / 2)
    )


def corroborating(
    pool: list[Mapping], now: datetime, shortlist: int = SHORTLIST
) -> dict[str, list[Mapping]]:
    """Reports from other publisher families matching each shortlisted story, one per family.

    Candidates come from an index of headline words and references, so each story is
    compared only with reports that could match instead of the whole pool.
    """
    ranked = sorted(pool, key=lambda row: base_score(row, now), reverse=True)[
        :shortlist
    ]
    prepared = [(row, headline(row), family_of(row)) for row in pool]
    by_word: dict[str, list[int]] = defaultdict(list)
    by_reference: dict[str, list[int]] = defaultdict(list)
    for index, (_, current, _) in enumerate(prepared):
        if current:
            for word in current.words:
                by_word[word].append(index)
            for reference in current.references:
                by_reference[reference].append(index)
    position = {id(row): index for index, (row, _, _) in enumerate(prepared)}
    result: dict[str, list[Mapping]] = {}
    for row in ranked:
        _, anchor, family = prepared[position[id(row)]]
        seen, matches = {family}, []
        if anchor:
            shared = Counter(index for word in anchor.words for index in by_word[word])
            candidates = {index for index, count in shared.items() if count >= 4}
            candidates.update(
                index
                for reference in anchor.references
                for index in by_reference[reference]
            )
            for index in sorted(candidates):
                other, current, other_family = prepared[index]
                if other_family in seen or not coverage_match(anchor, current):
                    continue
                seen.add(other_family)
                matches.append(other)
        result[row["id"]] = matches
    return result


def corroboration(
    pool: list[Mapping], now: datetime, shortlist: int = SHORTLIST
) -> dict[str, int]:
    """Independent publisher families reporting each shortlisted story (1 = only its own)."""
    return {
        key: 1 + len(rows) for key, rows in corroborating(pool, now, shortlist).items()
    }


def significance(article: Mapping, publishers: int, now: datetime) -> float:
    return round(
        base_score(article, now)
        + CORROBORATION_WEIGHT * min(max(publishers, 1) - 1, CORROBORATION_CAP),
        3,
    )


def rank(
    pool: Iterable[Mapping],
    now: datetime | None = None,
    matches: Mapping[str, list[Mapping]] | None = None,
) -> list[tuple[float, int, Mapping]]:
    """Front-page candidates, most significant first, with the publisher count behind each."""
    now = now or datetime.now(UTC)
    rows = list(pool)
    found = corroborating(rows, now) if matches is None else matches
    scored = [
        (
            significance(row, 1 + len(found[row["id"]]), now),
            1 + len(found[row["id"]]),
            row,
        )
        for row in rows
        if row["id"] in found
    ]
    scored.sort(
        key=lambda item: (item[0], item[2].get("published_at", ""), item[2]["id"]),
        reverse=True,
    )
    return scored


def lead_sentence(text: str, limit: int = 220) -> str:
    sentence = SENTENCE.split(" ".join(str(text or "").split()), maxsplit=1)[0]
    if len(sentence) > limit:
        sentence = sentence[:limit].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return sentence


def why_it_matters(article: Mapping, publishers: int = 1) -> dict | None:
    """What happened, who it is relevant to and, for incidents and releases, a cautious next step.

    "What happened" quotes the publisher's own excerpt. "Relevant to" comes from Informa's
    topic and subject labels. Actions are fixed wording for security, outage and release
    stories only. Nothing is generated, so nothing can be invented.
    """
    happened = lead_sentence(
        article.get("cleanSummary") or article.get("description") or ""
    )
    signals = {
        signal["id"]
        for signal in (article.get("news_signals") or story_signals(article))
    }
    subjects = [
        SUBJECT_LABELS[key]
        for key in article.get("subjects", [])
        if key in SUBJECT_LABELS
    ][:2]
    audience = subjects or (
        [TOPIC_AUDIENCE[article["topic"]]]
        if article.get("topic") in TOPIC_AUDIENCE
        else []
    )
    story = f'{article.get("title") or ""} {article.get("cleanSummary") or article.get("description") or ""}'
    if "security" in signals and PATCHABLE.search(story):
        action = ACTIONS["security"]
    elif "outage" in signals or article.get("topic") == "outages":
        action = ACTIONS["outage"]
    elif coverage_of(article) == "release":
        action = RELEASE_ACTION
    else:
        action = ""
    if not (happened or action):
        return None
    reach = (
        f"Reported by {publishers} independent publishers." if publishers > 1 else ""
    )
    return {
        "happened": happened,
        "relevant_to": ", ".join(audience),
        "action": action,
        "reach": reach,
        "basis": "From the publisher's excerpt and Informa's topic labels. Open the source for the full story.",
    }


PROVIDERS = {
    "microsoft-365": r"\b(microsoft 365|m365|outlook|exchange online|microsoft outage|microsoft teams)\b",
    "azure": r"\bazure\b",
    "aws": r"\b(aws|amazon web services)\b",
    "google-cloud": r"\bgoogle cloud\b",
    "github": r"\bgithub\b",
    "cloudflare": r"\bcloudflare\b",
}


def incident_key(article):
    if article["topic"] != "outages":
        return None
    return next(
        (
            name
            for name, pattern in PROVIDERS.items()
            if re.search(pattern, article["title"], re.I)
        ),
        None,
    )
