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


def test_openalex_top_venues_is_an_additional_query_and_the_original_is_unchanged(monkeypatch):
    monkeypatch.delenv("OPENALEX_API_KEY", raising=False)
    seen = {}

    def fetch(url, **kwargs):
        seen[url] = parse_qs(urlsplit(url).query)["filter"][0]
        return json.dumps({"results": [{
            "display_name": "Scaling a storage engine to a million writes a second",
            "publication_date": DATE, "doi": "https://doi.org/10.1145/TEST2",
            "language": "en", "type": "article",
            "primary_location": {"source": {"display_name": "Proceedings of the ACM on Management of Data"}},
        }]}).encode()

    original, original_status = read_provider(BY_ID["openalex-computing"], fetch, now=NOW)
    venues, venue_status = read_provider(BY_ID["openalex-top-venues"], fetch, now=NOW)
    original_filter, venue_filter = seen.values()
    assert "primary_topic.field.id:17" in original_filter and "primary_location" not in original_filter
    assert "from_publication_date:2026-11-08" in original_filter
    assert "primary_location.source.id:S4363606243|" in venue_filter and "from_publication_date:2026-09-30" in venue_filter
    assert original_status["available"] and venue_status["available"]
    # The same paper from both queries is one archive record.
    assert original[0]["id"] == venues[0]["id"] and venues[0]["description"] == ""


def test_hugging_face_daily_papers_link_to_arxiv_without_summaries():
    payload = [
        {"paper": {"id": "2612.10857", "title": "Proximal Actor-Critic Methods for Reinforcement Learning", "publishedAt": "2026-11-27T00:00:00.000Z",
                   "summary": "Never stored.", "authors": [{"name": "Zikang Shan"}, {"name": "Han Zhong"}],
                   "organization": {"fullname": "Peking University"}, "upvotes": 4},
         "title": "Proximal Actor-Critic", "summary": "Never stored."},
        {"paper": {"id": "../evil", "title": "Bad id", "publishedAt": DATE}},
        {"paper": "not an object"},
    ]
    rows, status = read_provider(BY_ID["hf-daily-papers"], lambda url: json.dumps(payload).encode(), now=NOW)
    assert status["available"] and len(rows) == 1
    paper = rows[0]
    assert paper["url"] == "https://arxiv.org/abs/2612.10857" and paper["publisher"] == "arXiv"
    assert paper["description"] == "" and "Never stored" not in json.dumps(paper)
    assert paper["kind"] == "research" and "hugging face daily papers" in paper["tags"]


def test_ieee_xplore_needs_its_key_and_keeps_metadata_only(monkeypatch):
    source = BY_ID["ieee-xplore-conferences"]
    monkeypatch.delenv("IEEE_XPLORE_API_KEY", raising=False)
    called = []
    rows, status = read_provider(source, lambda url: called.append(url) or b"{}", now=NOW)
    assert not called and not rows and status["available"], "no key: nothing is fetched and nothing fails"

    monkeypatch.setenv("IEEE_XPLORE_API_KEY", "fixture-key")
    payload = {"total_records": 3, "articles": [
        {"title": "Fault-tolerant scheduling for edge clusters", "doi": "10.1109/TEST.2026.1",
         "insert_date": "20261120", "publication_title": "2026 IEEE Cloud Computing Conference",
         "authors": {"authors": [{"full_name": "A. Author"}]}, "abstract": "Never stored.", "article_number": "111"},
        {"title": "Testing large language model agents", "publication_date": "5-8 Nov. 2026",
         "article_number": "222", "publication_title": "ICSE Workshops"},
        {"title": "No date at all", "article_number": "333"},
    ]}

    def fetch(url):
        query = parse_qs(urlsplit(url).query)
        assert query["apikey"] == ["fixture-key"] and query["content_type"] == ["Conferences"]
        assert query["max_records"] == ["50"]
        return json.dumps(payload).encode()

    rows, status = read_provider(source, fetch, now=NOW)
    assert status["available"] and [row["url"] for row in rows] == [
        "https://doi.org/10.1109/test.2026.1", "https://ieeexplore.ieee.org/document/222"]
    assert rows[0]["published_at"].startswith("2026-11-20") and rows[1]["published_at"].startswith("2026-11-01")
    assert all(row["description"] == "" for row in rows) and "Never stored" not in json.dumps(rows)
    assert "fixture-key" not in json.dumps(status)


