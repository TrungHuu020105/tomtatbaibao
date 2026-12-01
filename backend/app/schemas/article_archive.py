from datetime import datetime
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, field_validator

from app.schemas.summary import SummaryLanguage


class CachedArticle(BaseModel):
    url: str = Field(min_length=1, max_length=2048)
    title: str = Field(max_length=1000)
    source: str = Field(max_length=100)
    category: str = Field(max_length=100)
    description: str = Field(default="", max_length=10000)
    image_url: str | None = Field(default=None, max_length=2048)
    content: str | None = Field(default=None, max_length=500000)
    published_at: datetime | None = None

    @field_validator("url", "image_url")
    @classmethod
    def validate_web_url(cls, value: str | None) -> str | None:
        if value is not None:
            parsed = urlsplit(value)
            if parsed.scheme not in ("http", "https") or not parsed.hostname:
                raise ValueError("Expected an HTTP or HTTPS URL")
        return value


class CachedArticleBatch(BaseModel):
    articles: list[CachedArticle] = Field(min_length=1, max_length=100)


class SavedSummaryRequest(BaseModel):
    language: SummaryLanguage = "en"
