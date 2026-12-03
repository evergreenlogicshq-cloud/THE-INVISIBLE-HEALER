"""Phase 15 - Symptom product relationship schemas."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.medical_concepts.clinical_entities.common import ClinicalEntityStatus
from app.schemas.relationships.health_issue_product import (
    ProductRelationshipType,
    ProductRelationshipWrite,
)


class SymptomProductWrite(ProductRelationshipWrite):
    """Shared writable symptom product fields."""

    qualifier: str | None = Field(default=None, max_length=4000)

    @field_validator("qualifier")
    @classmethod
    def validate_qualifier(cls, value: str | None) -> str | None:
        if value is not None and "\x00" in value:
            raise ValueError("Invalid qualifier text.")

        return value or None


class SymptomProductCreate(SymptomProductWrite):
    """Create a symptom product relationship."""

    symptom_id: uuid.UUID
    product_id: uuid.UUID


class SymptomProductUpdate(SymptomProductWrite):
    """Update a draft symptom product relationship."""

    version: int = Field(ge=1)


class SymptomProductRead(BaseModel):
    """Serialized symptom product association."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    symptom_id: uuid.UUID
    symptom_name: str
    product_id: uuid.UUID
    product_name: str
    relationship_type: ProductRelationshipType
    direction: Literal["symptom_to_product"]
    intended_use: str
    qualifier: str | None
    region: str
    formulation: str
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


class SymptomProductList(BaseModel):
    """Paginated symptom product relationships."""

    items: list[SymptomProductRead]
    total: int
    page: int
    page_size: int
