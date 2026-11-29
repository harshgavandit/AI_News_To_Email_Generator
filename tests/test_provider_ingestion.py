from datetime import UTC, datetime
import json
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient
from sqlalchemy import select

from app import server
from app.launch_store import Store, articles
from app.provider_ingestion import read_provider
from app.sources import BY_ID


NOW = datetime(2026, 11, 29, tzinfo=UTC)
DATE = "2026-11-28"
FOSDEM = b"""<schedule><day><room>
  <event><language>en</language><slug>valid_postgres_talk</slug>
    <title>Scaling PostgreSQL for high throughput</title><date>2025-02-02T15:00:00+01:00</date>
    <track>Database Engineering</track><duration>00:35</duration>
    <abstract>Learn how PostgreSQL handles concurrency and thread contention.</abstract>
    <persons><person>Jane Developer</person></persons>
    <links><link href="https://video.fosdem.org/2025/db/postgres.webm">Recording</link></links>
  </event>
  <event><language>en</language><slug>not_recorded</slug>
    <title>Scheduled but unrecorded</title><date>2025-02-02T16:00:00+01:00</date>
    <links><link href="https://evil.example/2025/video.mp4">Fake link</link></links>
  </event>
</room></day></schedule>"""


def from_json(source, payload, monkeypatch=None):
    def fetch(url, **kwargs):
        assert urlsplit(url).hostname == urlsplit(BY_ID[source].url).hostname
        if monkeypatch is not None:
            assert kwargs == {"headers": {"Authorization": "Bearer fixture"}}
        return json.dumps(payload).encode()

    return read_provider(BY_ID[source], fetch, now=NOW)


def test_fosdem_metadata_flows_to_archive_search_and_record_detail(
    research_database, monkeypatch
):
    source = BY_ID["fosdem-2025"]
    rows, status = read_provider(source, lambda _: FOSDEM, now=NOW)
    assert status["available"] and len(rows) == 1
    row = rows[0]
    assert row["duration_seconds"] == 2100
    assert (
        row["author"] == "Jane Developer" and row["category"] == "Database Engineering"
    )
    store = Store(research_database)
    try:
        store.migrate()
        store.ingest(source.id, rows, True)
        store.ingest(source.id, rows, True)
        store.prune()
        with store.engine.connect() as conn:
            assert conn.execute(select(articles.c.first_seen)).scalars().all() == [None]
        monkeypatch.setattr(server, "get_store", lambda: store)
        client = TestClient(server.app)
        assert client.get("/explore.html").status_code == 200
        response = client.get(
            "/api/news?hours=0&source=fosdem&kind=video&q=Jane%20Developer&catalog=false"
        )
        assert response.status_code == 200 and response.json()["total"] == 1
        assert response.json()["articles"][0]["duration_seconds"] == 2100
        assert client.get("/api/articles/" + row["id"]).status_code == 200
        assert (
            client.get("/api/news?hours=24&source=fosdem&catalog=false").json()["total"]
            == 0
        )
    finally:
        store.engine.dispose()


def test_fosdem_rejects_external_entities():
    xml = '<!DOCTYPE schedule SYSTEM "https://evil.example/dtd"><schedule/>'
    for encoding in ("utf-8", "utf-16"):
        rows, status = read_provider(
            BY_ID["fosdem-2025"], lambda _: xml.encode(encoding), now=NOW
        )
        assert not rows and status.get("error") == "invalid_metadata"


def test_scholarly_sources_share_identity_and_do_not_publish_abstracts(monkeypatch):
    monkeypatch.setenv("OPENALEX_API_KEY", "fixture")
    paper = {
        "display_name": "How distributed systems recover from failures",
        "publication_date": DATE,
        "doi": "https://doi.org/10.1111/TEST1",
        "language": "en",
        "type": "article",
        "abstract": "This should not be served.",
    }
    alex, status = from_json(
        "openalex-computing",
        {"results": [paper, {**paper, "language": "es"}]},
        monkeypatch,
    )
    dblp, dblp_status = from_json(
        "dblp-computing",
        {
            "results": {
                "bindings": [
                    {
                        "title": {"value": paper["display_name"]},
                        "doi": {"value": "10.1111/test1"},
                        "year": {"value": "2026"},
                        "venue": {"value": "ACM SOSP"},
                    }
                ]
            }
        },
    )
    assert status["available"] and dblp_status["available"]
    assert len(alex) == len(dblp) == 1
    assert alex[0]["description"] == "" and alex[0]["id"] == dblp[0]["id"]
    assert dblp[0]["publication_date_precision"] == "year"
    _, unavailable = read_provider(
        BY_ID["dblp-computing"],
        lambda _: b"<!doctype html><html>Challenge</html>",
        now=NOW,
    )
    assert unavailable.get("error") == "access_denied"


