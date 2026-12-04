"""Shared front-page payloads come from GitHub's snapshots; the site computes them only as a fallback."""

import json
import time
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app import curiosity, curiosity_api, server, snapshots
from app.launch_store import Store
from app.sources import BY_ID
from scripts import run_site_jobs


def story(ident, source_id, title, hours=1):
    source = BY_ID[source_id]
    return {
        "id": ident,
        "source_id": source.id,
        "source": source.group,
        "publisher": source.label,
        "kind": source.kind,
        "category": "Technology",
        "title": title,
        "description": "Publisher excerpt.",
        "url": f"https://{source.hosts[0]}/{ident}",
        "published_at": (datetime.now(UTC) - timedelta(hours=hours)).isoformat(),
    }


def archive(tmp_path, monkeypatch):
    store = Store(f"sqlite:///{tmp_path / 'snapshots.db'}")
    store.migrate()
    monkeypatch.setattr(server, "get_store", lambda: store)
    monkeypatch.setattr(curiosity_api, "get_store", lambda: store)
    store.ingest(
        "bbc-tech",
        [
            story(
                "outage",
                "bbc-tech",
                "Cloud provider outage disrupts thousands of services",
            )
        ],
        True,
    )
    store.ingest(
        "guardian-tech",
        [
            story(
                "chips",
                "guardian-tech",
                "Chipmaker announces new export controls response",
                2,
            )
        ],
        True,
    )
    return store


def test_github_snapshots_match_what_the_site_would_compute(tmp_path, monkeypatch):
    store = archive(tmp_path, monkeypatch)
    statuses = snapshots.build_all(store)
    assert all(
        status.startswith("built") or status == "empty"
        for key, status in statuses.items() if key != "brief notes"
    ), statuses
    assert statuses["headlines"].startswith("built") and statuses[
        "briefing:24:10"
    ].startswith("built")
    computed = json.loads(json.dumps(server.compute_headlines(store), default=str))
    assert snapshots.read(store, "headlines") == computed
    briefing = json.loads(
        json.dumps(server.compute_briefing(store, 24, 10), default=str)
    )
    stored = snapshots.read(store, "briefing:24:10")
    assert [a["id"] for a in stored["articles"]] == [
        a["id"] for a in briefing["articles"]
    ]


def test_site_serves_the_snapshot_without_computing(tmp_path, monkeypatch):
    store = archive(tmp_path, monkeypatch)
    snapshots.build_all(store)

    def no_compute(*args, **kwargs):
        raise AssertionError("the site computed a payload GitHub had already built")

    # Two stories make no trending topics, so that snapshot is empty and the site computes it.
    for name in ("compute_headlines", "compute_signals", "compute_briefing"):
        monkeypatch.setattr(server, name, no_compute)
    monkeypatch.setattr(curiosity_api, "build_shelf", no_compute)
    monkeypatch.setattr(
        curiosity_api, "_shelf_cache", curiosity_api.Cache("test-shelf", shared=False)
    )
    client = TestClient(server.app)
    assert client.get("/api/headlines").json()["articles"]
    assert client.get("/api/briefing?limit=10").json()["articles"]
    assert client.get("/api/signals").status_code == 200
    assert client.get("/api/curiosity/cards?limit=12").json()["cards"]


def test_snapshot_storage_failure_logs_only_error_type(caplog):
    store = Mock()
    store.engine.connect.side_effect = SQLAlchemyError("storage unavailable")
    with caplog.at_level("INFO", logger=snapshots.__name__):
        assert snapshots.read(store, "headlines") is None
    messages = [
        record.getMessage()
        for record in caplog.records
        if record.name == snapshots.__name__
    ]
    assert messages == ["snapshot_unavailable error_type=SQLAlchemyError"]


def test_old_or_missing_snapshots_fall_back_to_computing(tmp_path, monkeypatch):
    store = archive(tmp_path, monkeypatch)
    assert snapshots.read(store, "headlines") is None, "no snapshot yet"
    snapshots.write(
        store,
        "headlines",
        {"articles": [{"id": "old"}]},
        now=time.time() - snapshots.MAX_AGE - 60,
    )
    assert snapshots.read(store, "headlines") is None
    response = TestClient(server.app).get("/api/headlines")
    assert response.status_code == 200 and "old" not in [
        a["id"] for a in response.json()["articles"]
    ]


