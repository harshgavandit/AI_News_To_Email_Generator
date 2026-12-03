"""Scheduled site work runs on GitHub's runners; Vercel only serves requests."""

from pathlib import Path

import pytest
import yaml
from fastapi import HTTPException

from app import public_mail, server
from scripts import run_site_jobs

ROOT = Path(__file__).resolve().parents[1]
MAIL_ENV = {
    "PUBLIC_EMAIL_ENABLED": "1",
    "MAIL_SESSION_SECRET": "s" * 40,
    "SMTP_HOST": "smtp.example.test",
    "SMTP_USER": "sender",
    "SMTP_PASS": "password",
    "MAIL_FROM": "Informa <brief@example.test>",
    "PUBLIC_ORIGIN": "https://getinformdaily.com",
}


class Store:
    def __init__(self, backlog=None):
        self.backlog = backlog or {
            "due": 0,
            "queued": 0,
            "oldest_due_seconds": 0,
            "oldest_queued_seconds": 0,
        }

    def mail_backlog(self, now):
        return self.backlog


@pytest.fixture
def mail_env(monkeypatch):
    for key in (
        "TURNSTILE_SITE_KEY",
        "TURNSTILE_SECRET_KEY",
        "RESEND_API_KEY",
        "POSTMARK_SERVER_TOKEN",
    ):
        monkeypatch.delenv(key, raising=False)
    for key, value in MAIL_ENV.items():
        monkeypatch.setenv(key, value)


def test_runner_can_deliver_without_the_sign_up_bot_check(mail_env):
    assert public_mail.delivery_ready() and not public_mail.ready()


def test_mail_job_sends_due_briefs_and_flags_backlog(mail_env, monkeypatch):
    monkeypatch.setattr(
        server, "run_morning_delivery", lambda: {"sent": 2, "unconfirmed": 0}
    )
    monkeypatch.setattr(server, "source_store", lambda: Store())
    assert run_site_jobs.deliver_mail() == 0
    stale = Store(
        {
            "due": 3,
            "queued": 0,
            "oldest_due_seconds": 3 * 3600,
            "oldest_queued_seconds": 0,
        }
    )
    monkeypatch.setattr(server, "source_store", lambda: stale)
    assert run_site_jobs.deliver_mail() == 1
    monkeypatch.setattr(server, "source_store", lambda: Store())
    monkeypatch.setattr(
        server, "run_morning_delivery", lambda: {"sent": 0, "unconfirmed": 1}
    )
    assert run_site_jobs.deliver_mail() == 1


def test_mail_job_waits_for_fresh_news_and_skips_when_unconfigured(
    mail_env, monkeypatch, capsys
):
    def stale():
        raise HTTPException(503, "Sources are stale.")

    monkeypatch.setattr(server, "run_morning_delivery", stale)
    assert run_site_jobs.deliver_mail() == 0
    assert "waited" in capsys.readouterr().out
    monkeypatch.delenv("PUBLIC_EMAIL_ENABLED")
    monkeypatch.setattr(
        server,
        "run_morning_delivery",
        lambda: pytest.fail("sent without mail settings"),
    )
    assert run_site_jobs.deliver_mail() == 0


@pytest.mark.parametrize(
    ("result", "code"),
    [
        ({"status": "already_started"}, 0),
        (
            {
                "status": "checked",
                "index_status": "updated",
                "brief_status": "answered",
            },
            0,
        ),
        (
            {
                "status": "checked",
                "index_status": "provider_unavailable",
                "brief_status": "unavailable",
                "ai_issue": "timeout",
            },
            0,
        ),
        (
            {
                "status": "checked",
                "index_status": "updated",
                "brief_status": "answered",
                "ai_issue": "quota",
                "ai_action_required": True,
            },
            1,
        ),
        (
            {"status": "checked", "index_status": "failed", "brief_status": "answered"},
            1,
        ),
    ],
)
def test_intelligence_job_matches_the_previous_workflow_checks(
    monkeypatch, result, code
):
    monkeypatch.setattr(server, "source_store", lambda: Store())
    monkeypatch.setattr(server, "run_intelligence_check", lambda store: result)
    assert run_site_jobs.intelligence() == code


def test_hourly_job_runs_mail_then_intelligence(monkeypatch):
    monkeypatch.setenv("NEWS_DATABASE_URL", "sqlite://")
    order = []
    monkeypatch.setattr(
        run_site_jobs, "deliver_mail", lambda: order.append("mail") or 0
    )
    monkeypatch.setattr(
        run_site_jobs, "intelligence", lambda: order.append("intelligence") or 1
    )
    assert run_site_jobs.main(["hourly"]) == 1 and order == ["mail", "intelligence"]
    monkeypatch.delenv("NEWS_DATABASE_URL")
    assert run_site_jobs.main(["mail"]) == 1


def test_workflows_run_site_jobs_on_github_and_never_call_vercel():
    refresh = (ROOT / ".github/workflows/refresh-feeds.yml").read_text(encoding="utf-8")
    recap = (ROOT / ".github/workflows/weekly-recap.yml").read_text(encoding="utf-8")
    workflow = yaml.safe_load(refresh)
    crons = [item["cron"] for item in workflow[True]["schedule"]]
    assert crons == ["30 2,14 * * *", "32 8,20 * * *", "47 */2 * * *", "7 * * * *"]
    for text in (refresh, recap):
        assert (
            "vercel.app/api" not in text
            and "/api/jobs/" not in text
            and "curl" not in text
        )
    steps = workflow["jobs"]["site-jobs"]["steps"]
    assert "scripts.run_site_jobs" in steps[-1]["run"]
    assert "scripts.run_site_jobs recap" in recap
