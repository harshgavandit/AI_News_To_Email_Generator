from datetime import UTC, datetime

from app import ingestion
from app.launch_store import Store
from app.media_metadata import PODCAST_FEED_ENTRIES
from app.news import HISTORICAL_RSS_REVISION, canonical_url, read_feed
from app.sources import BY_ID
from scripts.check_source_pack import english_enough
from scripts.discover_media_sources import APPLE, PODCAST_INDEX, YOUTUBE, channel_feed, discover


def test_directory_candidates_use_feed_metadata_and_never_follow_unreviewed_urls():
    channel = "UC" + "X" * 22
    podcast = "https://feeds.transistor.fm/new-technology-show"
    queried = []
    fetched = []

    def search(endpoint, params, headers):
        queried.append(params.get("country", params.get("regionCode")))
        if endpoint == APPLE:
            assert not headers
            return {
                "results": [
                    {"feedUrl": "https://internal.example/private"},
                    {"feedUrl": podcast},
                ]
            }
        if endpoint == PODCAST_INDEX:
            assert not headers and "term" in params
            return {"results": [{"feedUrl": podcast}]}
        assert endpoint == YOUTUBE and headers == {"X-Goog-Api-Key": "fixture"}
        assert "key" not in params
        return {
            "items": [
                {
                    "id": {"channelId": channel},
                    "snippet": {"title": "Directory title is unused"},
                }
            ]
        }

    def fetch(url):
        fetched.append(url)
        if url == podcast:
            return b'<rss version="2.0"><channel><title>A technology podcast</title><language>en-us</language><item><title>Episode</title><link>https://publisher.example/episode</link><enclosure url="https://cdn.example/a.mp3" type="audio/mpeg" length="42"/></item></channel></rss>'
        assert url == channel_feed(channel)
        return f'<feed xmlns="http://www.w3.org/2005/Atom" xmlns:yt="http://www.youtube.com/xml/schemas/2015"><title>Publisher Atom title</title><yt:channelId>{channel[2:]}</yt:channelId></feed>'.encode()

    candidates, errors = discover(72, "fixture", fetch=fetch, search=search)
    assert not errors
    assert fetched == [podcast, channel_feed(channel)]
    assert len(queried) == 20 and len(set(queried[:8])) == 8
    assert [row["label"] for row in candidates] == [
        "A technology podcast",
        "Publisher Atom title",
    ]
    assert candidates[0]["hosts"] == ("publisher.example",)
    assert all(row["require_english"] for row in candidates)


def test_youtube_aliases_share_the_canonical_archive_identity():
    video = "AbCDefGhIj0"
    canonical = f"https://www.youtube.com/watch?v={video}"
    for link in (
        f"https://youtu.be/{video}?si=tracking",
        f"https://m.youtube.com/watch?v={video}&list=PL123",
        f"https://youtube.com/live/{video}",
        f"{canonical}&feature=youtu.be",
    ):
        assert canonical_url(link) == canonical
    assert canonical_url("https://notyoutube.com/watch?v=" + video) != canonical


def test_podcast_index_adds_a_candidate_when_apple_has_no_matches():
    podcast = "https://rss.libsyn.com/shows/distributed-systems"

    def search(endpoint, params, headers):
        assert not headers
        return {"results": [{"feedUrl": podcast}]} if endpoint == PODCAST_INDEX else {"results": []}

    def fetch(url):
        assert url == podcast
        return (b'<rss version="2.0"><channel><title>Distributed Systems Show</title><language>en</language>'
                b'<item><title>Databases at scale</title><link>https://example.org/episode</link>'
                b'<enclosure url="https://example.org/episode.mp3" type="audio/mpeg" length="1"/>'
                b'</item></channel></rss>')

    candidates, errors = discover(72, fetch=fetch, search=search)
    assert errors == {"video": "not_configured"}
    assert len(candidates) == 1 and candidates[0]["url"] == podcast


def test_podcast_rss_reads_deeper_history_and_extracts_duration(monkeypatch):
    source = BY_ID["devops-docker-talk"]
    host = source.hosts[0]
    entries = "".join(
        f"<item><title>Designing reliable distributed systems, episode {index}</title>"
        f"<link>https://{host}/episodes/{index}</link><pubDate>Sat, 15 Jul 2017 00:00:00 GMT</pubDate>"
        "<itunes:duration>01:02:03</itunes:duration></item>"
        for index in range(PODCAST_FEED_ENTRIES + 1)
    )
    body = f'<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"><channel><title>Engineering</title>{entries}</channel></rss>'
    monkeypatch.setattr("app.news.fetch_bytes", lambda _: body.encode())
    items, health = read_feed(source)
    assert health["available"] and len(items) == PODCAST_FEED_ENTRIES
    assert items[0]["duration_seconds"] == 3723
    assert (
        datetime.fromisoformat(items[-1]["published_at"]).astimezone(UTC).year == 2017
    )


def test_new_media_requires_verified_english_feed_samples():
    source = BY_ID["devops-docker-talk"]
    assert english_enough(source, 10, 8, 0)
    assert not english_enough(source, 10, 7, 0)
    assert not english_enough(source, 10, 9, 1)


def test_valid_video_feed_with_only_shorts_is_quiet(monkeypatch):
    body = b"""<feed xmlns="http://www.w3.org/2005/Atom">
      <title>Creator</title><entry><title>A short clip</title>
      <link href="https://www.youtube.com/shorts/AbCDefGhIj0"/>
      <published>2023-07-15T00:00:00Z</published></entry>
    </feed>"""
    monkeypatch.setattr("app.news.fetch_bytes", lambda _: body)
    items, status = read_feed(BY_ID["coding-train"])
    assert items == []
    assert status["available"] and status["observed_entries"] == 1


def test_updated_parser_reprocesses_available_feed_then_reuses_conditional_requests(
    tmp_path, monkeypatch
):
    source = BY_ID["js-party-podcast"]
    store = Store(f"sqlite:///{tmp_path / 'archive.db'}")
    previous = {
        "resource_url": source.url,
        "etag": '"unchanged"',
        "last_modified": None,
    }
    store.ingest(source.id, [], True, feed_url=source.url, validators=previous)
    calls = []

    def read(candidate, *, validators):
        calls.append(validators)
        assert candidate == source
        return [], {
            "available": True,
            "validators": {**previous, "parser_revision": HISTORICAL_RSS_REVISION},
        }

    monkeypatch.setattr(ingestion, "read_feed", read)
    monkeypatch.setattr(ingestion, "DEFAULT_SOURCES", (source,))
    try:
        ingestion.refresh_sources(store, source_ids={source.id})
        ingestion.refresh_sources(store, source_ids={source.id})
        assert calls[0] == {}
        assert calls[1]["etag"] == '"unchanged"'
    finally:
        store.engine.dispose()
