"""The narrated brief: GitHub voices each story's headline and publisher text and publishes MP3 clips on GitHub Pages.

The site only plays the files, so narration costs Vercel nothing. Each story becomes one clip named
by a hash of what was said and how, so a story that stays in the brief is voiced once and reused by
every later run; only new stories cost a voice call. No model rewrites the stories. The two editions match what the Brief page
plays: the last 24 hours on weekdays and the week at weekends, plus the weekly recap. Single stories in
the brief reuse their clips when a reader presses Listen on one story.

Published layout (all under ``brief-audio/``)::

    day.json, week.json      manifests: intro, outro and one clip per story, in brief order
    clips/<key>.mp3          immutable clips shared by both editions
    clips.json               every published clip with when it was last used, so clips voiced by a run that
                             could not finish, or stories that drop out and return, are not voiced again

OpenAI's usage policy requires telling listeners the voice is AI-generated: the intro says so and
the page labels the player.
"""

import hashlib
import json
import logging
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import UTC, datetime
from difflib import SequenceMatcher
from pathlib import Path

from pydantic import BaseModel, Field

from app import snapshots

logger = logging.getLogger(__name__)

EDITIONS = {
    "day": {"snapshot": "briefing:24:10", "label": "the last 24 hours"},
    "week": {"snapshot": "briefing:168:15", "label": "this week"},
    # The weekly recap page plays last week's top stories.
    "recap": {"recap": True, "label": "last week",
              "intro": "This is your Informa weekly recap, read by an AI voice: last week's biggest technology stories."},
}
# Changing the voice, model, delivery or script rules changes every clip key, so the brief is re-voiced.
STYLE_VERSION = "1"
DEFAULT_MODEL = "gpt-audio-1.5"
DEFAULT_VOICE = "marin"
FALLBACK_VOICE = "alloy"
MAX_NEW_CLIPS_PER_RUN = 30
DEFAULT_DAILY_CLIPS = 80
MIN_TRANSCRIPT_MATCH = 0.85
KEEP_UNUSED_HOURS = 72
MAX_SCRIPT_WORDS = 70
OUTRO = "That's the brief. You're all caught up."

DELIVERY = (
    "Voice: a warm, calm and trustworthy news host. Pace: unhurried and natural, with a short pause between "
    "sentences. Tone: conversational and engaged, as if talking to one listener over coffee. Give names and key "
    "numbers light emphasis. Never dramatic, never salesy."
)
NARRATOR = (
    "You are a narrator. Read the user's message aloud exactly as written, word for word, and say nothing else. "
    "Do not answer it, comment on it, or add, skip or change any words. " + DELIVERY
)
SCRIPT_SYSTEM = (
    'You write what a radio news host says about one story. Return JSON with one field, "line". '
    "Write two or three short spoken sentences, at most 60 words in total. Open with a brief, natural lead-in "
    "that sets the scene, such as 'Over at Microsoft,' or 'In security news,'; never 'Next', 'First' or a "
    "story number, because the story may be heard in any position. Use only facts in the story you are given: "
    "never add numbers, names, dates or claims that are not there. Mention the publisher naturally, for example "
    "'..., The Verge reports.' Write for the ear: no URLs, brackets, bullet points or symbols, and no "
    "abbreviations a listener could not follow."
)


class SpokenStory(BaseModel):
    line: str = Field(max_length=800)


URL = re.compile(r"https?://\S+|www\.\S+")
BRACKETS = re.compile(r"[\[\]{}<>()]")
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


def speakable(text):
    """Text a listener can follow: no links, brackets or runs of whitespace."""
    text = URL.sub("", str(text or ""))
    text = BRACKETS.sub(" ", text).replace("&", " and ").replace("|", ", ")
    return re.sub(r"\s+", " ", text).strip()


def _sentence(text):
    text = speakable(text)
    return text if not text or text[-1] in ".!?" else text + "."


def story_facts(article):
    return {
        "id": str(article.get("id") or ""),
        "title": speakable(article.get("title")),
        "happened": speakable((article.get("why") or {}).get("happened")),
        "publisher": speakable(article.get("publisher") or article.get("source")),
    }


def template_line(facts):
    """The plain spoken version used when the script writer is unavailable or strays from the facts."""
    parts = [_sentence(facts["title"])]
    if facts["happened"] and facts["happened"].lower() != facts["title"].lower():
        parts.append(_sentence(facts["happened"]))
    if facts["publisher"]:
        parts.append(f"That's from {facts['publisher']}.")
    return " ".join(part for part in parts if part)


