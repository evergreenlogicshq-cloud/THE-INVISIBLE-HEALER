"""Phase 15 - Symptom and remedy relationship."""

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
from app.models.admin.medical_concepts.catalog_entities.remedy import Remedy
from app.models.admin.medical_concepts.clinical_entities.base import utc_now
from app.models.admin.medical_concepts.clinical_entities.symptom import Symptom


class SymptomRemedy(Base):
    """Reviewed symptom remedy association."""

    __tablename__ = "symptom_remedies"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    symptom_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("symptoms.concept_id", ondelete="RESTRICT"),
        nullable=False,
    )
    remedy_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("remedies.concept_id", ondelete="RESTRICT"),
        nullable=False,
    )
    relationship_type: Mapped[str] = mapped_column(String(30), nullable=False)
    direction: Mapped[str] = mapped_column(
        String(30), nullable=False, default="symptom_to_remedy"
    )
    qualifier: Mapped[str | None] = mapped_column(Text, nullable=True)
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
    symptom: Mapped[Symptom] = relationship()
    remedy: Mapped[Remedy] = relationship()

    __table_args__ = (
        UniqueConstraint(
            "symptom_id",
            "remedy_id",
            "relationship_type",
            name="uq_symptom_remedies_pair_type",
        ),
        CheckConstraint(
            "relationship_type IN ('helps', 'avoid', 'caution')",
            name="relationship_type",
        ),
        CheckConstraint(
            "direction = 'symptom_to_remedy'",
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
            "length(trim(applicability)) > 0",
            name="relationship_context",
        ),
        CheckConstraint(
            "length(trim(source_reference)) > 0",
            name="relationship_source",
        ),
        CheckConstraint(
            "relationship_type = 'helps' OR "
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
            "ix_symptom_remedies_symptom_status",
            "symptom_id",
            "status",
        ),
        Index(
            "ix_symptom_remedies_remedy_status",
            "remedy_id",
            "status",
        ),
        Index(
            "ix_symptom_remedies_status",
            "status",
        ),
        Index(
            "ix_symptom_remedies_type_status",
            "relationship_type",
            "status",
        ),
    )
