"""Shared front-page payloads built on GitHub's runners and read by the site.

The brief, headlines, signals, trending topics, the source catalog and the Curiosity Cards
shelf are the same for every reader and change only when GitHub checks publishers (twice daily, with light
checks in between) or runs the hourly intelligence update. GitHub builds them after each of
those runs (``scripts.run_site_jobs snapshots``) and stores them here, so a cold Vercel
instance reads one row instead of ranking thousands of stories.

Reads never fail a request: a missing table, a missing row or a snapshot older than
``MAX_AGE`` returns ``None`` and the site computes the payload itself, as it always did.
"""

import json
import logging
import time

from sqlalchemy import Column, Float, String, Table, Text, select
from sqlalchemy.exc import SQLAlchemyError

from app.launch_store import schema

logger = logging.getLogger(__name__)

# GitHub rebuilds every hour; three hours tolerates skipped or late scheduled runs.
MAX_AGE = 3 * 3600

snapshots = Table(
    "brief_snapshots",
    schema,
    Column("key", String(80), primary_key=True),
    Column("payload", Text, nullable=False),
    Column("built", Float, nullable=False),
)


def read(store, key, max_age=MAX_AGE, now=None):
    if store is None:
        return None
    now = time.time() if now is None else now
    try:
        with store.engine.connect() as conn:
            row = conn.execute(
                select(snapshots.c.payload, snapshots.c.built).where(
                    snapshots.c.key == key
                )
            ).first()
    except SQLAlchemyError as error:
        # Before GitHub's first build the table may not exist yet.
        logger.info("snapshot_unavailable error_type=%s", type(error).__name__)
        return None
    if row is None or now - row.built > max_age:
        return None
    try:
        return json.loads(row.payload)
    except ValueError:
        return None


def write(store, key, payload, now=None):
    snapshots.create(store.engine, checkfirst=True)
    values = {
        "key": key,
        "payload": json.dumps(payload, default=str),
        "built": time.time() if now is None else now,
    }
    with store.engine.begin() as conn:
        conn.execute(
            store.insert(snapshots)
            .values(**values)
            .on_conflict_do_update(
                index_elements=[snapshots.c.key],
                set_={"payload": values["payload"], "built": values["built"]},
            )
        )


def builders():
    """Snapshot key -> function(store) returning the payload, or None when there is nothing to store."""
    from app import event_intelligence, server
    from app.curiosity_api import build_shelf
    from app.insight_api import CATCHUP_POOL_LIMIT, SNAPSHOT_EVENT_HOURS

    def keep(compute, has_content):
        return lambda store: payload if has_content(payload := compute(store)) else None

    def briefing(hours, limit):
        return keep(
            lambda store: server.compute_briefing(store, hours, limit),
            lambda data: bool(data["articles"]),
        )

    return {
        "headlines": keep(
            server.compute_headlines, lambda data: bool(data["articles"])
        ),
        "sources": keep(server.compute_sources, lambda data: bool(data["sources"])),
        "signals": keep(server.compute_signals, lambda data: data is not None),
        "trending": keep(
            server.compute_trending, lambda data: bool(data.get("trending"))
        ),
        **{
            f"briefing:{hours}:{limit}": briefing(hours, limit)
            for hours, limit in server.SNAPSHOT_BRIEFINGS
        },
        "curiosity-shelf": keep(build_shelf, lambda data: bool(data["cards"])),
        **{
            f"events:{hours}": keep(
                lambda store, hours=hours: event_intelligence.catalog(
                    store, hours=hours, limit=CATCHUP_POOL_LIMIT
                ),
                bool,
            )
            for hours in SNAPSHOT_EVENT_HOURS
        },
    }


def build_all(store):
    """Build every snapshot; one failing builder never stops the others. Returns key -> status."""
    statuses = {}
    for key, build in builders().items():
        started = time.monotonic()
        try:
            payload = build(store)
            if not payload:
                statuses[key] = "empty"
                continue
            write(store, key, payload)
        except Exception as error:  # noqa: BLE001 - a broken builder must not block the rest
            logger.warning(
                "snapshot_build_failed key=%s error_type=%s", key, type(error).__name__
            )
            statuses[key] = "failed"
            continue
        statuses[key] = f"built in {time.monotonic() - started:.1f}s"
    return statuses
