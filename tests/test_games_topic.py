"""Game stories get their own topic instead of falling into hardware or policy."""

from app import coverage


def topic(title, source="gamers-nexus"):
    return coverage.topic_for({"title": title, "source_id": source, "kind": "news"})


def test_game_releases_studios_and_platforms_are_games():
    assert (
        topic(
            "Hollow Knight: Silksong free Sea of Sorrow DLC launches before Christmas"
        )
        == "games"
    )
    assert (
        topic(
            "Activision acquires Methodical Games to lead development on next Halo title"
        )
        == "games"
    )
    assert topic("GTA 6's satire is my escape") == "games"
    assert coverage.TOPICS["games"] == "Games & Gaming"


def test_hardware_and_other_stories_keep_their_topics():
    assert topic("Nvidia launches RTX 5090 gaming GPU") == "chips"
    assert topic("OpenAI ships a new reasoning model") == "ai"
    assert (
        topic("Apple's halo effect lifts Mac sales", source="ars-technica") != "games"
    )
