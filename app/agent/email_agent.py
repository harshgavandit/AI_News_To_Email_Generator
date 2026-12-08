from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field
from app.sanitation import sanitize_text

class EmailIntroduction(BaseModel):
    greeting: str = Field(description="Personalized greeting with user's name and date")
    introduction: str = Field(description="2-3 sentence overview of what's in the top 10 ranked articles")


class RankedArticleDetail(BaseModel):
    digest_id: str
    rank: int
    relevance_score: float | None
    title: str
    summary: str
    url: str
    article_type: str
    reasoning: Optional[str] = None
    publisher: str = ""
    author: str = ""
    topic: str = ""
    topic_label: str = "Technology"
    coverage: str = ""
    region: str = ""
    region_id: str = ""
    language: str = ""
    research_status: str | None = None
    published_at: str = ""
    whyItMatters: str = ""
    keyTakeaway: str = ""
    summary_basis: str = ""
    publisher_excerpt: str = ""


class EmailDigestResponse(BaseModel):
    introduction: EmailIntroduction
    articles: List[RankedArticleDetail]
    total_ranked: int
    top_n: int
    
    def to_markdown(self) -> str:
        from app.web_digest import digest_markdown

        return digest_markdown(self.model_dump())


class EmailDigest(BaseModel):
    introduction: EmailIntroduction
    ranked_articles: List[dict] = Field(description="Top 10 ranked articles with their details")


class EmailAgent:
    def __init__(self, user_profile: dict):
        self.user_profile = user_profile

    def generate_introduction(self, ranked_articles: List) -> EmailIntroduction:
        current_date = datetime.now().strftime("%B %d, %Y")
        reader = sanitize_text(self.user_profile.get("name"), 80) or "Reader"
        total = len(ranked_articles)
        label = "story" if total == 1 else "stories"
        return EmailIntroduction(
            greeting=f"Your technology brief for {current_date}, {reader}.",
            introduction=(
                f"{total} {label} selected for your interests. Follow the publisher links for details."
                if total else "No stories matched this edition."
            ),
        )

    def create_email_digest(self, ranked_articles: List[dict], limit: int = 10) -> EmailDigest:
        top_articles = ranked_articles[:limit]
        introduction = self.generate_introduction(top_articles)
        
        return EmailDigest(
            introduction=introduction,
            ranked_articles=top_articles
        )
    
    def create_email_digest_response(self, ranked_articles: List[RankedArticleDetail], total_ranked: int, limit: int = 10) -> EmailDigestResponse:
        top_articles = ranked_articles[:limit]
        introduction = self.generate_introduction(top_articles)
        
        return EmailDigestResponse(
            introduction=introduction,
            articles=top_articles,
            total_ranked=total_ranked,
            top_n=limit
        )