def test_a_refused_ieee_key_is_not_treated_as_a_publisher_block(monkeypatch):
    import httpx
    monkeypatch.setenv("IEEE_XPLORE_API_KEY", "fixture-key")

    def refuse(url):
        request = httpx.Request("GET", url)
        raise httpx.HTTPStatusError("refused", request=request, response=httpx.Response(403, request=request))

    rows, status = read_provider(BY_ID["ieee-xplore-conferences"], refuse, now=NOW)
    assert not rows and status["error"] == "api_key_refused"
    assert "fixture-key" not in json.dumps(status)


def test_sweeps_receive_the_ieee_key_from_a_github_secret():
    from pathlib import Path
    workflow = Path(__file__).parents[1].joinpath(".github/workflows/refresh-feeds.yml").read_text()
    assert "IEEE_XPLORE_API_KEY: ${{ secrets.IEEE_XPLORE_API_KEY }}" in workflow
    assert "SEMANTIC_SCHOLAR_API_KEY: ${{ secrets.SEMANTIC_SCHOLAR_API_KEY }}" in workflow


def test_new_paper_sources_never_reach_model_written_summaries():
    """Headline-only papers carry no excerpt, so Curiosity never sends them for a model summary."""
    from app.curiosity import is_curiosity_candidate
    for source_id in ("openalex-top-venues", "openalex-more-venues", "hf-daily-papers", "ieee-xplore-conferences", "semantic-scholar-cited"):
        source = BY_ID[source_id]
        assert source.headline_only and source.kind == "research"
        assert not is_curiosity_candidate({
            "source_id": source_id, "title": "Scaling distributed databases with consensus and sharding",
            "description": "", "published_at": f"{DATE}T00:00:00+00:00"})


S2_TEST_KEY = "xxx"


def test_semantic_scholar_sends_its_key_as_a_header_and_keeps_new_cited_papers(monkeypatch):
    from app import provider_ingestion
    source = BY_ID["semantic-scholar-cited"]
    monkeypatch.delenv("SEMANTIC_SCHOLAR_API_KEY", raising=False)
    called = []
    rows, status = read_provider(source, lambda url, **kwargs: called.append(url) or b"{}", now=NOW)
    assert not called and not rows and status["available"], "no key: nothing is fetched and nothing fails"

    monkeypatch.setenv("SEMANTIC_SCHOLAR_API_KEY", S2_TEST_KEY)
    monkeypatch.setattr(provider_ingestion, "_semantic_scholar_last", 0.0)
    paper = {"title": "Serving large language models with disaggregated prefill and decode",
             "publicationDate": "2026-11-20", "citationCount": 12, "venue": "OSDI",
             "authors": [{"name": "A. Author"}], "url": "https://www.semanticscholar.org/paper/abc"}
    payload = {"total": 4, "data": [
        {**paper, "externalIds": {"DOI": "10.1145/TEST.3"}},
        {**paper, "title": "A preprint on retrieval for agents and tools at scale",
         "externalIds": {"ArXiv": "2611.01234"}},
        {**paper, "title": "An older journal paper re-indexed with a new date",
         "externalIds": {"DOI": "10.1109/ACCESS.2023.3262020"}},
        {**paper, "title": "A brand new paper that nobody has cited yet at all", "citationCount": 0,
         "externalIds": {"DOI": "10.1145/TEST.4"}},
    ]}

    def fetch(url, **kwargs):
        assert kwargs == {"headers": {"x-api-key": S2_TEST_KEY}}
        query = parse_qs(urlsplit(url).query)
        assert S2_TEST_KEY not in url and query["sort"] == ["citationCount:desc"]
        assert query["publicationDateOrYear"] == ["2026-08-31:"]
        return json.dumps(payload).encode()

    rows, status = read_provider(source, fetch, now=NOW)
    assert status["available"] and [row["url"] for row in rows] == [
        "https://doi.org/10.1145/test.3", "https://arxiv.org/abs/2611.01234"]
    assert all(row["description"] == "" for row in rows) and S2_TEST_KEY not in json.dumps(status)


def test_semantic_scholar_requests_stay_under_one_a_second():
    from app import provider_ingestion
    clock = [100.0]
    waits = []

    def sleep(seconds):
        waits.append(round(seconds, 2))
        clock[0] += seconds

    fetch = lambda url, headers: b"{}"  # noqa: E731
    provider_ingestion._semantic_scholar_last = 0.0
    provider_ingestion.semantic_scholar_get(fetch, "u", "k", clock=lambda: clock[0], sleep=sleep)
    clock[0] += 0.3
    provider_ingestion.semantic_scholar_get(fetch, "u", "k", clock=lambda: clock[0], sleep=sleep)
    assert waits == [0.8]


