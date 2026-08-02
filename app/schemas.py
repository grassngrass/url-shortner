"""Pydantic request/response schemas for the API."""

from datetime import datetime

from pydantic import BaseModel, Field


class ShortenRequest(BaseModel):
    url: str = Field(..., description="The long URL to shorten.")
    custom_alias: str | None = Field(
        default=None,
        description="Optional desired short code (3-16 chars: letters, digits, _ or -).",
    )
    expires_in_seconds: int | None = Field(
        default=None,
        gt=0,
        description="Optional TTL in seconds; the link returns 410 Gone afterwards.",
    )


class ShortenResponse(BaseModel):
    short_code: str
    short_url: str
    long_url: str
    created_at: datetime
    expires_at: datetime | None


class StatsResponse(BaseModel):
    short_code: str
    long_url: str
    click_count: int
    created_at: datetime
    last_accessed: datetime | None
    expires_at: datetime | None
