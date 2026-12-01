"""Phase 13 - Health issue product relationship schemas."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationInfo,
    field_validator,
    model_validator,
)

from app.schemas.medical_concepts.clinical_entities.common import ClinicalEntityStatus

ProductRelationshipType = Literal["intended_use", "conditional", "not_recommended"]
ProductRelationshipDirection = Literal["health_issue_to_product"]


class ProductRelationshipWrite(BaseModel):
    """Shared writable product relationship fields."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    relationship_type: ProductRelationshipType
    intended_use: str = Field(min_length=1, max_length=4000)
    region: str = Field(min_length=1, max_length=100)
    formulation: str = Field(min_length=1, max_length=250)
    applicability: str = Field(min_length=1, max_length=4000)
    limitations: str | None = Field(default=None, max_length=4000)
    source_reference: str = Field(min_length=1, max_length=4000)
    evidence_notes: str | None = Field(default=None, max_length=10000)

    @field_validator(
        "intended_use",
        "region",
        "formulation",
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

    @field_validator("region", "formulation")
    @classmethod
    def normalize_scope(cls, value: str, info: ValidationInfo) -> str:
        """Normalize whitespace and case for duplicate detection."""

        normalized = " ".join(value.split()).casefold()
        limit = 100 if info.field_name == "region" else 250
        if len(normalized) > limit:
            raise ValueError(
                f"Normalized {info.field_name} exceeds {limit} characters."
            )
        return normalized

    @model_validator(mode="after")
    def validate_relationship_context(self):
        """Conditional and negative links require explicit limitations."""

        if (
            self.relationship_type in ("conditional", "not_recommended")
            and not self.limitations
        ):
            raise ValueError(
                "Limitations are required for conditional "
                "and not recommended relationships."
            )

        return self


class HealthIssueProductCreate(ProductRelationshipWrite):
    """Create a new product relationship in draft state."""

    health_issue_id: uuid.UUID
    product_id: uuid.UUID


class HealthIssueProductUpdate(ProductRelationshipWrite):
    """Replace editable metadata of an existing draft."""

    version: int = Field(ge=1)


class HealthIssueProductRead(BaseModel):
    """Serialized product relationship and linked entity details."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    health_issue_id: uuid.UUID
    health_issue_name: str
    product_id: uuid.UUID
    product_name: str
    relationship_type: ProductRelationshipType
    direction: ProductRelationshipDirection
    intended_use: str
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


class HealthIssueProductList(BaseModel):
    """Paginated product relationship results."""

    items: list[HealthIssueProductRead]
    total: int
    page: int
    page_size: int
