"""Narration links remain available with browser speech."""

from pathlib import Path

import yaml


def test_scheduled_workflows_do_not_generate_audio_or_give_keys_to_ingestion():
    workflows = Path(".github/workflows")
    refresh = yaml.safe_load((workflows / "refresh-feeds.yml").read_text(encoding="utf-8"))["jobs"]
    assert set(refresh) == {"refresh", "site-jobs", "priority"}
    for job in ("refresh", "priority"):
        assert all("OPENAI_API_KEY" not in step.get("env", {}) for step in refresh[job]["steps"])
    site = refresh["site-jobs"]["steps"][-1]["env"]
    assert "NEWS_AI_VECTORS" in site["OPENAI_API_KEY"]
    assert "OPENAI_API_KEY" not in (workflows / "weekly-recap.yml").read_text(encoding="utf-8")


def test_morning_email_links_to_the_narrated_brief():
    from app.web_digest import safe_email_html

    digest = {"introduction": {"greeting": "Good morning", "introduction": "Today"}, "articles": []}
    assert "listen=1" in safe_email_html(digest, scheduled=True)
    assert "listen=1" not in safe_email_html(digest)


def test_plain_text_morning_email_links_to_the_narration_too():
    from app.mail_schedule import with_unsubscribe

    digest = {"introduction": {"greeting": "Hi", "introduction": "Today"}, "articles": [], "markdown": "# Brief"}
    scheduled = with_unsubscribe(digest, "https://getinformdaily.com/u/x", scheduled=True)
    assert "listen=1" in scheduled["markdown"] and "listen=1" in scheduled["html"]
    assert "listen=1" not in with_unsubscribe(digest, "https://getinformdaily.com/u/x")["markdown"]


def test_morning_email_stories_carry_the_brief_notes_and_readable_dates():
    from app.server import morning_story
    from app.web_digest import readable_date

    story = morning_story({"id": "a", "why": {"happened": "A flaw is being exploited.",
                                              "relevant_to": "teams running Acronis", "action": "Install the fix."}})
    assert story["keyTakeaway"] == "A flaw is being exploited."
    assert story["whyItMatters"] == "Relevant to teams running Acronis. Install the fix."
    assert readable_date("2026-12-04T10:00:00+00:00") == "Dec 4, 2026" and readable_date("") == ""
