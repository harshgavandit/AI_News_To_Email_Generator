"""AI "Why it matters" notes are written once per story on GitHub and checked against the publisher's text."""

import json

from app import brief_notes, front_page, snapshots
from app.launch_store import Store

POLICY = {
    "id": "uk",
    "title": "U.K. to Ban Hospitals, Schools, and Critical Infrastructure From Paying Ransomware Gangs",
    "cleanSummary": "The U.K. government has announced plans to bar public sector entities from paying ransomware gangs.",
    "publisher": "The Hacker News",
    "topic": "security",
    "news_signals": [{"id": "security"}],
    "why": {
        "happened": "rule",
        "relevant_to": "cloud and infrastructure teams",
        "action": "patch",
        "reach": "Reported by 2 independent publishers.",
    },
}
FLAW = {
    "id": "acronis",
    "title": "Attackers exploit zero-day in Acronis backup plugin",
    "cleanSummary": "A high-severity authorization flaw, CVE-2026-1234, is being exploited.",
    "publisher": "SecurityWeek",
    "topic": "security",
    "news_signals": [{"id": "security"}],
}


def model(note):
    calls = []

    def generate(prompt, system, schema, **kwargs):
        calls.append(json.loads(prompt))
        assert kwargs["task"] == "brief_note"
        return json.dumps(note)

    generate.calls = calls
    return generate


GOOD = {
    "happened": "The U.K. plans to stop hospitals, schools and critical infrastructure from paying ransomware gangs.",
    "relevant_to": "public sector IT and security leaders",
    "action": "",
}


def test_rule_based_note_no_longer_advises_patching_policy_news():
    assert front_page.why_it_matters({**POLICY, "why": None})["action"] == ""
    assert front_page.why_it_matters(FLAW)["action"] == front_page.ACTIONS["security"]


def test_notes_are_checked_line_by_line():
    assert brief_notes.checked(brief_notes.Note(**GOOD), POLICY) == GOOD
    invented = {
        **GOOD,
        "happened": "The U.K. will fine 500 hospitals that pay ransomware gangs.",
    }
    assert brief_notes.checked(brief_notes.Note(**invented), POLICY) is None
    assert (
        brief_notes.checked(
            brief_notes.Note(**{**GOOD, "action": "Visit https://x.example now."}),
            POLICY,
        )
        is None
    )
    assert (
        brief_notes.checked(
            brief_notes.Note(**{**GOOD, "happened": "No final stop"}), POLICY
        )
        is None
    )
    assert (
        brief_notes.checked(
            brief_notes.Note(**{**GOOD, "relevant_to": "word " * 20}), POLICY
        )
        is None
    )
    numbers_from_source = {
        "happened": "Attackers are exploiting CVE-2026-1234 in an Acronis backup plugin.",
        "relevant_to": "teams running Acronis backup software",
        "action": "Install Acronis's fix for CVE-2026-1234 as soon as it is available.",
    }
    assert (
        brief_notes.checked(brief_notes.Note(**numbers_from_source), FLAW)
        == numbers_from_source
    )


def test_each_story_is_written_once_and_applied_only_while_its_text_is_unchanged(
    tmp_path,
):
    store = Store(f"sqlite:///{tmp_path / 'notes.db'}")
    store.migrate()
    generate = model(GOOD)
    first = brief_notes.refresh(store, [POLICY, POLICY], generate=generate, now=1000)
    assert first == {"written": 1, "failed": 0, "kept": 1} and len(generate.calls) == 1
    assert (
        brief_notes.refresh(store, [POLICY], generate=generate, now=2000)["written"]
        == 0
    )
    assert len(generate.calls) == 1

    shown = brief_notes.apply(
        [json.loads(json.dumps(POLICY))], brief_notes.load(store)
    )[0]["why"]
    assert shown["happened"] == GOOD["happened"] and shown["action"] == ""
    assert (
        shown["reach"] == POLICY["why"]["reach"] and shown["basis"] == brief_notes.BASIS
    )
    edited = {**POLICY, "cleanSummary": "Updated: the ban now also covers councils."}
    assert (
        brief_notes.apply([dict(edited)], brief_notes.load(store))[0]["why"]
        == POLICY["why"]
    )

    # A note stops being kept once no brief has used it for over a week.
    later = 2000 + brief_notes.KEEP_SECONDS + 1
    assert brief_notes.refresh(store, [], generate=generate, now=later)["kept"] == 0


def test_failed_or_unchecked_notes_leave_the_rule_based_note(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'notes.db'}")
    store.migrate()

    def broken(*args, **kwargs):
        raise RuntimeError("model unavailable")

    counts = brief_notes.refresh(store, [POLICY, FLAW], generate=broken, allowance=1)
    assert counts == {"written": 0, "failed": 1, "kept": 0}
    assert (
        brief_notes.apply([dict(POLICY)], brief_notes.load(store))[0]["why"]
        == POLICY["why"]
    )


def test_github_writes_notes_before_storing_the_briefs(tmp_path, monkeypatch):
    from app import research, server

    store = Store(f"sqlite:///{tmp_path / 'notes.db'}")
    store.migrate()
    monkeypatch.setattr(research, "ai_enabled", lambda: False)
    monkeypatch.setattr(snapshots, "builders", lambda edition: {})
    assert snapshots.build_all(store)["brief notes"].startswith("AI unavailable")
    monkeypatch.setattr(research, "ai_enabled", lambda: True)
    monkeypatch.setattr(
        server, "compute_briefing", lambda store_, hours, limit, **opts: {"articles": [POLICY]}
    )
    monkeypatch.setattr(brief_notes, "write", lambda article, generate=None: GOOD)
    assert snapshots.build_all(store)["brief notes"].startswith("1 written")


def test_audience_reads_as_part_of_relevant_to():
    assert brief_notes.lowercase_lead("Potential PRISM investors") == "potential PRISM investors"
    assert brief_notes.lowercase_lead("DoorDash customers") == "DoorDash customers"
    note = brief_notes.Note(**{**GOOD, "relevant_to": "Public sector IT leaders"})
    assert brief_notes.checked(note, POLICY)["relevant_to"] == "public sector IT leaders"
