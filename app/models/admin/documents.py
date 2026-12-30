"""Phase 17 - Logical documents and immutable metadata versions."""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.admin.medical_concepts.clinical_entities.base import utc_now


class Document(Base):
    """Stable logical document identity."""

    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(), primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid(), nullable=False)
    updated_by: Mapped[uuid.UUID] = mapped_column(Uuid(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint(
            "length(trim(title)) > 0",
            name="title",
        ),
        CheckConstraint(
            "status IN ('active', 'archived')",
            name="status",
        ),
        CheckConstraint(
            "(status = 'archived' AND archived_at IS NOT NULL) OR "
            "(status = 'active' AND archived_at IS NULL)",
            name="archive_state",
        ),
        Index(
            "ix_documents_status_title",
            "status",
            "title",
        ),
    )


class DocumentVersion(Base):
    """Immutable metadata snapshot of a logical document."""

    __tablename__ = "document_versions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(), primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(),
        ForeignKey("documents.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version: Mapped[int] = mapped_column(nullable=False)
    supersedes_id: Mapped[uuid.UUID | None] = mapped_column(Uuid())
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    author: Mapped[str | None] = mapped_column(String(300))
    publisher: Mapped[str | None] = mapped_column(String(300))
    edition: Mapped[str | None] = mapped_column(String(100))
    jurisdiction: Mapped[str | None] = mapped_column(String(200))
    effective_date: Mapped[date | None] = mapped_column(Date())
    review_date: Mapped[date | None] = mapped_column(Date())
    source_reference: Mapped[str | None] = mapped_column(Text())
    status: Mapped[str] = mapped_column(String(20), default="draft", nullable=False)
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )

    __table_args__ = (
        UniqueConstraint(
            "document_id",
            "version",
            name="uq_doc_versions_number",
        ),
        UniqueConstraint(
            "document_id",
            "id",
            name="uq_doc_versions_document_id",
        ),
        UniqueConstraint(
            "document_id",
            "supersedes_id",
            name="uq_doc_versions_parent",
        ),
        ForeignKeyConstraint(
            ["document_id", "supersedes_id"],
            ["document_versions.document_id", "document_versions.id"],
            ondelete="RESTRICT",
            name="fk_doc_versions_parent",
        ),
        CheckConstraint(
            "version >= 1",
            name="version_positive",
        ),
        CheckConstraint(
            "(version = 1 AND supersedes_id IS NULL) OR "
            "(version > 1 AND supersedes_id IS NOT NULL "
            "AND supersedes_id <> id)",
            name="version_lineage",
        ),
        CheckConstraint(
            "length(trim(title)) > 0",
            name="title",
        ),
        CheckConstraint(
            "status IN ('draft', 'in_review', 'approved', "
            "'published', 'superseded', 'revoked')",
            name="status",
        ),
        Index(
            "ix_document_versions_document_status",
            "document_id",
            "status",
        ),
    )
