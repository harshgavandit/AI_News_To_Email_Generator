"""Feed failures name their cause, and moved or oversized release feeds keep working."""

import json

import httpx
import pytest

from app import news
from app.provider_ingestion import read_provider
from app.sources import BY_ID


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (news.FeedRedirectRejected("x"), "feed_redirected"),
        (news.FeedRedirectLoop("x"), "redirect_loop"),
        (httpx.RemoteProtocolError("closed"), "protocol_error"),
        (httpx.ReadTimeout("slow"), "fetch_timeout"),
        (ValueError("Feed download limit exceeded"), "fetch_failed"),
    ],
)
def test_transport_failures_are_specific(error, reason):
    assert news.transport_failure(error) == reason


@pytest.mark.parametrize(
    ("status", "reason"),
    [
        (403, "access_denied"),
        (404, "feed_not_found"),
        (406, "request_rejected"),
        (451, "request_rejected"),
        (429, "rate_limited"),
        (503, "upstream_unavailable"),
    ],
)
def test_http_failures_are_specific(status, reason):
    assert news.feed_failure(status) == reason


def test_new_reasons_are_not_retried_within_the_same_sweep():
    from app.ingestion import TRANSIENT_ERRORS

    assert (
        not {"feed_redirected", "redirect_loop", "request_rejected"} & TRANSIENT_ERRORS
    )


def test_moved_react_repository_keeps_its_stored_release_links():
    source = BY_ID["github-history-react"]
    assert source.url.startswith("https://api.github.com/repos/react/react/releases")
    release = {
        "tag_name": "v19.3.1",
        "published_at": "2026-12-01T10:00:00Z",
        "html_url": "https://github.com/react/react/releases/tag/v19.3.1",
    }
    rows, status = read_provider(
        source, lambda url, headers=None: json.dumps([release]).encode()
    )
    assert status["available"] and len(rows) == 1
    assert rows[0]["url"] == "https://github.com/facebook/react/releases/tag/v19.3.1"


def test_uv_release_page_stays_under_the_download_cap():
    # 75 uv releases measured 7.4 MB on 3 December 2026; 30 measured 3.0 MB.
    assert BY_ID["github-history-uv"].url.endswith("per_page=25")
    assert all(
        BY_ID[f"github-history-{ident}"].url.endswith("per_page=75")
        for ident in ("kubernetes", "node")
    )


GITHUB_BLOG_FEED = """<?xml version="1.0"?><rss version="2.0"><channel><title>The GitHub Blog</title>
{items}</channel></rss>"""
ITEM = """<item><title>{title}</title><link>https://blog.github.com{path}</link>
<pubDate>{date}</pubDate><description>How we build and run GitHub at scale.</description></item>"""


def blog_feed():
    from datetime import UTC, datetime, timedelta

    date = (datetime.now(UTC) - timedelta(hours=3)).strftime(
        "%a, %d %b %Y %H:%M:%S +0000"
    )
    posts = [
        (
            "How we scaled our merge queue across services",
            "/engineering/infrastructure/merge-queue-scale/",
        ),
        (
            "Open source maintainers get new security tooling",
            "/open-source/maintainers/security-tooling/",
        ),
        (
            "GitHub availability report: November 2026",
            "/news-insights/company-news/github-availability-report-november-2026/",
        ),
        (
            "Copilot code review adds more agents",
            "/ai-and-ml/github-copilot/more-agents-code-review/",
        ),
    ]
    return GITHUB_BLOG_FEED.format(
        items="".join(ITEM.format(title=t, path=p, date=date) for t, p in posts)
    ).encode()


@pytest.mark.parametrize(
    ("source_id", "expected"),
    [
        ("github-blog", 4),
        ("github-engineering", ["/engineering/infrastructure/merge-queue-scale/"]),
        ("open-source-github", ["/open-source/maintainers/security-tooling/"]),
        (
            "github-availability",
            ["/news-insights/company-news/github-availability-report-november-2026/"],
        ),
    ],
)
def test_github_blog_sources_read_the_moved_blog(monkeypatch, source_id, expected):
    from urllib.parse import urlsplit

    source = BY_ID[source_id]
    assert urlsplit(source.url).hostname == "blog.github.com"
    monkeypatch.setattr(news, "fetch_bytes", lambda url, headers=None: blog_feed())
    rows, status = news.read_feed(source)
    assert status["available"] is True and "error" not in status
    paths = sorted(urlsplit(row["url"]).path.rstrip("/") + "/" for row in rows)
    assert (len(paths) == expected) if isinstance(expected, int) else paths == expected


def test_a_section_with_no_new_posts_is_not_a_failure(monkeypatch):
    feed = blog_feed().replace(
        b"/engineering/infrastructure/", b"/security/supply-chain/"
    )
    monkeypatch.setattr(news, "fetch_bytes", lambda url, headers=None: feed)
    rows, status = news.read_feed(BY_ID["github-engineering"])
    assert rows == [] and status["available"] is True and "error" not in status