def test_standards_feed_preserves_draft_revision():
    def fetch(url):
        query = parse_qs(urlsplit(url).query)
        assert query["type"] == ["draft"] and "time__gte" in query
        return json.dumps(
            {
                "objects": [
                    {
                        "name": "draft-ietf-httpapi-example",
                        "rev": "04",
                        "title": "HTTP APIs with consistent retry behavior",
                        "time": DATE,
                    }
                ]
            }
        ).encode()

    rows, status = read_provider(BY_ID["ietf-drafts"], fetch, now=NOW)
    assert status["available"] and rows[0]["url"].endswith(
        "/draft-ietf-httpapi-example/04"
    )
    assert "Internet-Draft" in rows[0]["category"]


def test_hub_filters_private_and_gated_repositories_and_keeps_stated_license(
    monkeypatch,
):
    monkeypatch.setenv("HF_TOKEN", "fixture")
    public = {
        "id": "Qwen/Example",
        "createdAt": DATE,
        "tags": ["license:apache-2.0", "language:en"],
        "private": False,
    }
    rows, status = from_json(
        "hf-models-qwen",
        [public, {**public, "private": True}, {**public, "gated": "auto"}],
        monkeypatch,
    )
    assert status["available"] and len(rows) == 1
    assert rows[0]["description"] == "Stated license: apache-2.0."


def test_mcp_registry_keeps_active_tool_releases_and_canonical_registry_link():
    item = {
        "server": {
            "name": "io.test/developer-tool",
            "version": "1.2.3",
            "title": "Developer Tool",
            "description": "A tool for software development and debugging.",
        },
        "_meta": {
            "io.modelcontextprotocol.registry/official": {
                "status": "active",
                "isLatest": True,
                "publishedAt": DATE,
            }
        },
    }
    retired = {
        **item,
        "_meta": {
            "io.modelcontextprotocol.registry/official": {
                "status": "deprecated",
                "isLatest": True,
            }
        },
    }
    rows, status = from_json("mcp-registry", {"servers": [item, retired]})
    assert status["available"] and len(rows) == 1
    assert rows[0]["url"].endswith("io.test%2Fdeveloper-tool/versions/1.2.3")


def test_filing_connectors_validate_original_urls_and_label_document_types():
    rows, status = from_json(
        "sec-apple",
        {
            "filings": {
                "recent": {
                    "accessionNumber": ["0000320193-26-000001", "0000320193-26-000002"],
                    "filingDate": [DATE, DATE],
                    "form": ["8-K", "144"],
                    "primaryDocument": ["form8k.htm", "other.htm"],
                }
            }
        },
    )
    assert (
        status["available"]
        and len(rows) == 1
        and rows[0]["url"].endswith("/form8k.htm")
    )
    assert rows[0]["category"] == "SEC Form 8-K"
    eu, status = from_json(
        "eu-technology-law",
        {
            "results": {
                "bindings": [
                    {
                        "celex": {"value": "52026PC0123"},
                        "title": {
                            "value": "Proposal for a regulation establishing common rules for artificial intelligence infrastructure and the protection of personal data"
                        },
                        "date": {"value": DATE},
                    }
                ]
            }
        },
    )
    assert status["available"] and eu[0]["category"] == "EU preparatory document"


def test_stack_backoff_and_github_prereleases():
    item = {
        "is_answered": True,
        "link": "https://stackoverflow.com/questions/123",
        "title": "How do I use PostgreSQL transactions safely?",
        "creation_date": 1795650000,
        "owner": {
            "link": "https://stackoverflow.com/users/123",
            "display_name": "Example",
        },
    }
    rows, status = from_json(
        "stack-stackoverflow",
        {"backoff": 35, "items": [item, {**item, "is_answered": False}]},
    )
    assert len(rows) == 1 and rows[0]["author_url"] == item["owner"]["link"]
    assert (
        status["retry_after"] == 35
        and status["rate_limit_host"] == "api.stackexchange.com"
    )
    release = {
        "tag_name": "v1.2.3",
        "published_at": DATE,
        "html_url": "https://github.com/kubernetes/kubernetes/releases/tag/v1.2.3",
    }
    repos, status = from_json(
        "github-history-kubernetes", [release, {**release, "prerelease": True}]
    )
    assert status["available"] and len(repos) == 1
