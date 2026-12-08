"""Publisher metadata for the legacy digest pipeline."""

from pydantic import BaseModel

from app.sanitation import sanitize_story_excerpt, sanitize_text


class DigestOutput(BaseModel):
    title: str
    summary: str
    whyItMatters: str = ""
    keyTakeaway: str = ""


class DigestAgent:
    def generate_digest(self, title: str, content: str, article_type: str) -> DigestOutput:
        return DigestOutput(
            title=sanitize_text(title, 500) or "Publisher update",
            summary=sanitize_story_excerpt(content, article_type, video_fallback=False),
        )
