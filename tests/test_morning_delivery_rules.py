"""The daily brief always arrives unless the reader chose material updates only."""

import time
from pathlib import Path

import pytest
import yaml

from app import ai_insights, mail_batches, mail_schedule, public_mail, radar_store
from tests.test_mail_schedule import mail  # noqa: F401

FALLBACK = {"markdown": "Daily", "html": "<p>Daily</p>"}


def radar(monkeypatch, mode):
    profile = {"delivery_mode": mode} if mode else {}
    monkeypatch.setattr(
        radar_store, "profiles", lambda store, mailboxes: {mailboxes[0]: profile}
    )
    monkeypatch.setattr(radar_store, "histories", lambda store, mailboxes: {})
    monkeypatch.setattr(
        ai_insights.RadarProfile,
        "model_validate",
        classmethod(lambda cls, value: value),
    )
    monkeypatch.setattr(
        ai_insights,
        "catchup",
        lambda *a, **k: {"status": "caught_up", "events": [], "brief": None},
    )


def test_nothing_new_still_sends_the_daily_brief(monkeypatch):
    radar(monkeypatch, "digest")
    brief, reason = mail_schedule.personalized_morning_brief(
        None, "box", FALLBACK, lambda: []
    )
    assert brief is FALLBACK and reason is None


def test_material_updates_only_skips_a_quiet_day(monkeypatch):
    radar(monkeypatch, "material_updates")
    assert mail_schedule.personalized_morning_brief(
        None, "box", FALLBACK, lambda: []
    ) == (None, "no_material_updates")


@pytest.mark.parametrize("batch", [False, True], ids=["single", "batch"])
@pytest.mark.parametrize("reason", ["no_material_updates", "radar_unavailable"])
def test_skipped_briefs_are_counted_by_reason(mail, monkeypatch, caplog, batch, reason):  # noqa: F811
    store, _, inbox = mail
    monkeypatch.setattr(mail_schedule, "get_store", lambda: store)
    sender = "brief@example.org" if batch else None
    monkeypatch.setattr(mail_schedule, "batch_sender", lambda: sender)
    monkeypatch.setattr(mail_batches, "batch_sender", lambda: sender)

    def reject_transport(*args, **kwargs):
        pytest.fail("A skipped brief must never reach the batch transport.")

    monkeypatch.setattr(mail_batches, "dispatch_batch", reject_transport)
    monkeypatch.setattr(mail_schedule, "morning_event_loader", lambda store: lambda: [])
    radar(monkeypatch, "material_updates")
    if reason == "radar_unavailable":

        def broken_radar(*args, **kwargs):
            raise RuntimeError("radar unavailable")

        monkeypatch.setattr(ai_insights, "catchup", broken_radar)
    mailbox = public_mail.digest_key("mailbox:reader@example.org")
    now = time.time()
    store.subscribe(mailbox, "reader@example.org", "UTC", now - 10)
    result = mail_schedule.run_due_subscriptions(lambda: FALLBACK)
    assert result["sent"] == 0 and result["skipped"] == {reason: 1} and not inbox
    assert f"morning_mail_skipped {reason}=1" in caplog.text
    assert "reader@example.org" not in caplog.text
    assert store.subscription(mailbox)["next_run"] > now


def test_mail_runs_after_the_publisher_check():
    workflow = yaml.safe_load(
        (
            Path(__file__).resolve().parents[1] / ".github/workflows/refresh-feeds.yml"
        ).read_text(encoding="utf-8")
    )
    site = workflow["jobs"]["site-jobs"]
    assert site["needs"] == "refresh" and site["if"].startswith("always() && (")
