"""The narrated brief is voiced on GitHub once per story and published as static files."""

import json
from functools import partial
from pathlib import Path

import pytest

from app import brief_audio, snapshots
from app.launch_store import Store
from scripts import build_brief_audio


def article(ident, title, happened="", publisher="The Verge"):
    return {
        "id": ident,
        "title": title,
        "publisher": publisher,
        "why": {"happened": happened},
    }


def store_with_brief(tmp_path, day, week=None):
    store = Store(f"sqlite:///{tmp_path / 'audio.db'}")
    store.migrate()
    snapshots.write(store, "briefing:24:10", {"articles": day})
    if week is not None:
        snapshots.write(store, "briefing:168:15", {"articles": week})
    return store


class FakeVoice:
    """Stands in for the audio model: returns the text as bytes and a matching transcript."""

    def __init__(self, transcript=None, fail_voice=False):
        self.calls = []
        self.transcript = transcript
        self.fail_voice = fail_voice

    def __call__(self, text, *, system, voice, model):
        self.calls.append((text, voice))
        if self.fail_voice and voice != brief_audio.FALLBACK_VOICE:
            raise ValueError("Invalid value for 'voice'")
        return (
            f"MP3:{text}".encode(),
            text if self.transcript is None else self.transcript,
        )


class PublishedSite:
    """Serves a previously built site the way GitHub Pages would."""

    def __init__(self, root):
        self.root = Path(root)

    def path(self, url):
        return self.root / url.split("github.io/repo/", 1)[1]

    def manifest(self, url):
        path = self.path(url)
        return json.loads(path.read_text()) if path.exists() else None

    def clip(self, url):
        path = self.path(url)
        if not path.exists():
            raise OSError("404")
        return path.read_bytes()


BASE = "https://example.github.io/repo"


def run(store, site, published=None, voice=None, allowance=30, lines=None):
    voice = voice or FakeVoice()
    narrator = brief_audio.Narrator(voice="marin", allowance=allowance, speak=voice)
    published = published or PublishedSite(site.parent / "nothing-published")
    factory = partial(
        brief_audio.Builder,
        fetch=published.clip,
        write_line=lines or (lambda facts: brief_audio.template_line(facts)),
    )
    summary = brief_audio.build(
        store,
        site,
        BASE,
        narrator=narrator,
        builder_factory=factory,
        fetch_manifest=published.manifest,
    )
    return summary, voice


def test_text_is_cleaned_for_listening():
    assert (
        brief_audio.speakable("Read [more] at https://x.com/a (beta) & now")
        == "Read more at beta and now"
    )
    facts = brief_audio.story_facts(
        article("1", "Chip ban widens", "Exports of 3nm parts stop.", "Reuters")
    )
    assert (
        brief_audio.template_line(facts)
        == "Chip ban widens. Exports of 3nm parts stop. That's from Reuters."
    )


def test_script_lines_may_not_invent_numbers_or_run_long():
    facts = brief_audio.story_facts(
        article("1", "GPU prices fall", "Prices dropped 12% this month.")
    )
    assert brief_audio.faithful(
        "Over in hardware, GPU prices fell 12% this month, The Verge reports.", facts
    )
    assert not brief_audio.faithful("GPU prices fell 40% this month.", facts)
    assert not brief_audio.faithful("word " * 80, facts)
    invented = lambda *a, **k: json.dumps({"line": "Prices fell 90 percent."})  # noqa: E731
    assert brief_audio.write_line(facts, invented) == brief_audio.template_line(facts)

    def broken(*args, **kwargs):
        raise RuntimeError("model unavailable")

    assert brief_audio.write_line(facts, broken) == brief_audio.template_line(facts)
    good = lambda *a, **k: json.dumps(
        {"line": "In hardware news, GPU prices dropped 12% this month."}
    )  # noqa: E731
    assert brief_audio.write_line(facts, good).startswith("In hardware news")


def test_narrator_checks_the_transcript_and_falls_back_to_a_working_voice():
    assert brief_audio.transcript_matches(
        "Apple ships a new chip.", "Apple ships a new chip"
    )
    assert not brief_audio.transcript_matches(
        "Apple ships a new chip.", "Sure! Here is a summary of the news."
    )
    wandering = FakeVoice(transcript="Happy to help with that question.")
    with pytest.raises(ValueError, match="transcript_mismatch"):
        brief_audio.Narrator(speak=wandering)("Apple ships a new chip.")
    assert len(wandering.calls) == 2, "one retry, then give up"
    picky = FakeVoice(fail_voice=True)
    narrator = brief_audio.Narrator(voice="marin", speak=picky)
    assert narrator("Hello there.") == b"MP3:Hello there."
    assert narrator.voice == brief_audio.FALLBACK_VOICE
    with pytest.raises(brief_audio.ClipLimit):
        brief_audio.Narrator(allowance=0, speak=FakeVoice())("Hello.")