def test_one_failing_builder_does_not_stop_the_others(tmp_path, monkeypatch):
    store = archive(tmp_path, monkeypatch)

    def broken(store_):
        raise RuntimeError("model unavailable")

    monkeypatch.setattr(server, "compute_signals", broken)
    statuses = snapshots.build_all(store)
    assert statuses["signals"] == "failed" and statuses["headlines"].startswith("built")
    assert run_site_jobs.build_snapshots() == 0


def test_shared_public_reads_are_cached_by_the_cdn(tmp_path, monkeypatch):
    archive(tmp_path, monkeypatch)
    client = TestClient(server.app)
    for path in (
        "/api/sources",
        "/api/signals",
        "/api/headlines",
        "/api/briefing?limit=10",
        "/api/curiosity/cards?limit=12",
        "/api/news?hours=24&limit=50&sort=latest&catalog=0",
    ):
        response = client.get(path)
        assert response.headers.get(
            "Vercel-CDN-Cache-Control"
        ) == server.SHARED_CDN or "s-maxage=300" in response.headers.get(
            "Vercel-CDN-Cache-Control", ""
        ), path
    # Searches and personal requests are never shared.
    assert (
        "Vercel-CDN-Cache-Control"
        not in client.get("/api/news?hours=24&limit=12&q=outage").headers
    )


def test_faster_duplicate_check_gives_the_same_answers():
    seeds = list(curiosity.CURATED_CURIOSITY)
    probes = seeds[:40] + [
        {**seed, "url": seed["url"] + "?ref=x", "title": seed["title"] + " (updated)"}
        for seed in seeds[:40]
    ]
    probes += [
        {
            "url": "https://example.org/new",
            "title": "An entirely different engineering story about queues",
        }
    ]
    seen = curiosity._SeenIdentities(seeds)
    for probe in probes:
        assert seen.contains(curiosity._identity(probe)) == curiosity._is_duplicate(
            probe, seeds
        )


def test_catch_up_uses_the_shared_event_pool_and_falls_back(tmp_path, monkeypatch):
    from app import event_intelligence, insight_api

    store = archive(tmp_path, monkeypatch)
    calls = []
    real = event_intelligence.catalog
    monkeypatch.setattr(
        event_intelligence, "catalog", lambda *a, **k: calls.append(k) or real(*a, **k)
    )
    insight_api.shared_event_pool(store, 720)
    assert len(calls) == 1, "no snapshot yet: read live"
    snapshots.write(store, "events:720", [{"id": "from-github"}])
    assert (
        insight_api.shared_event_pool(store, 720) == [{"id": "from-github"}]
        and len(calls) == 1
    )
    first, second = (
        insight_api.shared_event_pool(store, 720),
        insight_api.shared_event_pool(store, 720),
    )
    first[0]["change"] = "updated"
    assert "change" not in second[0], "each request annotates its own copy"
    insight_api.shared_event_pool(store, 168)
    assert len(calls) == 2, "other windows are read live"


def test_reader_catalog_is_reused_only_on_vercel_production(tmp_path, monkeypatch):
    from app import ingestion

    store = archive(tmp_path, monkeypatch)
    calls = []
    real = ingestion.source_catalog
    monkeypatch.setattr(
        ingestion, "source_catalog", lambda *a, **k: calls.append(1) or real(*a, **k)
    )
    monkeypatch.setattr(ingestion, "_public_catalogs", {})
    ingestion.public_source_catalog(store)
    ingestion.public_source_catalog(store)
    assert len(calls) == 2, "locally and on GitHub every read is live"
    monkeypatch.setenv("VERCEL_ENV", "production")
    ingestion.public_source_catalog(store)
    ingestion.public_source_catalog(store)
    assert len(calls) == 3