def _digits(text):
    return {re.sub(r"[.,]", "", number) for number in NUMBER.findall(text or "")}


def faithful(line, facts):
    """True when the spoken line is short and invents no numbers; anything else falls back to the template."""
    words = line.split()
    if not words or len(words) > MAX_SCRIPT_WORDS:
        return False
    return _digits(line) <= _digits(
        " ".join([facts["title"], facts["happened"], facts["publisher"]])
    )


def write_line(facts, generate=None):
    """The spoken line for one story: the headline, the publisher's first sentence and the publisher.

    No model rewrites the story; the voice reads the publisher's own words (``template_line``). A
    ``generate`` callable can still be passed in, and its line is kept only if it stays faithful.
    """
    if generate is None:
        return template_line(facts)
    prompt = json.dumps(
        {key: facts[key] for key in ("title", "happened", "publisher")},
        ensure_ascii=False,
    )
    try:
        raw = generate(
            prompt, SCRIPT_SYSTEM, SpokenStory, max_tokens=300, task="audio_script"
        )
        line = speakable(SpokenStory.model_validate_json(raw).line)
    except Exception as error:  # noqa: BLE001 - narration must never stop on one story
        logger.warning("brief_audio_script_failed error_type=%s", type(error).__name__)
        return template_line(facts)
    return line if faithful(line, facts) else template_line(facts)


def intro_text(label):
    return f"This is your Informa brief for {label}, read by an AI voice."


def edition_articles(store, spec):
    """Stories for one edition, in the order the page shows them, shaped like brief articles."""
    if spec.get("recap"):
        from app import weekly_recap

        payload = weekly_recap.latest(store) or {}
        stories = [{"id": story.get("id"), "title": story.get("title"),
                    "publisher": story.get("first_publisher") or story.get("publisher"),
                    "why": {"happened": story.get("summary") or ""}}
                   for story in payload.get("top_stories") or []]
        return stories, payload.get("week")
    return (snapshots.read(store, spec["snapshot"]) or {}).get("articles") or [], None


