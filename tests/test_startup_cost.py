"""A cold start of the site should not load libraries that only model calls and agents use."""

import subprocess
import sys

from app import server, snapshots


def test_heavy_libraries_load_only_when_used():
    code = (
        "import sys, app.server; "
        "print(sorted(m for m in ('openai', 'langgraph') if m in sys.modules))"
    )
    loaded = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    ).stdout
    assert loaded.strip() == "[]"


def test_search_box_authors_come_from_githubs_copy(tmp_path, monkeypatch):
    from app.cache import Cache
    from app.launch_store import Store

    store = Store(f"sqlite:///{tmp_path / 'authors.db'}")
    store.migrate()
    monkeypatch.setattr(server, "get_store", lambda: store)
    monkeypatch.setattr(server, "_suggest_cache", Cache("test-authors"))
    snapshots.write(
        store,
        "authors",
        {"authors": [{"id": "ada", "name": "Ada Lovelace", "publisher": "Wired"}]},
    )

    def computed(store_):
        raise AssertionError("computed on the site although GitHub stored it")

    monkeypatch.setattr(server, "compute_authors", computed)
    assert server.recent_authors() == [
        {"id": "ada", "name": "Ada Lovelace", "publisher": "Wired"}
    ]