def test_a_refused_semantic_scholar_key_is_not_treated_as_a_publisher_block(monkeypatch):
    import httpx
    from app import provider_ingestion
    monkeypatch.setenv("SEMANTIC_SCHOLAR_API_KEY", S2_TEST_KEY)
    monkeypatch.setattr(provider_ingestion, "_semantic_scholar_last", 0.0)

    def refuse(url, **kwargs):
        request = httpx.Request("GET", url)
        raise httpx.HTTPStatusError("refused", request=request, response=httpx.Response(403, request=request))

    rows, status = read_provider(BY_ID["semantic-scholar-cited"], refuse, now=NOW)
    assert not rows and status["error"] == "api_key_refused"



def test_key_errors_log_the_provider_code_but_never_the_key(monkeypatch, caplog):
    import httpx
    import logging
    monkeypatch.setenv("IEEE_XPLORE_API_KEY", "fixture-ieee-secret")

    def inactive(url):
        request = httpx.Request("GET", url)
        response = httpx.Response(403, request=request, headers={"X-Mashery-Error-Code": "ERR_403_DEVELOPER_INACTIVE"})
        raise httpx.HTTPStatusError("refused " + url, request=request, response=response)

    with caplog.at_level(logging.WARNING, logger="app.provider_ingestion"):
        rows, status = read_provider(BY_ID["ieee-xplore-conferences"], inactive, now=NOW)
    assert status["error"] == "api_key_refused"
    assert "status=403 x-mashery-error-code=ERR_403_DEVELOPER_INACTIVE" in caplog.text
    assert "fixture-ieee-secret" not in caplog.text and "fixture-ieee-secret" not in json.dumps(status)


def test_an_unexpected_ieee_reply_logs_only_its_shape(monkeypatch, caplog):
    import logging
    monkeypatch.setenv("IEEE_XPLORE_API_KEY", "fixture-ieee-secret")
    with caplog.at_level(logging.WARNING, logger="app.provider_ingestion"):
        rows, status = read_provider(BY_ID["ieee-xplore-conferences"],
                                     lambda url: json.dumps({"error": "x", "message": "y"}).encode(), now=NOW)
    assert status["error"] == "invalid_metadata" and "shape=error message" in caplog.text


def test_openalex_more_venues_is_a_third_additive_query(monkeypatch):
    from app.provider_ingestion import OPENALEX_MORE_VENUES, OPENALEX_TOP_VENUES
    monkeypatch.delenv("OPENALEX_API_KEY", raising=False)
    seen = []

    def fetch(url, **kwargs):
        seen.append(parse_qs(urlsplit(url).query)["filter"][0])
        return json.dumps({"results": [{
            "display_name": "Disaggregated memory for warehouse-scale computers",
            "publication_date": DATE, "doi": "https://doi.org/10.1145/TEST3",
            "language": "en", "type": "conference-paper",
            "primary_location": {"source": {"display_name": "ASPLOS"}},
        }]}).encode()

    items, status = read_provider(BY_ID["openalex-more-venues"], fetch, now=NOW)
    assert status["available"] and items[0]["url"] == "https://doi.org/10.1145/test3"
    assert "primary_location.source.id:S4210191458|" in seen[0] and "from_publication_date:2026-09-30" in seen[0]
    assert not OPENALEX_MORE_VENUES.keys() & OPENALEX_TOP_VENUES.keys(), "venues are never queried twice"
    source = BY_ID["openalex-more-venues"]
    assert source.headline_only and source.kind == "research" and source.integration == "openalex-api"


def test_round_thirteen_paper_feeds_are_added_on_top():
    """24 more arXiv lists and 13 Crossref journals (checked in a browser on 2026-12-11: every arXiv
    list returned entries; every journal returned dated journal articles from the last 90 days)."""
    with open("docs/research/source-candidates-2026-12-11-round13-papers.json", encoding="utf-8") as handle:
        pack = json.load(handle)
    assert len(pack) == 37
    for row in pack:
        source = BY_ID[row["id"]]
        assert source.enabled and source.url == row["url"] and source.kind == "research"
    new = {row["id"] for row in pack}
    older = {source.url for source in BY_ID.values() if source.id not in new}
    assert not older & {row["url"] for row in pack}, "no feed the catalog already reads"
    assert len({row["url"] for row in pack}) == len(pack)
