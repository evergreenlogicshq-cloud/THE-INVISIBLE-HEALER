"""Phase 13 - Health issue and product relationship."""

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.admin.medical_concepts.catalog_entities.product import Product
from app.models.admin.medical_concepts.clinical_entities.base import utc_now
from app.models.admin.medical_concepts.clinical_entities.health_issue import HealthIssue


class HealthIssueProduct(Base):
    """Reviewed product association, not a treatment authorization."""

    __tablename__ = "health_issue_products"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    health_issue_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("health_issues.concept_id", ondelete="RESTRICT"),
        nullable=False,
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("products.concept_id", ondelete="RESTRICT"),
        nullable=False,
    )
    relationship_type: Mapped[str] = mapped_column(String(30), nullable=False)
    direction: Mapped[str] = mapped_column(
        String(30), nullable=False, default="health_issue_to_product"
    )
    intended_use: Mapped[str] = mapped_column(Text, nullable=False)
    region: Mapped[str] = mapped_column(String(100), nullable=False)
    formulation: Mapped[str] = mapped_column(String(250), nullable=False)
    applicability: Mapped[str] = mapped_column(Text, nullable=False)
    limitations: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_reference: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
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
    retired_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # ORM navigation.
    health_issue: Mapped[HealthIssue] = relationship()
    product: Mapped[Product] = relationship()

    __table_args__ = (
        UniqueConstraint(
            "health_issue_id",
            "product_id",
            "relationship_type",
            "region",
            "formulation",
            name="uq_health_issue_products_scope",
        ),
        CheckConstraint(
            "relationship_type IN ('intended_use', 'conditional', 'not_recommended')",
            name="relationship_type",
        ),
        CheckConstraint(
            "direction = 'health_issue_to_product'",
            name="relationship_direction",
        ),
        CheckConstraint(
            "status IN ('draft', 'in_review', 'approved', 'retired')",
            name="relationship_status",
        ),
        CheckConstraint(
            "version >= 1",
            name="relationship_version",
        ),
        CheckConstraint(
            "length(trim(intended_use)) > 0",
            name="relationship_intended_use",
        ),
        CheckConstraint(
            "length(trim(region)) > 0",
            name="relationship_region",
        ),
        CheckConstraint(
            "length(trim(formulation)) > 0",
            name="relationship_formulation",
        ),
        CheckConstraint(
            "length(trim(applicability)) > 0",
            name="relationship_context",
        ),
        CheckConstraint(
            "length(trim(source_reference)) > 0",
            name="relationship_source",
        ),
        CheckConstraint(
            "relationship_type = 'intended_use' OR "
            "(limitations IS NOT NULL "
            "AND length(trim(limitations)) > 0)",
            name="relationship_limitations",
        ),
        CheckConstraint(
            "status != 'approved' OR "
            "(reviewed_by IS NOT NULL "
            "AND reviewed_at IS NOT NULL "
            "AND review_notes IS NOT NULL "
            "AND length(trim(review_notes)) > 0)",
            name="relationship_approval",
        ),
        Index(
            "ix_health_issue_products_health_issue_status",
            "health_issue_id",
            "status",
        ),
        Index(
            "ix_health_issue_products_product_status",
            "product_id",
            "status",
        ),
        Index(
            "ix_health_issue_products_status",
            "status",
        ),
        Index(
            "ix_health_issue_products_type_status",
            "relationship_type",
            "status",
        ),
    )
