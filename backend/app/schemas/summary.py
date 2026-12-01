from typing import Literal

from pydantic import BaseModel, Field, ValidationInfo, field_validator


SummaryLanguage = Literal["en", "vn", "vi"]


class SummaryRequest(BaseModel):
    content: str = Field(min_length=1, max_length=60000)
    title: str = Field(default="", max_length=1000)
    language: SummaryLanguage = "en"
    max_new_tokens: int | None = Field(
        default=None,
        description="Omit this field. The English pipeline uses 142 output tokens and the Vietnamese pipeline uses 128.",
    )

    @field_validator("max_new_tokens")
    @classmethod
    def validate_generation_limit(cls, value: int | None, info: ValidationInfo) -> int | None:
        if info.data.get("language", "en") == "en":
            if value not in (None, 142):
                raise ValueError("English pipeline uses a fixed max_new_tokens=142; omit this field.")
        elif value not in (None, 128, 256):
            # The existing Vietnamese client sends 256. The model still uses 128.
            raise ValueError("Vietnamese pipeline uses a fixed max_new_tokens=128; omit this field.")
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
    language: SummaryLanguage
    final_summary: str | None = None
    verification_status: Literal["VERIFIED", "USABLE_WITH_CAUTION", "FALLBACK", "REVIEW_REQUIRED"] | None = None
    notice: str | None = None
    model_version: str | None = None
    evidence: str | None = None
    claims: list[dict] | None = None
    edits: list[dict] | None = None
    timing_s_per_article: dict[str, float] | None = None
