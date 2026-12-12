"""The publisher sweep runs on GitHub Actions; Vercel starts and fetches nothing."""
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi import HTTPException

from app import ingestion, server
from scripts import run_publisher_sweep
from tests.test_refresh_reliability import MORNING, archive, daily_clock  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
HEADERS = {"Authorization": "Bearer cron-secret-for-tests", "ce-vssscheduledat": MORNING.isoformat()}


def test_runner_finishes_the_whole_sweep_in_one_job(archive, monkeypatch, daily_clock):  # noqa: F811
    store, client = archive
    sources = tuple(source for source in ingestion.DEFAULT_SOURCES if source.enabled)[:6]
    monkeypatch.setattr(ingestion, "DEFAULT_SOURCES", sources)
    fetched = []
    monkeypatch.setattr(ingestion, "read_feed", lambda feed, **kwargs: (fetched.append(feed.id) or [], {"available": True}))
    daily_clock(MORNING + timedelta(minutes=3))
    summary = run_publisher_sweep.sweep("full", 600)
    assert summary["status"] == "refreshed" and summary["checked"] == 6 and summary["remaining"] == 0
    assert sorted(fetched) == sorted(source.id for source in sources)
    assert run_publisher_sweep.sweep("full", 600)["status"] == "complete"
    assert len(fetched) == 6, "each source is checked once per sweep"
    assert run_publisher_sweep.outcome("full", summary) == 0


def test_runner_waits_for_a_held_lease_and_reports_stalls(monkeypatch):
    replies = iter([{"status": "already_started"},
                    {"status": "refreshed", "checked": 3, "healthy": 3, "remaining": 2},
                    {"status": "refreshed", "checked": 2, "healthy": 1, "remaining": 0,
                     "failures": [{"id": "x", "label": "X", "reason": "feed_not_found"}]}])
    monkeypatch.setattr(server, "run_sweep", lambda **kwargs: next(replies))
    slept = []
    summary = run_publisher_sweep.sweep("full", 600, sleep=slept.append)
    assert slept == [30] and summary["checked"] == 5 and summary["healthy"] == 4 and summary["batches"] == 2

    def stalled(**kwargs):
        raise HTTPException(503, "The feed refresh batch made no progress.")

    monkeypatch.setattr(server, "run_sweep", stalled)
    summary = run_publisher_sweep.sweep("full", 600)
    assert summary["status"] == "stalled" and run_publisher_sweep.outcome("full", summary) == 1
    assert run_publisher_sweep.outcome("full", {"status": "closed", "remaining": 4}) == 0
    assert run_publisher_sweep.outcome("full", {"status": "refreshed", "remaining": 4}) == 1
    assert run_publisher_sweep.outcome("priority", {"status": "refreshed", "remaining": 4}) == 0


def test_runner_requires_the_database_secret(monkeypatch, capsys):
    monkeypatch.delenv("NEWS_DATABASE_URL", raising=False)
    assert run_publisher_sweep.main(["--run", "full"]) == 1
    assert "NEWS_DATABASE_URL" in capsys.readouterr().out


def test_feed_only_recovery_never_starts_morning_mail(monkeypatch):
    monkeypatch.setenv("NEWS_DATABASE_URL", "sqlite://")
    monkeypatch.setattr(run_publisher_sweep, "wait_for_slot", lambda kind: None)
    monkeypatch.setattr(run_publisher_sweep, "sweep", lambda *args: {"status": "refreshed", "checked": 3})
    monkeypatch.setattr(run_publisher_sweep, "start_morning_mail", lambda *args: pytest.fail("recovery started mail"))
    assert run_publisher_sweep.main(["--run", "full", "--feeds-only"]) == 0


def test_runner_explains_an_unusable_database_without_printing_the_url(monkeypatch, capsys):
    from sqlalchemy.exc import OperationalError, TimeoutError as PoolTimeout

    url = "postgresql://user:secret@db.example/news"
    monkeypatch.setenv("NEWS_DATABASE_URL", url)
    monkeypatch.setattr(run_publisher_sweep, "wait_for_slot", lambda kind: None)

    def quota(kind, budget):
        raise OperationalError("connect", {}, Exception("ERROR:  Your account or project has exceeded the quota."))

    monkeypatch.setattr(run_publisher_sweep, "sweep", quota)
    assert run_publisher_sweep.main(["--run", "full"]) == 1
    out = capsys.readouterr().out
    assert "used up its plan quota" in out and "Vercel's NEWS_DATABASE_URL" in out and "secret@" not in out

    def unreachable(kind, budget):
        raise OperationalError("connect", {}, Exception("Network is unreachable"))

    monkeypatch.setattr(run_publisher_sweep, "sweep", unreachable)
    assert run_publisher_sweep.main(["--run", "priority"]) == 1
    assert "Could not connect" in capsys.readouterr().out

    def exhausted(kind, budget):
        raise PoolTimeout(url)

    monkeypatch.setattr(run_publisher_sweep, "sweep", exhausted)
    assert run_publisher_sweep.main(["--run", "full"]) == 1
    out = capsys.readouterr().out
    assert "Timed out waiting for a database connection" in out and "secret@" not in out


def test_workflow_runs_the_sweep_in_the_runner_not_on_vercel():
    workflow = (ROOT / ".github/workflows/refresh-feeds.yml").read_text(encoding="utf-8")
    refresh_job = workflow.split("  refresh:\n", 1)[1].split("  site-jobs:\n", 1)[0]
    priority_job = workflow.split("  priority:\n", 1)[1]
    for job in (refresh_job, priority_job):
        assert "/api/jobs/" not in job and "curl" not in job and "INFORMA_SWEEP_RUNNER" not in job
        assert "NEWS_DATABASE_URL: ${{ secrets.NEWS_DATABASE_URL }}" in job
        assert "persist-credentials: false" in job and "uv sync --frozen" in job
    assert "inputs.run != 'priority'" in refresh_job


