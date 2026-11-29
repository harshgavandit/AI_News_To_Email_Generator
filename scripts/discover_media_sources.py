"""Find public English tech media feeds for the existing reviewed source catalog."""

import argparse
from dataclasses import asdict
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
from urllib.parse import urlencode, urlsplit

import feedparser
import httpx

from app.article_metadata import public_link
from app.media_metadata import YOUTUBE_CHANNEL
from app.news import canonical_url, fetch_bytes
from app.sanitation import sanitize_text
from app.sources import DEFAULT_SOURCES, Source, validate_source

TOPICS = (
    ("AI agents machine learning research", "ai"),
    ("software architecture system design", "software"),
    ("cloud native Kubernetes DevOps", "software"),
    ("cybersecurity security engineering", "security"),
    ("tech startup founders technology", "startups"),
    ("chip design computer hardware", "chips"),
    ("robotics embedded systems engineering", "industry"),
    ("programming developer tools", "software"),
)
STOREFRONTS = ("us", "gb", "in", "au", "ca", "sg", "nz", "za", "ie")
PODCAST_HOSTS = frozenset(
    {
        "feeds.simplecast.com",
        "feeds.megaphone.fm",
        "feeds.transistor.fm",
        "feeds.buzzsprout.com",
        "feeds.libsyn.com",
        "rss.libsyn.com",
        "rss.art19.com",
        "feeds.captivate.fm",
        "feed.podbean.com",
        "feeds.acast.com",
        "feeds.redcircle.com",
        "www.omnycontent.com",
        "podcasts.files.bbci.co.uk",
    }
)
APPLE = "https://itunes.apple.com/search"
PODCAST_INDEX = "https://api.podcastindex.org/search"
YOUTUBE = "https://www.googleapis.com/youtube/v3/search"


def channel_feed(channel):
    return f"https://www.youtube.com/feeds/videos.xml?channel_id={channel}"


def options(week, provider):
    """Rotate storefronts without repeating the same search or paginating expensive queries."""
    if provider == "podcast-index":
        start = week % len(TOPICS)
        for term, topic in (TOPICS[start:] + TOPICS[:start])[:4]:
            yield {"term": term}, topic
        return
    for index, (term, topic) in enumerate(TOPICS):
        country = STOREFRONTS[(week + index) % len(STOREFRONTS)]
        params = (
            {
                "term": term,
                "country": country,
                "media": "podcast",
                "entity": "podcast",
                "limit": 8,
            }
            if provider == "podcast"
            else {
                "part": "snippet",
                "type": "channel",
                "q": term,
                "regionCode": country.upper(),
                "relevanceLanguage": "en",
                "maxResults": 8,
            }
        )
        yield params, topic


def feed_url(row, provider):
    if provider == "video":
        identity = row.get("id")
        channel = identity.get("channelId") if isinstance(identity, dict) else None
        return (
            channel_feed(channel)
            if isinstance(channel, str) and YOUTUBE_CHANNEL.fullmatch(channel)
            else ""
        )
    url = public_link(row.get("feedUrl"))
    parts = urlsplit(url)
    # Directory results can contain arbitrary URLs. Only fetch at exact reviewed
    # media hosts, and let the feed transport reject redirects to other domains.
    return (
        canonical_url(url)
        if parts.hostname in PODCAST_HOSTS and parts.path.strip("/")
        else ""
    )


def feed_candidate(url, topic, kind, fetch):
    parsed = feedparser.parse(fetch(url), response_headers={"content-location": url})
    label = sanitize_text(parsed.feed.get("title"), 120)
    language = parsed.feed.get("language", "").lower()
    if not parsed.version or not label or (language and language.split("-")[0] != "en"):
        return None
    if kind == "video":
        expected = url.partition("channel_id=")[2]
        if parsed.feed.get("yt_channelid") not in (
            expected,
            expected.removeprefix("UC"),
        ):
            return None
        hosts = ("youtube.com", "youtu.be")
    else:
        entries = parsed.entries[:40]
        if not any(
            any(
                link.get("rel") == "enclosure"
                and link.get("type", "").startswith("audio/")
                for link in item.get("links", [])
            )
            for item in entries
        ):
            return None
        # Require real episode permalinks. The player and enclosure URLs are not ingested.
        hosts = tuple(
            dict.fromkeys(
                (urlsplit(link).hostname or "").removeprefix("www.")
                for item in entries
                if (link := public_link(item.get("link")))
            )
        )[:6]
        if not hosts:
            return None
    ident = f"{kind}-{hashlib.sha256(url.encode()).hexdigest()[:16]}"
    return asdict(
        validate_source(
            Source(
                ident,
                "youtube" if kind == "video" else ident,
                label,
                kind,
                url,
                hosts,
                topic=topic,
                coverage="publisher",
                require_english=True,
                collection="Technology media",
                refresh_minutes=60,
            )
        )
    )


def discover(week, youtube_key="", *, fetch=fetch_bytes, search=None, maximum=20):
    urls = {source.url for source in DEFAULT_SOURCES}
    candidates: list[dict] = []
    errors: dict[str, str] = {}
    for provider, endpoint, headers in (
        ("podcast", APPLE, {}),
        ("podcast-index", PODCAST_INDEX, {}),
        ("video", YOUTUBE, {"X-Goog-Api-Key": youtube_key}),
    ):
        kind = "video" if provider == "video" else "podcast"
        if kind == "video" and not youtube_key:
            errors[kind] = "not_configured"
            continue
        discovered: dict[str, str] = {}
        for params, topic in options(week, provider):
            try:
                if search is not None:
                    payload = search(endpoint, params, headers)
                elif kind == "video":
                    payload = _youtube_search(params, headers)
                else:
                    payload = json.loads(fetch(endpoint + "?" + urlencode(params)))
                rows = payload.get("items" if kind == "video" else "results", [])
                added = 0
                for row in rows:
                    if (
                        isinstance(row, dict)
                        and (url := feed_url(row, kind))
                        and url not in urls
                        and url not in discovered
                    ):
                        discovered[url] = topic
                        added += 1
                        if (
                            added == 2
                        ):  # Reserve slots for different topics and storefronts.
                            break
            except httpx.HTTPStatusError as error:
                errors[provider] = f"http_{error.response.status_code}"
                if error.response.status_code in (401, 403, 429):
                    break
            except (
                httpx.HTTPError,
                OSError,
                ValueError,
                AttributeError,
                TypeError,
            ) as error:
                errors[provider] = type(error).__name__
        for url, topic in list(discovered.items())[:maximum]:
            try:
                if (candidate := feed_candidate(url, topic, kind, fetch)) is not None:
                    candidates.append(candidate)
                    urls.add(url)
            except (
                httpx.HTTPError,
                OSError,
                ValueError,
                AttributeError,
                TypeError,
            ) as error:
                errors[f"{kind}_feed"] = type(error).__name__
    return candidates, errors


def _youtube_search(params, headers):
    # API credentials are header-only and can never appear in feed URLs.
    with httpx.Client(timeout=8, follow_redirects=False, trust_env=False) as client:
        response = client.get(YOUTUBE, params=params, headers=headers)
        response.raise_for_status()
        return response.json()


def main():
    import os

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--week", type=int, default=int(datetime.now(UTC).timestamp() // (7 * 86400))
    )
    args = parser.parse_args()
    rows, errors = discover(args.week, os.getenv("YOUTUBE_DATA_API_KEY", ""))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps({"candidates": len(rows), "errors": errors}))


if __name__ == "__main__":
    main()