def test_each_story_is_voiced_once_and_reused_by_later_runs(tmp_path):
    day = [article("a", "Apple ships a chip"), article("b", "Google updates search")]
    store = store_with_brief(
        tmp_path, day, week=[article("b", "Google updates search")]
    )
    first_site = tmp_path / "site1"
    summary, voice = run(store, first_site)
    assert summary["changed"] and summary["editions"]["day"] == {
        "status": "current",
        "stories": 2,
    }
    # Day intro, outro (shared), two stories; the week reuses story b and the outro.
    assert summary["voiced"] == len(voice.calls) == 5
    manifest = json.loads((first_site / "brief-audio" / "day.json").read_text())
    assert [clip["id"] for clip in manifest["stories"]] == ["a", "b"]
    assert (
        manifest["disclosure"] == "AI-generated voice"
        and "AI voice" in manifest["intro"]["text"]
    )
    for clip in [manifest["intro"], manifest["outro"], *manifest["stories"]]:
        assert (first_site / "brief-audio" / clip["url"]).exists()
    assert (first_site / ".nojekyll").exists()

    second_site = tmp_path / "site2"
    summary, voice = run(store, second_site, PublishedSite(first_site))
    assert voice.calls == [] and summary["voiced"] == 0 and not summary["changed"]
    assert summary["reused"] >= 5

    # A new story costs exactly one clip; everything else is reused.
    snapshots.write(
        store,
        "briefing:24:10",
        {"articles": [article("c", "Nvidia earnings beat"), *day]},
    )
    summary, voice = run(store, tmp_path / "site3", PublishedSite(second_site))
    assert (
        len(voice.calls) == 1 and "Nvidia" in voice.calls[0][0] and summary["changed"]
    )


def test_a_run_that_cannot_finish_keeps_the_last_narration(tmp_path):
    store = store_with_brief(tmp_path, [article("a", "Apple ships a chip")])
    first = tmp_path / "site1"
    run(store, first)
    snapshots.write(
        store,
        "briefing:24:10",
        {"articles": [article(str(i), f"Story {i}") for i in range(5)]},
    )
    second = tmp_path / "site2"
    summary, voice = run(store, second, PublishedSite(first), allowance=2)
    assert summary["editions"]["day"]["status"] == "limit reached, kept previous"
    kept = json.loads((second / "brief-audio" / "day.json").read_text())
    assert [clip["id"] for clip in kept["stories"]] == ["a"]
    # The two clips it did voice are published in the index, so the next run does not pay for them again.
    index = json.loads((second / "brief-audio" / "clips.json").read_text())
    voiced_keys = {
        key for key, clip in index.items() if clip["text"].startswith("Story")
    }
    assert len(voiced_keys) == 2 and summary["changed"]
    summary, voice = run(store, tmp_path / "site3", PublishedSite(second))
    assert len(voice.calls) == 3 and summary["editions"]["day"]["status"] == "current"


def test_script_reports_and_skips_safely(tmp_path, monkeypatch):
    outputs = tmp_path / "out"
    monkeypatch.setenv("GITHUB_OUTPUT", str(outputs))
    monkeypatch.delenv("NEWS_AUDIO_BASE_URL", raising=False)
    assert build_brief_audio.main(["--site", str(tmp_path / "site")]) == 0
    assert outputs.read_text().strip() == "changed=false"
    monkeypatch.setenv("NEWS_AUDIO_BASE_URL", BASE)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert build_brief_audio.main(["--site", str(tmp_path / "site")]) == 0
    assert "changed=true" not in outputs.read_text()


def test_workflow_publishes_only_from_github_and_only_on_change():
    workflow = Path(".github/workflows/refresh-feeds.yml").read_text()
    assert "vars.NEWS_BRIEF_AUDIO == '1'" in workflow
    assert "needs.brief-audio.outputs.changed == 'true'" in workflow
    assert "actions/deploy-pages@" in workflow and "name: github-pages" in workflow
    vercel = Path("vercel.json").read_text()
    assert "media-src 'self' https://harshgavandit.github.io" in vercel


def test_the_weekly_recap_is_narrated_with_its_week(tmp_path, monkeypatch):
    from app import weekly_recap

    store = store_with_brief(tmp_path, [])
    monkeypatch.setattr(weekly_recap, "latest", lambda store_: {"week": "2026-W48", "top_stories": [
        {"id": "r1", "title": "CrowdStrike agrees to acquire Zscaler", "first_publisher": "TechCrunch",
         "summary": "A record security deal."}]})
    site = tmp_path / "site"
    summary, voice = run(store, site)
    manifest = json.loads((site / "brief-audio" / "recap.json").read_text())
    assert manifest["week"] == "2026-W48" and [clip["id"] for clip in manifest["stories"]] == ["r1"]
    assert "weekly recap" in manifest["intro"]["text"] and summary["editions"]["recap"]["stories"] == 1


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


def test_narration_reads_publisher_text_without_a_script_model():
    from app import brief_audio
    facts = {"id": "a", "title": "Postgres 18 ships asynchronous I/O",
             "happened": "The release adds an asynchronous I/O subsystem.", "publisher": "PostgreSQL"}
    line = brief_audio.write_line(facts)
    assert line == brief_audio.template_line(facts)
    assert "Postgres 18 ships asynchronous I/O." in line and "That's from PostgreSQL." in line
