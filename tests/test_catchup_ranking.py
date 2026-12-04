"""Catch-up puts widely reported, material developments ahead of fresh one-publisher filler."""

from datetime import UTC, datetime, timedelta

from app import ai_insights


def event(ident, title, *, hours_ago, sources, topic="industry", family=None):
    when = (datetime.now(UTC) - timedelta(hours=hours_ago)).isoformat()
    story = {
        "title": title,
        "cleanSummary": "",
        "topic": topic,
        "published_at": when,
        "publisher_family": family or ident,
        "source_id": ident,
    }
    return {
        "id": ident,
        "digest_version": "1",
        "articles": [story],
        "topic": topic,
        "updated_at": when,
        "source_count": sources,
    }


def test_corroborated_material_story_beats_fresh_filler():
    filler = event(
        "filler",
        "Women in tech: 9 people making tech more accessible",
        hours_ago=0.4,
        sources=1,
    )
    breach = event(
        "breach",
        "Critical zero-day exploited in popular VPN appliance",
        hours_ago=6,
        sources=4,
        topic="security",
    )
    picked = ai_insights.rank_events([filler, breach], ai_insights.RadarProfile(), {})
    assert [item["id"] for item in picked] == ["breach", "filler"]
