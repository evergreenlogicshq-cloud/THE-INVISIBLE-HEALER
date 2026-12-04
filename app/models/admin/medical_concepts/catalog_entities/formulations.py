"""Phase 16 - Product ingredient formulation ORM models."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.admin.medical_concepts.catalog_entities.ingredient import Ingredient
from app.models.admin.medical_concepts.catalog_entities.product import Product
from app.models.admin.medical_concepts.clinical_entities.base import utc_now


class FormulationVersion(Base):
    """Versioned product formulation."""

    __tablename__ = "formulation_versions"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("products.concept_id", ondelete="RESTRICT"),
        nullable=False,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    supersedes_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("formulation_versions.id", ondelete="RESTRICT"),
        nullable=True,
    )
    serving_amount: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    serving_unit: Mapped[str] = mapped_column(String(30), nullable=False)
    serving_basis: Mapped[str] = mapped_column(String(200), nullable=False)
    source_reference: Mapped[str] = mapped_column(Text, nullable=False, default="")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    updated_by: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True
    )
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    product: Mapped[Product] = relationship()

    ingredients: Mapped[list["ProductIngredient"]] = relationship(
        back_populates="formulation",
        cascade="all, delete-orphan",
        order_by="ProductIngredient.created_at",
    )

    __table_args__ = (
        UniqueConstraint(
            "product_id",
            "version",
            name="uq_formulation_versions_product_version",
        ),
        CheckConstraint(
            "version >= 1",
            name="formulation_version",
        ),
        CheckConstraint(
            "revision >= 1",
            name="formulation_revision",
        ),
        CheckConstraint(
            "serving_amount > 0",
            name="serving_amount_positive",
        ),
        CheckConstraint(
            "serving_unit IN "
            "('capsule', 'tablet', 'scoop', 'drop', "
            "'packet', 'serving', 'g', 'mg', 'mL', 'L')",
            name="serving_unit",
        ),
        CheckConstraint(
            "length(trim(serving_basis)) > 0",
            name="serving_basis",
        ),
        CheckConstraint(
            "status IN ('draft', 'in_review', 'approved')",
            name="formulation_status",
        ),
        CheckConstraint(
            "status != 'approved' OR "
            "(reviewed_by IS NOT NULL AND "
            "reviewed_at IS NOT NULL AND "
            "length(trim(source_reference)) > 0)",
            name="formulation_approval",
        ),
        Index(
            "ix_formulation_versions_product_status",
            "product_id",
            "status",
        ),
    )


class ProductIngredient(Base):
    """Ingredient belonging to an exact formulation version."""

    __tablename__ = "product_ingredients"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    formulation_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "formulation_versions.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    ingredient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "ingredients.concept_id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(30), nullable=True)
    ingredient_role: Mapped[str] = mapped_column(
        String(30), nullable=False, default="unspecified"
    )
    preparation: Mapped[str | None] = mapped_column(String(250), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    formulation: Mapped[FormulationVersion] = relationship(back_populates="ingredients")
    ingredient: Mapped[Ingredient] = relationship()

    __table_args__ = (
        UniqueConstraint(
            "formulation_version_id",
            "ingredient_id",
            name="uq_product_ingredients_version_ingredient",
        ),
        CheckConstraint(
            "amount IS NULL OR amount > 0",
            name="ingredient_amount_positive",
        ),
        CheckConstraint(
            "(amount IS NULL AND unit IS NULL) OR "
            "(amount IS NOT NULL AND unit IS NOT NULL)",
            name="ingredient_amount_complete",
        ),
        CheckConstraint(
            "unit IS NULL OR unit IN ('mcg', 'mg', 'g', 'kg', 'mL', 'L', 'IU', 'CFU')",
            name="ingredient_unit",
        ),
        CheckConstraint(
            "ingredient_role IN ('medicinal', 'non_medicinal', 'unspecified')",
            name="ingredient_role",
        ),
        Index(
            "ix_product_ingredients_ingredient_id",
            "ingredient_id",
        ),
    )
