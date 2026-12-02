"""A bounded daily brief a reader can finish: the most significant stories, then research.

Stories are ranked by significance (material signals, how many independent publishers
reported them, coverage type and recency), not by how many feeds published something.
Papers never compete with news for the top slots; they are returned separately.
"""
from datetime import UTC, datetime, timedelta

from app.coverage import public_article
from app.article_metadata import restore_metadata
from app.front_page import (FRONT_COVERAGE, RESEARCH_COVERAGE, coverage_of, corroborating, english_reader, family_of, incident_key,
                            rank,
                            why_it_matters)
from app.intelligence import deduplicate
from app.news_signals import impact_score
from app.sources import BY_ID
from app.story_coverage import coverage_match, headline

BRIEFING_COVERAGE = FRONT_COVERAGE | RESEARCH_COVERAGE
MAX_LIMIT = 15


def _eligible(rows, cutoff, now):
    """Stored rows in the window from brief sources; converted for readers only once picked."""
    for row in rows:
        source = BY_ID.get(row.get("source_id"))
        try:
            published = datetime.fromisoformat(row["published_at"])
        except (KeyError, TypeError, ValueError):
            continue
        if (source and source.coverage in BRIEFING_COVERAGE and cutoff <= published <= now
                and (source.kind != "video" and source.coverage != "release" or impact_score(row) > 0)):
            yield restore_metadata(row)


def _pick(ranked, limit, convert=None):
    """Most significant first, one per publisher family, no repeated event, topics spread.

    ``convert`` turns a stored row into the reader-facing article. It runs only for rows
    the picker reaches, because preparing every candidate (sanitising text and detecting
    the excerpt language) cost more than ranking the whole pool.
    """
    prepared = {}

    def readable(row):
        if convert is None:
            return row
        key = id(row)
        if key not in prepared:
            prepared[key] = convert(row)
        return prepared[key]

    topic_cap = max(2, limit // 3)
    selected, headlines, families, topics, incidents = [], [], set(), {}, set()
    for strict in (True, False):
        for score, publishers, row in ranked:
            if len(selected) == limit:
                return selected
            family = family_of(row)
            if family in families:
                continue
            article = readable(row)
            if any(article is chosen for chosen, _, _ in selected):
                continue
            current = headline(article)
            incident = incident_key(article)
            if incident in incidents or any(coverage_match(current, previous) for previous in headlines):
                continue
            if strict and topics.get(article["topic"], 0) >= topic_cap:
                continue
            selected.append((article, score, publishers))
            headlines.append(current)
            families.add(family)
            if incident:
                incidents.add(incident)
            topics[article["topic"]] = topics.get(article["topic"], 0) + 1
    return selected


def _research(papers, limit):
    picked, families = [], set()
    for article in sorted(papers, key=lambda row: (impact_score(row), row["published_at"]), reverse=True):
        if family_of(article) in families:
            continue
        families.add(family_of(article))
        picked.append(public_article(article))
        if len(picked) == limit:
            break
    return picked


def build_briefing(rows, *, hours=24, limit=5, research_limit=3):
    now = datetime.now(UTC)
    limit = max(1, min(limit, MAX_LIMIT))
    pool = deduplicate(_eligible(rows, now - timedelta(hours=hours), now))
    news = [row for row in pool if coverage_of(row) in FRONT_COVERAGE and english_reader(row)]
    papers = [row for row in pool if coverage_of(row) in RESEARCH_COVERAGE and english_reader(row)]
    selected = []
    matches = corroborating(news, now)
    picked = _pick(rank(news, now, matches), limit, convert=public_article)
    for rank_number, (article, score, publishers) in enumerate(picked, start=1):
        others = matches.get(article["id"], [])
        article["coverage_count"] = publishers
        article["coverage_publishers"] = [article["publisher"], *(row["publisher"] for row in others[:5])]
        article["significance"] = score
        article["brief_rank"] = rank_number
        article["why"] = why_it_matters(article, article["coverage_count"])
        selected.append(article)
    return {"articles": selected, "research": _research(papers, research_limit), "hours": hours, "limit": limit,
            "updated_at": now.isoformat(),
            "latest_published_at": max((row["published_at"] for row in pool), default=None),
            "publishers": len({row["publisher"] for row in pool}), "total_candidates": len(news),
            "basis": "Ranked by significance: material developments, how many independent publishers reported "
                     "them, official sources and recency. One story per publisher; research is listed separately."}
