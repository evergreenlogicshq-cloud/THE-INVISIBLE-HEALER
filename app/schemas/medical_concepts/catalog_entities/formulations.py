"""Phase 16 - Product formulation validation schemas."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.medical_concepts.catalog_entities.common import ReferenceUnit

ServingUnit = Literal[
    "capsule",
    "tablet",
    "scoop",
    "drop",
    "packet",
    "serving",
    "g",
    "mg",
    "mL",
    "L",
]

IngredientRole = Literal["medicinal", "non_medicinal", "unspecified"]
FormulationStatus = Literal["draft", "in_review", "approved"]
FormulationAction = Literal["submit", "approve", "reject"]


class FormulationSchema(BaseModel):
    """Shared schema configuration."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("*")
    @classmethod
    def reject_null_characters(cls, value):
        if isinstance(value, str) and "\x00" in value:
            raise ValueError("Invalid text value.")

        return value


class ProductIngredientWrite(FormulationSchema):
    """Ingredient information within a formulation."""

    ingredient_id: uuid.UUID
    amount: Decimal | None = Field(
        default=None,
        gt=0,
        max_digits=18,
        decimal_places=6,
        allow_inf_nan=False,
    )
    unit: ReferenceUnit | None = None
    ingredient_role: IngredientRole = "unspecified"
    preparation: str | None = Field(default=None, max_length=250)
    notes: str | None = Field(default=None, max_length=4000)

    @field_validator("amount", mode="before")
    @classmethod
    def reject_float_amount(cls, value):
        if isinstance(value, (float, bool)):
            raise ValueError(  # noqa: TRY004
                "Ingredient amounts must use decimal strings."
            )

        return value

    @model_validator(mode="after")
    def validate_amount_and_unit(self):
        if (self.amount is None) != (self.unit is None):
            raise ValueError(
                "Amount and unit must be provided together. "
                "Unknown dosage requires both fields to be null."
            )

        return self


class FormulationWrite(FormulationSchema):
    """Complete formulation draft."""

    serving_amount: Decimal = Field(
        gt=0, max_digits=18, decimal_places=6, allow_inf_nan=False
    )
    serving_unit: ServingUnit
    serving_basis: str = Field(min_length=1, max_length=200)
    source_reference: str = Field(default="", max_length=4000)
    notes: str | None = Field(default=None, max_length=10000)
    ingredients: list[ProductIngredientWrite] = Field(
        default_factory=list, max_length=250
    )

    @field_validator("serving_amount", mode="before")
    @classmethod
    def reject_float_serving_amount(cls, value):
        if isinstance(value, (float, bool)):
            raise ValueError(  # noqa: TRY004
                "Serving amount must use a decimal string."
            )

        return value

    @model_validator(mode="after")
    def prevent_duplicate_ingredients(self):
        ingredient_ids = [item.ingredient_id for item in self.ingredients]

        if len(ingredient_ids) != len(set(ingredient_ids)):
            raise ValueError(
                "Duplicate ingredients are not allowed within a formulation version."
            )

        return self


class FormulationCreate(FormulationWrite):
    """Create a new formulation version."""

    supersedes_id: uuid.UUID | None = None


class FormulationUpdate(FormulationWrite):
    """Replace the editable content of a draft."""

    revision: int = Field(ge=1)


class FormulationLifecycleRequest(FormulationSchema):
    """Version-controlled formulation review action."""

    revision: int = Field(ge=1)
    notes: str | None = Field(default=None, max_length=2000)


class ProductIngredientRead(ProductIngredientWrite):
    """Persisted ingredient response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    formulation_version_id: uuid.UUID
    ingredient_name: str
    created_at: datetime


class FormulationRead(FormulationWrite):
    """Complete persisted formulation response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID
    version: int
    revision: int
    supersedes_id: uuid.UUID | None
    status: FormulationStatus
    created_by: uuid.UUID
    updated_by: uuid.UUID
    reviewed_by: uuid.UUID | None
    review_notes: str | None
    created_at: datetime
    updated_at: datetime
    reviewed_at: datetime | None
    ingredients: list[ProductIngredientRead]


class IngredientOption(FormulationSchema):
    """Ingredient selection option."""

    id: uuid.UUID
    canonical_name: str
    status: str