def clip_key(*parts):
    raw = json.dumps([STYLE_VERSION, *parts], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()[:24]


def _words(text):
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def transcript_matches(expected, transcript):
    """The narrator read the script, not its own words: compare word sequences."""
    if not transcript:
        return True  # Some responses omit the transcript; the audio itself is still the requested text.
    return (
        SequenceMatcher(None, _words(expected), _words(transcript)).ratio()
        >= MIN_TRANSCRIPT_MATCH
    )


class ClipLimit(RuntimeError):
    """This run may not voice any more clips (per-run or daily cap reached)."""


@dataclass
class Narrator:
    """Voices text through the OpenAI gateway, verifying the transcript and counting clips."""

    voice: str = DEFAULT_VOICE
    model: str = DEFAULT_MODEL
    allowance: int = MAX_NEW_CLIPS_PER_RUN
    speak: object = None
    voiced: int = 0
    _voice_failed: bool = field(default=False, repr=False)

    def __post_init__(self):
        if self.speak is None:
            from app.agent.openai_client import generate_speech

            self.speak = generate_speech

    def __call__(self, text):
        if self.voiced >= self.allowance:
            raise ClipLimit("clip allowance reached")
        last = None
        for _ in range(2):
            try:
                audio, transcript = self.speak(
                    text, system=NARRATOR, voice=self.voice, model=self.model
                )
            except Exception as error:
                if (
                    not self._voice_failed
                    and self.voice != FALLBACK_VOICE
                    and "voice" in str(error).lower()
                ):
                    logger.warning("brief_audio_voice_unavailable voice=%s", self.voice)
                    self._voice_failed, self.voice = True, FALLBACK_VOICE
                    continue
                raise
            self.voiced += 1
            if audio and transcript_matches(text, transcript):
                return audio
            last = "transcript_mismatch" if audio else "empty_audio"
            if self.voiced >= self.allowance:
                break
        raise ValueError(f"narration failed: {last}")


def fetch(url, timeout=20):
    request = urllib.request.Request(url, headers={"User-Agent": "informa-brief-audio"})
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - our own Pages site
        return response.read()


def fetch_json(url):
    try:
        return json.loads(fetch(url))
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return None


def _entries(manifest):
    if not isinstance(manifest, dict):
        return []
    clips = [
        manifest.get("intro"),
        manifest.get("outro"),
        *(manifest.get("stories") or []),
    ]
    return [
        clip
        for clip in clips
        if isinstance(clip, dict) and clip.get("key") and clip.get("url")
    ]


@dataclass
class Builder:
    site: Path
    base_url: str
    narrator: Narrator
    voice_key: str
    write_line: object = write_line
    fetch: object = fetch
    previous: dict = field(default_factory=dict)
    known: dict = field(default_factory=dict)
    written: set = field(default_factory=set)
    reused: int = 0

    @property
    def folder(self):
        return self.site / "brief-audio"

    def manifest_url(self, edition):
        return f"{self.base_url.rstrip('/')}/brief-audio/{edition}.json"

    def load_previous(self, fetch_manifest=fetch_json):
        index = fetch_manifest(f"{self.base_url.rstrip('/')}/brief-audio/clips.json")
        if isinstance(index, dict):
            for key, clip in index.items():
                if isinstance(clip, dict) and clip.get("url"):
                    self.known[key] = {**clip, "key": key}
        for edition in EDITIONS:
            manifest = fetch_manifest(self.manifest_url(edition))
            if isinstance(manifest, dict) and manifest.get("stories") is not None:
                self.previous[edition] = manifest
                for clip in _entries(manifest):
                    self.known[clip["key"]] = clip

    def _save(self, key, data, text=None):
        path = self.folder / "clips" / f"{key}.mp3"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        self.written.add(key)
        if text is not None:
            self.known[key] = {
                **self.known.get(key, {}),
                "key": key,
                "url": f"clips/{key}.mp3",
                "text": text,
            }
        return f"clips/{key}.mp3"

    def _reuse(self, key):
        if key in self.written:
            return f"clips/{key}.mp3"
        clip = self.known.get(key)
        if not clip:
            return None
        try:
            data = self.fetch(f"{self.base_url.rstrip('/')}/brief-audio/{clip['url']}")
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            return None
        if not data:
            return None
        self.reused += 1
        return self._save(key, data)

    def clip(self, key, text):
        """A published clip for this text: reused when it was voiced before, voiced otherwise."""
        url = self._reuse(key)
        if url is None:
            spoken = text() if callable(text) else text
            url = self._save(key, self.narrator(spoken), spoken)
            text = spoken
        elif callable(text):
            text = (self.known.get(key) or {}).get("text") or ""
        return {"key": key, "url": url, "text": text}

    def edition(self, edition, articles, week=None):
        spec = EDITIONS[edition]
        label = spec["label"]
        intro_line = spec.get("intro") or intro_text(label)
        manifest = {
            "version": 1,
            "edition": edition,
            "label": label,
            "voice": self.narrator.voice,
            "model": self.narrator.model,
            "disclosure": "AI-generated voice",
            "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "intro": self.clip(
                clip_key(self.voice_key, "intro", intro_line), intro_line
            ),
            "outro": self.clip(clip_key(self.voice_key, "outro", OUTRO), OUTRO),
            "stories": [],
            **({"week": week} if week else {}),
        }
        for article in articles:
            facts = story_facts(article)
            if not facts["id"] or not facts["title"]:
                continue
            key = clip_key(self.voice_key, "story", facts)
            entry = self.clip(key, lambda facts=facts: self.write_line(facts))
            manifest["stories"].append({"id": facts["id"], **entry})
        return manifest

    def index(self, used, now):
        """clips.json for this deploy, carrying clips used in the last few days so they are not voiced again."""
        cutoff = now.timestamp() - KEEP_UNUSED_HOURS * 3600
        index = {}
        for key, clip in list(self.known.items()):
            seen = (
                now.isoformat(timespec="seconds") if key in used else clip.get("seen")
            )
            try:
                recent = (
                    key in used or datetime.fromisoformat(seen).timestamp() >= cutoff
                )
            except (TypeError, ValueError):
                recent = (
                    key in self.written
                )  # Voiced by this run but left unused: keep it for the next one.
                seen = now.isoformat(timespec="seconds")
            if recent and self._reuse(key) is not None:
                index[key] = {
                    "url": f"clips/{key}.mp3",
                    "text": clip.get("text") or "",
                    "seen": seen,
                }
        return index

    def keep_previous(self, edition):
        """Republish the last complete manifest for an edition, with its clips."""
        manifest = self.previous.get(edition)
        if not manifest:
            return None
        for clip in _entries(manifest):
            if self._reuse(clip["key"]) is None:
                return None
        return manifest


