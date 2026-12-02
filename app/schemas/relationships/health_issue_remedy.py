"""Phase 14 - Health issue remedy relationship schemas."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.medical_concepts.clinical_entities.common import ClinicalEntityStatus

RemedyRelationshipType = Literal["helps", "avoid", "caution"]
RemedyRelationshipDirection = Literal["health_issue_to_remedy"]


class RemedyRelationshipWrite(BaseModel):
    """Shared writable remedy relationship fields."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    relationship_type: RemedyRelationshipType
    applicability: str = Field(min_length=1, max_length=4000)
    limitations: str | None = Field(default=None, max_length=4000)
    source_reference: str = Field(min_length=1, max_length=4000)
    evidence_notes: str | None = Field(default=None, max_length=10000)

    @field_validator(
        "applicability", "limitations", "source_reference", "evidence_notes"
    )
    @classmethod
    def validate_text(cls, value: str | None) -> str | None:
        if value is not None and "\x00" in value:
            raise ValueError("Invalid text content")

        return value

    @model_validator(mode="after")
    def validate_relationship_context(self):
        """Avoid and caution relationships require limitations."""

        if self.relationship_type in ("avoid", "caution") and not self.limitations:
            raise ValueError(
                "Limitations are required for avoid and caution relationships."
            )

        return self


class HealthIssueRemedyCreate(RemedyRelationshipWrite):
    """Create a new remedy relationship in draft state."""

    health_issue_id: uuid.UUID
    remedy_id: uuid.UUID


class HealthIssueRemedyUpdate(RemedyRelationshipWrite):
    """Replace editable metadata of an existing draft."""

    version: int = Field(ge=1)


class RemedyRelationshipConflict(BaseModel):
    """Conflicting relationship identified during review."""

    id: uuid.UUID
    relationship_type: RemedyRelationshipType
    status: ClinicalEntityStatus
    applicability: str
    limitations: str | None


class HealthIssueRemedyRead(BaseModel):
    """Serialized remedy relationship and linked entity details."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    health_issue_id: uuid.UUID
    health_issue_name: str
    remedy_id: uuid.UUID
    remedy_name: str
    relationship_type: RemedyRelationshipType
    direction: RemedyRelationshipDirection
    applicability: str
    limitations: str | None
    source_reference: str
    evidence_notes: str | None
    status: ClinicalEntityStatus
    version: int
    created_by: uuid.UUID
    updated_by: uuid.UUID
    reviewed_by: uuid.UUID | None
    review_notes: str | None
    created_at: datetime
    updated_at: datetime
    reviewed_at: datetime | None
    retired_at: datetime | None


class HealthIssueRemedyList(BaseModel):
    """Paginated remedy relationship results."""

    items: list[HealthIssueRemedyRead]
    total: int
    page: int
    page_size: int