def test_source_catalog_is_served_from_the_snapshot(tmp_path, monkeypatch):
    store = archive(tmp_path, monkeypatch)
    statuses = snapshots.build_all(store)
    assert statuses["sources"].startswith("built")
    expected = json.loads(json.dumps(server.compute_sources(store), default=str))
    monkeypatch.setattr(
        server,
        "compute_sources",
        lambda store_: (_ for _ in ()).throw(AssertionError("computed")),
    )
    response = TestClient(server.app).get("/api/sources")
    assert response.status_code == 200 and response.json() == expected


def test_an_old_snapshot_is_still_served_instead_of_recomputed(tmp_path, monkeypatch):
    # Stories change only when GitHub runs, so a copy from two days ago is still the right answer.
    store = archive(tmp_path, monkeypatch)
    snapshots.write(store, "headlines", {"articles": [{"id": "kept"}]}, now=time.time() - 2 * 86400)
    assert snapshots.read(store, "headlines") == {"articles": [{"id": "kept"}]}


def test_github_builds_every_shared_page_the_site_reads(tmp_path, monkeypatch):
    from app import trackers

    store = archive(tmp_path, monkeypatch)
    statuses = snapshots.build_all(store)
    for key in ("catalog:archive", "catalog:public", "news:24:12", "news:24:24", "news:24:50",
                "curiosity-media", "curiosity-popular:30", *(f"tracker:{kind}" for kind in trackers.KINDS)):
        assert statuses[key].startswith("built"), (key, statuses[key])


def test_home_news_trackers_and_curiosity_lists_never_compute_on_the_site(tmp_path, monkeypatch):
    from app import trackers

    store = archive(tmp_path, monkeypatch)
    monkeypatch.setattr(trackers, "get_store", lambda: store)
    snapshots.build_all(store)
    for cache in (server._news_cache, trackers._tracker_cache, curiosity_api._media_cache,
                  curiosity_api._popular_cache):
        monkeypatch.setattr(cache, "get", lambda *a, **k: (None, False))

    def computed(*args, **kwargs):
        raise AssertionError("computed on the site although GitHub stored it")

    monkeypatch.setattr(server, "load_archive_page", computed)
    monkeypatch.setattr(trackers, "build", computed)
    monkeypatch.setattr(curiosity_api, "build_curiosity_media", computed)
    monkeypatch.setattr(curiosity_api, "popular_cards", computed)
    client = TestClient(server.app)
    home = client.get("/api/news?hours=24&source=all&topic=all&region=&publisher=&q=&kind=all&sort=latest&limit=12")
    assert home.status_code == 200 and {a["id"] for a in home.json()["articles"]} >= {"outage", "chips"}
    assert home.json()["sources"] and "sources" not in snapshots.read(store, "news:24:12")
    assert client.get("/api/news?hours=24&limit=50&sort=latest&catalog=0").status_code == 200
    for kind in trackers.KINDS:
        assert client.get(f"/api/trackers/{kind}").status_code == 200, kind
    assert client.get("/api/curiosity/media").status_code == 200
    assert client.get("/api/curiosity/popular").status_code == 200


def test_production_catalog_reads_githubs_copy(tmp_path, monkeypatch):
    from app import ingestion

    store = archive(tmp_path, monkeypatch)
    snapshots.write(store, "catalog:public", [{"id": "from-github"}])
    monkeypatch.setenv("VERCEL_ENV", "production")
    monkeypatch.setattr(ingestion, "_public_catalogs", {})
    monkeypatch.setattr(ingestion, "source_catalog", Mock(side_effect=AssertionError("computed")))
    assert ingestion.public_source_catalog(store, include_archive=False) == [{"id": "from-github"}]
    # Without a stored copy the site still computes it.
    monkeypatch.setattr(ingestion, "source_catalog", Mock(return_value=[{"id": "live"}]))
    assert ingestion.public_source_catalog(store, include_archive=True) == [{"id": "live"}]


def test_filtered_news_pages_are_not_served_from_the_home_copy():
    assert server.news_snapshot_key(server.home_news_filters(12)) == "news:24:12"
    assert server.news_snapshot_key({**server.home_news_filters(12), "topic": "ai"}) is None
    assert server.news_snapshot_key({**server.home_news_filters(12), "hours": server.TimeWindow.week}) is None
    assert server.news_snapshot_key(server.home_news_filters(7)) is None
