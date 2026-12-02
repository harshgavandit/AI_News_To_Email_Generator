"""Front-page ranking: significance over volume, English-first, research apart, finishable briefs."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app import front_page, server
from app.briefing import build_briefing
from app.coverage import public_article
from app.sources import BY_ID
from app.world_edition import select_world
from app.sources import GROUPS

NOW = datetime.now(UTC)


def row(
    ident,
    source_id,
    title,
    age=2,
    description="The publisher describes what happened. More detail follows.",
):
    source = BY_ID[source_id]
    return {
        "id": ident,
        "source_id": source.id,
        "source": source.group,
        "kind": source.kind,
        "title": title,
        "description": description,
        "publisher": source.label,
        "url": f"https://{source.hosts[0]}/{ident}",
        "category": "News",
        "published_at": (NOW - timedelta(hours=age)).isoformat(),
    }


OUTAGE = "Cloudflare outage takes down thousands of websites worldwide"


def day():
    return [
        # One event reported by several independent newsrooms.
        row("outage-1", "techcrunch", OUTAGE),
        row("outage-2", "the-verge", OUTAGE + " for hours"),
        row("outage-3", "bbc-tech", OUTAGE + " on Tuesday"),
        # Single, minor items that used to win on publisher diversity.
        row(
            "minor",
            "engadget",
            "LG launches app to manage e-paper signage from phone",
            age=1,
        ),
        row("paper", "arxiv-ai", "Endogenous Forgetting in RL Post-Training", age=1),
        row(
            "deal",
            "bleepingcomputer",
            "Critical vulnerability actively exploited in VPN appliances",
            age=5,
        ),
        row(
            "shopping",
            "the-hacker-news",
            "Best deals on VPN subscriptions this Black Friday",
            age=1,
        ),
        row(
            "persian",
            "zoomit",
            "ابزار برنامه‌نویسی «کرسر» به «گراک بیلد» تغییر نام داد",
            age=1,
        ),
    ]


def test_corroborated_material_news_outranks_volume_papers_and_minor_items():
    brief = build_briefing(day(), limit=10)
    ids = [article["id"] for article in brief["articles"]]
    assert ids[0] in {"outage-1", "outage-2", "outage-3"}
    lead = brief["articles"][0]
    assert lead["coverage_count"] == 3 and lead["brief_rank"] == 1
    assert ids.index("deal") < ids.index("minor")
    # Papers are listed apart; other scripts and shopping never lead the brief.
    assert "paper" not in ids and [paper["id"] for paper in brief["research"]] == [
        "paper"
    ]
    assert "persian" not in ids
    assert ids.index("shopping") == len(ids) - 1
    # The same event appears once.
    assert len({i for i in ids if i.startswith("outage")}) == 1


def test_general_edition_and_email_use_the_same_ranking_but_chosen_sources_keep_theirs():
    edition = [article["id"] for article in select_world(day(), 3, GROUPS)]
    assert (
        edition[0].startswith("outage")
        and "paper" not in edition
        and "persian" not in edition
    )
    papers_only = select_world(day(), 1, ["arxiv-ai"])
    assert [article["id"] for article in papers_only] == ["paper"]


def test_english_reader_trusts_short_english_headlines_and_drops_other_languages():
    english = row("en", "techcrunch", "A European startup secures a customer")
    assert front_page.english_reader(english)
    french = row(
        "fr",
        "techcrunch",
        "Les centres de données français renforcent leurs capacités pour répondre à la demande",
    )
    assert not front_page.english_reader(french)
    assert not front_page.english_reader(row("fa", "zoomit", "ابزار برنامه‌نویسی کرسر"))


def test_why_it_matters_uses_publisher_text_and_fixed_actions_only():
    security = public_article(
        row(
            "sec",
            "bleepingcomputer",
            "Critical vulnerability actively exploited in Kubernetes",
        )
    )
    why = front_page.why_it_matters(security, 4)
    assert why["happened"] == "The publisher describes what happened."
    assert why["action"] == front_page.ACTIONS["security"]
    assert why["reach"] == "Reported by 4 independent publishers."
    assert "cloud" in why["relevant_to"]
    assert "publisher's excerpt" in why["basis"]
    release = public_article(
        row(
            "rel", "release-kubernetes-kubernetes", "Kubernetes v1.36.0", description=""
        )
    )
    assert front_page.why_it_matters(release)["action"] == front_page.RELEASE_ACTION
    plain = public_article(
        row("plain", "techcrunch", "A company hires a designer", description="")
    )
    assert front_page.why_it_matters(plain) is None


def test_lead_sentence_is_trimmed_at_a_word():
    long = "Word " * 80 + "end."
    sentence = front_page.lead_sentence(long, limit=40)
    assert sentence.endswith("…") and len(sentence) <= 41


def test_brief_spreads_topics_and_publishers_when_there_is_room():
    rows = [
        row(f"s{i}", "techcrunch", f"Startup number {i} raises a Series A round", age=1)
        for i in range(6)
    ]
    rows += [
        row(
            "verge", "the-verge", "Apple unveils a new laptop with a faster chip", age=3
        )
    ]
    brief = build_briefing(rows, limit=10)
    publishers = [article["publisher"] for article in brief["articles"]]
    assert len(publishers) == len(set(publishers))


def test_briefing_api_accepts_a_finishable_top_ten_and_rejects_oversized_requests(
    monkeypatch,
):
    monkeypatch.setattr(server, "get_store", lambda: None)
    monkeypatch.setattr(server, "intelligence_candidates", lambda *_: day())
    server._briefing_cache.clear()
    with TestClient(server.app) as client:
        data = client.get("/api/briefing?limit=10").json()
        assert data["limit"] == 10 and data["articles"][0]["why"]
        assert data["research"][0]["id"] == "paper"
        assert client.get("/api/briefing?limit=16").status_code == 422
        assert client.get("/api/briefing?hours=168&limit=15").status_code == 200
    server._briefing_cache.clear()


def test_indexed_corroboration_matches_comparing_every_report():
    from app.story_coverage import coverage_match, headline

    sources = ["bbc-tech", "guardian-tech", "the-verge", "techcrunch", "ars-technica", "wired", "zdnet", "engadget"]
    sources = [source for source in sources if source in BY_ID]
    stories = [
        OUTAGE,
        "Microsoft fixes Outlook sign-in failures affecting business customers",
        "Nvidia reports record data centre revenue as AI demand grows",
    ]
    pool = [
        row(f"{index}-{source}", source, stories[index % len(stories)], age=index % 5 + 1)
        for index, source in enumerate(sources * 3)
    ]
    pool.append(row("unrelated", sources[0], "Gardening club opens a community allotment"))

    def compare_all(anchor_row):
        anchor, seen = headline(anchor_row), {front_page.family_of(anchor_row)}
        for other in pool:
            family = front_page.family_of(other)
            if family not in seen and coverage_match(anchor, headline(other)):
                seen.add(family)
        return len(seen)

    counts = front_page.corroboration(pool, NOW)
    assert counts == {key["id"]: compare_all(key) for key in pool if key["id"] in counts}
    assert max(counts.values()) > 1 and counts["unrelated"] == 1


def test_brief_prepares_only_the_stories_it_considers(monkeypatch):
    from app import briefing

    calls = []

    def counting(article):
        calls.append(article["id"])
        return public_article(article)

    monkeypatch.setattr(briefing, "public_article", counting)
    sources = [source.id for source in BY_ID.values() if source.coverage == "reporting" and source.language == "en"][:60]
    rows = [row(f"story-{index}", source, f"Distinct headline number {index} about {source}") for index, source in enumerate(sources)]
    result = build_briefing(rows, limit=5)
    assert len(result["articles"]) == 5
    assert len(calls) < len(rows) / 2
