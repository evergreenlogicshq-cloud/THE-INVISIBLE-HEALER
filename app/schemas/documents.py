"""Phase 17 - Document registry request and response contracts."""

import uuid
from datetime import UTC, date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

DocumentStatus = Literal["active", "archived"]
DocumentVersionStatus = Literal[
    "draft",
    "in_review",
    "approved",
    "published",
    "superseded",
    "revoked",
]


class DocumentMetadata(BaseModel):
    """Shared document metadata validation."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=300)
    author: str | None = Field(default=None, max_length=300)
    publisher: str | None = Field(default=None, max_length=300)
    edition: str | None = Field(default=None, max_length=100)
    jurisdiction: str | None = Field(default=None, max_length=200)
    effective_date: date | None = None
    review_date: date | None = None
    source_reference: str | None = Field(default=None, max_length=4000)

    @field_validator("*")
    @classmethod
    def validate_text(cls, value):
        if isinstance(value, str) and "\x00" in value:
            raise ValueError("Invalid text value.")

        return value

    @field_validator(
        "author",
        "publisher",
        "edition",
        "jurisdiction",
        "source_reference",
        mode="before",
    )
    @classmethod
    def blank_to_none(cls, value):
        if isinstance(value, str) and not value.strip():
            return None

        return value


class DocumentCreate(DocumentMetadata):
    """Create a logical document and its first metadata version."""


class DocumentUpdate(DocumentMetadata):
    """Create a replacement metadata version."""

    supersedes_id: uuid.UUID


def as_utc(value: datetime | None) -> datetime | None:
    """Normalize timestamps returned by PostgreSQL and SQLite."""

    if value is None:
        return None

    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)

    return value.astimezone(UTC)


class DocumentVersionRead(DocumentMetadata):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    version: int
    supersedes_id: uuid.UUID | None
    status: DocumentVersionStatus
    created_by: uuid.UUID
    created_at: datetime

    @field_validator("created_at")
    @classmethod
    def normalize_timestamp(cls, value):
        return as_utc(value)


class DocumentRead(BaseModel):
    """Logical document response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    status: DocumentStatus
    created_by: uuid.UUID
    updated_by: uuid.UUID
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None

    @field_validator("created_at", "updated_at", "archived_at")
    @classmethod
    def normalize_timestamps(cls, value):
        return as_utc(value)


class DocumentDetail(DocumentRead):
    """Logical document and its complete version history."""

    versions: list[DocumentVersionRead]
