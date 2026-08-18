"""
Schema for a normalized job record.

Every raw item from the source is validated against this model before it's
allowed into storage. A validation failure = "schema drift" (source changed
shape) rather than a silent bad-data insert or an unhandled crash.
"""

from __future__ import annotations
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, field_validator


class JobRecord(BaseModel):
    external_id: str = Field(..., description="Unique ID from source, for dedup")
    title: str
    company: str
    location: Optional[str] = None
    remote: bool = False
    url: str
    tags: list[str] = Field(default_factory=list)
    posted_at: Optional[datetime] = None
    fetched_at: datetime = Field(default_factory=datetime.utcnow)

    @field_validator("title", "company", "url")
    @classmethod
    def not_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("required field is empty")
        return v.strip()


class SchemaDriftError(Exception):
    """Raised when a raw source record fails to map onto JobRecord."""

    def __init__(self, raw_record: dict, original_error: Exception):
        self.raw_record = raw_record
        self.original_error = original_error
        super().__init__(f"Schema drift detected: {original_error}")
