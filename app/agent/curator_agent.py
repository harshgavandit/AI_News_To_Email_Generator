"""Rank legacy digests by overlap with the reader's interests."""

from pydantic import BaseModel, Field

from app.selection import words


class RankedArticle(BaseModel):
    digest_id: str
    relevance_score: float = Field(ge=0.0, le=10.0)
    rank: int = Field(ge=1)
    reasoning: str


class CuratorAgent:
    def __init__(self, user_profile: dict):
        self.user_profile = user_profile

    def rank_digests(self, digests: list[dict]) -> list[RankedArticle]:
        interests = words(" ".join(self.user_profile.get("interests", [])))
        ranked = []
        for digest in {row["id"]: row for row in digests}.values():
            title_terms = words(digest["title"]) & interests
            excerpt_terms = (words(digest["summary"]) & interests) - title_terms
            score = min(10.0, 2.0 * len(title_terms) + len(excerpt_terms))
            ranked.append((score, digest["id"]))
        # The repository supplies newest first. Stable sort preserves that order for ties.
        ranked.sort(key=lambda item: item[0], reverse=True)
        return [
            RankedArticle(
                digest_id=ident, relevance_score=score, rank=rank,
                reasoning="Matches your selected interests." if score else "Recent publisher coverage.",
            )
            for rank, (score, ident) in enumerate(ranked, 1)
        ]
