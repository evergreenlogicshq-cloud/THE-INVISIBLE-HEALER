"""Phase 15 - Symptom remedy relationship schemas."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.medical_concepts.clinical_entities.common import ClinicalEntityStatus
from app.schemas.relationships.health_issue_remedy import (
    RemedyRelationshipType,
    RemedyRelationshipWrite,
)


class SymptomRemedyWrite(RemedyRelationshipWrite):
    """Shared writable symptom remedy fields."""

    qualifier: str | None = Field(default=None, max_length=4000)

    @field_validator("qualifier")
    @classmethod
    def validate_qualifier(cls, value: str | None) -> str | None:
        if value is not None and "\x00" in value:
            raise ValueError("Invalid qualifier text.")

        return value or None


class SymptomRemedyCreate(SymptomRemedyWrite):
    """Create a symptom remedy relationship."""

    symptom_id: uuid.UUID
    remedy_id: uuid.UUID


class SymptomRemedyUpdate(SymptomRemedyWrite):
    """Update a draft symptom remedy relationship."""

    version: int = Field(ge=1)


class SymptomRemedyRead(BaseModel):
    """Serialized symptom remedy association."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    symptom_id: uuid.UUID
    symptom_name: str
    remedy_id: uuid.UUID
    remedy_name: str
    relationship_type: RemedyRelationshipType
    direction: Literal["symptom_to_remedy"]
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


class SymptomRemedyList(BaseModel):
    """Paginated symptom remedy relationships."""

    items: list[SymptomRemedyRead]
    total: int
    page: int
    page_size: int
