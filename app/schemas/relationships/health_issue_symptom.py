"""Phase 12 - Health issue symptom relationship schemas."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.medical_concepts.clinical_entities.common import ClinicalEntityStatus

RelationshipType = Literal["associated", "characteristic", "possible", "atypical"]
RelationshipStrength = Literal["weak", "moderate", "strong"]
RelationshipDirection = Literal["health_issue_to_symptom"]


class RelationshipWrite(BaseModel):
    """Shared writable relationship fields."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    relationship_type: RelationshipType = "associated"
    strength: RelationshipStrength | None = None
    qualifier: str | None = Field(default=None, max_length=250)
    applicability: str = Field(min_length=1, max_length=4000)
    limitations: str | None = Field(default=None, max_length=4000)
    source_reference: str = Field(min_length=1, max_length=4000)
    evidence_notes: str | None = Field(default=None, max_length=10000)

    @field_validator(
        "qualifier",
        "applicability",
        "limitations",
        "source_reference",
        "evidence_notes",
    )
    @classmethod
    def validate_text(cls, value: str | None) -> str | None:
        if value is not None and "\x00" in value:
            raise ValueError("Invalid text content.")

        return value


class HealthIssueSymptomCreate(RelationshipWrite):
    """Create a new association in draft state."""

    health_issue_id: uuid.UUID
    symptom_id: uuid.UUID


class HealthIssueSymptomUpdate(RelationshipWrite):
    """Replace editable metadata of an existing draft."""

    version: int = Field(ge=1)


class HealthIssueSymptomRead(BaseModel):
    """Serialized relationship and linked entity details."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    health_issue_id: uuid.UUID
    health_issue_name: str
    symptom_id: uuid.UUID
    symptom_name: str
    relationship_type: RelationshipType
    direction: RelationshipDirection
    strength: RelationshipStrength | None
    qualifier: str | None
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


class HealthIssueSymptomList(BaseModel):
    """Paginated relationship results."""

    items: list[HealthIssueSymptomRead]
    total: int
    page: int
    page_size: int


class RelationshipEntityOption(BaseModel):
    """Selectable persisted clinical entity."""

    id: uuid.UUID
    canonical_name: str
    namespace: str
    status: ClinicalEntityStatus