def same_audio(old, new):
    """True when a manifest would play the same clips in the same order."""
    keys = lambda manifest: [clip.get("key") for clip in _entries(manifest)]  # noqa: E731
    return bool(old) and keys(old) == keys(new)


def clips_voiced_today(store):
    from app import ai_usage

    try:
        rows = ai_usage.summary(store, days={ai_usage.day()})
    except Exception:  # noqa: BLE001 - accounting outages must not block the brief
        return 0
    return sum(row["calls"] for row in rows if row["task"] == "audio_narration")


def build(
    store,
    site,
    base_url,
    *,
    narrator=None,
    builder_factory=Builder,
    fetch_manifest=fetch_json,
):
    """Write the Pages site for both editions. Returns a summary; ``changed`` says whether to deploy."""
    voice = (os.getenv("NEWS_AUDIO_VOICE") or "").strip() or DEFAULT_VOICE
    model = (os.getenv("NEWS_AUDIO_MODEL") or "").strip() or DEFAULT_MODEL
    try:
        daily = int(os.getenv("NEWS_AUDIO_DAILY_CLIPS") or DEFAULT_DAILY_CLIPS)
    except ValueError:
        daily = DEFAULT_DAILY_CLIPS
    allowance = max(0, min(MAX_NEW_CLIPS_PER_RUN, daily - clips_voiced_today(store)))
    narrator = narrator or Narrator(voice=voice, model=model, allowance=allowance)
    builder = builder_factory(
        site=Path(site),
        base_url=base_url,
        narrator=narrator,
        voice_key=f"{model}:{voice}",
    )
    builder.load_previous(fetch_manifest)
    summary = {"editions": {}, "changed": False}
    started = time.monotonic()
    for edition, spec in EDITIONS.items():
        articles, week = edition_articles(store, spec)
        manifest, status = None, "no brief"
        if articles:
            try:
                manifest, status = builder.edition(edition, articles, week), "current"
            except Exception as error:  # noqa: BLE001 - keep the last complete narration instead
                logger.warning(
                    "brief_audio_edition_failed edition=%s error_type=%s",
                    edition,
                    type(error).__name__,
                )
                status = (
                    "limit reached"
                    if isinstance(error, ClipLimit)
                    else f"failed ({type(error).__name__})"
                )
                manifest = None
        if manifest is None:
            manifest = builder.keep_previous(edition)
            status += ", kept previous" if manifest else ""
        if manifest is None:
            summary["editions"][edition] = {"status": status, "stories": 0}
            continue
        if same_audio(builder.previous.get(edition), manifest):
            manifest = builder.previous[
                edition
            ]  # Keep its timestamp: nothing a listener hears changed.
        else:
            summary["changed"] = True
        path = builder.folder / f"{edition}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1))
        summary["editions"][edition] = {
            "status": status,
            "stories": len(manifest["stories"]),
        }
    used = {
        clip["key"]
        for edition in summary["editions"]
        if (builder.folder / f"{edition}.json").exists()
        for clip in _entries(
            json.loads((builder.folder / f"{edition}.json").read_text())
        )
    }
    index = builder.index(used, datetime.now(UTC))
    if narrator.voiced:
        summary["changed"] = (
            True  # Publish new clips even when no manifest changed, so they are never voiced twice.
        )
    if index:
        builder.folder.mkdir(parents=True, exist_ok=True)
        (builder.folder / "clips.json").write_text(
            json.dumps(index, ensure_ascii=False, indent=1)
        )
    if builder.folder.exists():
        (Path(site) / ".nojekyll").write_text("")
        (Path(site) / "index.html").write_text(
            "<!doctype html><meta charset=utf-8><title>Informa AI audio</title>"
            '<p>Narrated briefs for <a href="https://getinformdaily.com">Informa AI</a>.</p>'
        )
    summary.update(
        voiced=narrator.voiced,
        reused=builder.reused,
        voice=narrator.voice,
        model=narrator.model,
        seconds=round(time.monotonic() - started, 1),
    )
    return summary
