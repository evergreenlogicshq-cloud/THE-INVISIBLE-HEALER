"""Phase 12 - Health issue and symptom relationship."""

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
from app.models.admin.medical_concepts.clinical_entities.base import utc_now
from app.models.admin.medical_concepts.clinical_entities.health_issue import HealthIssue
from app.models.admin.medical_concepts.clinical_entities.symptom import Symptom


class HealthIssueSymptom(Base):
    """Evidence-backed association, not a diagnosis."""

    __tablename__ = "disease_symptoms"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    health_issue_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("health_issues.concept_id", ondelete="RESTRICT"),
        nullable=False,
    )
    symptom_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("symptoms.concept_id", ondelete="RESTRICT"),
        nullable=False,
    )
    relationship_type: Mapped[str] = mapped_column(
        String(30), nullable=False, default="associated"
    )
    direction: Mapped[str] = mapped_column(
        String(30), nullable=False, default="health_issue_to_symptom"
    )
    strength: Mapped[str | None] = mapped_column(String(20), nullable=True)
    qualifier: Mapped[str | None] = mapped_column(String(250), nullable=True)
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
    symptom: Mapped[Symptom] = relationship()

    __table_args__ = (
        UniqueConstraint(
            "health_issue_id",
            "symptom_id",
            "relationship_type",
            name="uq_disease_symptoms_pair_type",
        ),
        CheckConstraint(
            "relationship_type IN "
            "('associated', 'characteristic', "
            "'possible', 'atypical')",
            name="relationship_type",
        ),
        CheckConstraint(
            "direction = 'health_issue_to_symptom'",
            name="relationship_direction",
        ),
        CheckConstraint(
            "strength IS NULL OR strength IN ('weak', 'moderate', 'strong')",
            name="relationship_strength",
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
            "status != 'approved' OR "
            "(reviewed_by IS NOT NULL "
            "AND reviewed_at IS NOT NULL "
            "AND review_notes IS NOT NULL "
            "AND length(trim(review_notes)) > 0)",
            name="relationship_approval",
        ),
        Index(
            "ix_disease_symptoms_health_issue_status",
            "health_issue_id",
            "status",
        ),
        Index(
            "ix_disease_symptoms_symptom_status",
            "symptom_id",
            "status",
        ),
        Index(
            "ix_disease_symptoms_status",
            "status",
        ),
    )