def test_a_run_started_minutes_early_waits_for_its_slot():
    from datetime import datetime, timezone
    slept = []
    # Priority slot 02:00 IST is 20:30 UTC; GitHub started the 20:32 cron at 20:27.
    early = datetime(2026, 11, 23, 20, 27, 56, tzinfo=timezone.utc)
    waited = run_publisher_sweep.wait_for_slot("priority", early, sleep=slept.append)
    assert 120 < waited < 130 and slept == [waited + 5]
    # Full sweep 08:00 IST is 02:30 UTC.
    assert run_publisher_sweep.wait_for_slot("full", datetime(2026, 11, 24, 2, 22, tzinfo=timezone.utc),
                                             sleep=slept.append) == 480
    # Inside a window, or long before the next one, nothing waits.
    slept.clear()
    assert run_publisher_sweep.wait_for_slot("full", datetime(2026, 11, 24, 2, 40, tzinfo=timezone.utc), sleep=slept.append) == 0
    assert run_publisher_sweep.wait_for_slot("priority", datetime(2026, 11, 23, 18, 0, tzinfo=timezone.utc), sleep=slept.append) == 0
    assert slept == []


def test_vercel_has_no_scheduled_work_or_sweep_endpoints(archive):  # noqa: F811
    import json

    _, client = archive
    config = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))
    assert "crons" not in config and "schedules" not in config
    assert client.post("/api/jobs/feed-sweep", headers=HEADERS).status_code in (404, 405)
    assert client.post("/api/jobs/morning-brief", headers=HEADERS).status_code in (404, 405)
    assert not hasattr(server, "dispatch_github_sweep") and not hasattr(ingestion, "VERCEL_FETCHED")


def test_github_sweeps_every_publisher(archive, monkeypatch, daily_clock):  # noqa: F811
    from app.sources import BY_ID

    once_vercel_only, normal = BY_ID["jack-clark"], BY_ID["bbc-tech"]
    monkeypatch.setattr(ingestion, "DEFAULT_SOURCES", (once_vercel_only, normal))
    monkeypatch.setattr(server, "BY_ID", {once_vercel_only.id: once_vercel_only, normal.id: normal})
    fetched = []
    monkeypatch.setattr(ingestion, "read_feed", lambda feed, **kwargs: (fetched.append(feed.id) or [], {"available": True}))
    daily_clock(MORNING + timedelta(minutes=2))
    summary = run_publisher_sweep.sweep("full", 600)
    assert summary["status"] == "refreshed" and summary["remaining"] == 0 and summary["checked"] == 2
    assert sorted(fetched) == ["bbc-tech", "jack-clark"]


def test_finished_sweep_sends_morning_mail_from_the_runner(monkeypatch):
    from scripts import run_site_jobs

    monkeypatch.setenv("NEWS_DATABASE_URL", "sqlite://")
    monkeypatch.setattr(run_publisher_sweep, "wait_for_slot", lambda kind: None)
    monkeypatch.setattr(run_publisher_sweep, "sweep", lambda *args: {"status": "refreshed", "checked": 3, "remaining": 0})
    sent = []
    monkeypatch.setattr(run_site_jobs, "deliver_mail", lambda: sent.append(True) or 0)
    assert run_publisher_sweep.main(["--run", "full"]) == 0 and sent == [True]
    monkeypatch.setattr(run_site_jobs, "deliver_mail", lambda: 1)
    assert run_publisher_sweep.main(["--run", "full"]) == 1


def test_recheck_fetches_named_sources_and_reports_each(archive, monkeypatch, capsys):  # noqa: F811
    from app.sources import BY_ID

    store, _ = archive
    fetched = []

    def read(feed, **kwargs):
        fetched.append(feed.id)
        if feed.id == "bbc-tech":
            return [], {"available": True}
        return [], {"available": False, "error": "feed_redirected"}

    monkeypatch.setattr(ingestion, "read_feed", read)
    monkeypatch.setenv("NEWS_DATABASE_URL", "sqlite://")
    assert run_publisher_sweep.main(["--recheck", "bbc-tech, github-blog,bbc-tech"]) == 1
    out = capsys.readouterr().out
    assert fetched == ["bbc-tech", "github-blog"], "each named source once"
    assert "::notice::" in out and f"{BY_ID['github-blog'].label} (github-blog): feed_redirected" in out
    assert store.source_state(include_archive=False)["github-blog"]["error"] == "feed_redirected"
    assert run_publisher_sweep.main(["--recheck", "not-a-source"]) == 1
    assert "Unknown: not-a-source" in capsys.readouterr().out


def test_manual_runs_do_the_full_hourly_job_and_the_follow_up_backs_it_up():
    import yaml

    workflow = yaml.safe_load((ROOT / ".github/workflows/refresh-feeds.yml").read_text(encoding="utf-8"))
    site = workflow["jobs"]["site-jobs"]
    assert "'47 */2 * * *'" in site["if"] and "'7 * * * *'" in site["if"]
    assert site["steps"][-1]["env"]["JOB"] == "${{ inputs.intelligence_only && 'intelligence' || 'hourly' }}"
    assert "recheck" in workflow[True]["workflow_dispatch"]["inputs"]
