"""Common metadata for public video and podcast feeds."""

import re
from urllib.parse import parse_qs, urlsplit

MEDIA_KINDS = frozenset({"video", "podcast"})
PODCAST_FEED_ENTRIES = 750
YOUTUBE_CHANNEL = re.compile(r"UC[A-Za-z0-9_-]{22}\Z")
YOUTUBE_VIDEO = re.compile(r"[A-Za-z0-9_-]{11}\Z")
MEDIA_PROMOTION = re.compile(
    r"^(?:trailer\b|teaser\b|sponsored\b|advertisement\b|giveaway\b)", re.I
)


def youtube_video_url(url):
    parts = urlsplit(url)
    host = parts.hostname
    if host == "youtu.be":
        value = parts.path.removeprefix("/")
    elif host in {"youtube.com", "www.youtube.com", "m.youtube.com"}:
        if parts.path == "/watch":
            ids = parse_qs(parts.query, max_num_fields=64).get("v", [])
            value = ids[0] if len(ids) == 1 else ""
        else:
            path = parts.path.split("/")
            value = path[-1] if len(path) == 3 and path[1] in {"live", "embed"} else ""
    else:
        return ""
    return (
        f"https://www.youtube.com/watch?v={value}"
        if YOUTUBE_VIDEO.fullmatch(value)
        else ""
    )


def duration_seconds(value):
    """iTunes durations may be integer seconds, MM:SS, or HH:MM:SS."""
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{1,6}(?::[0-5][0-9]){0,2}", value.strip()
    ):
        return None
    parts = [int(part) for part in value.strip().split(":")]
    seconds = sum(part * 60**unit for unit, part in enumerate(reversed(parts)))
    return seconds if 0 < seconds <= 86400 else None
