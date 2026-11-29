from typing import Literal

from pydantic import BaseModel, Field, field_validator


class SummaryRequest(BaseModel):
    content: str = Field(min_length=1, max_length=60000)
    title: str = Field(default="", max_length=1000)
    language: Literal["en"] = "en"
    max_new_tokens: int | None = Field(default=None, description="The model uses 142 output tokens.")

    @field_validator("max_new_tokens")
    @classmethod
    def validate_generation_limit(cls, value: int | None) -> int | None:
        if value not in (None, 142):
            raise ValueError("English pipeline uses a fixed max_new_tokens=142; omit this field.")
        return value

    @field_validator("content", "title")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("content")
    @classmethod
    def require_content(cls, value: str) -> str:
        if not value:
            raise ValueError("Article content must not be blank")
        return value


class SummaryResponse(BaseModel):
    summary: str
    language: Literal["en"]
    final_summary: str | None = None
    verification_status: Literal["VERIFIED", "USABLE_WITH_CAUTION", "REVIEW_REQUIRED"] | None = None
    notice: str | None = None
    model_version: str | None = None
    evidence: str | None = None
    claims: list[dict] | None = None
    edits: list[dict] | None = None
    timing_s_per_article: dict[str, float] | None = None
