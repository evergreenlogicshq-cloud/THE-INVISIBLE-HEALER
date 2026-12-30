"""Phase 17 - ORM access to documents and exact versions."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.admin.documents import Document, DocumentVersion


def get_document(
    db: Session,
    document_id: uuid.UUID,
    *,
    lock: bool = False,
) -> Document | None:

    statement = select(Document).where(Document.id == document_id)

    if lock:
        statement = statement.with_for_update()

    return db.scalar(statement)


def list_documents(
    db: Session,
    *,
    query: str = "",
    status: str | None = None,
    offset: int = 0,
    limit: int = 50,
) -> list[Document]:

    statement = select(Document)

    if query.strip():
        statement = statement.where(
            Document.title.icontains(
                query.strip(),
                autoescape=True,
            )
        )

    if status is not None:
        statement = statement.where(Document.status == status)

    statement = (
        statement.order_by(Document.updated_at.desc(), Document.id)
        .offset(offset)
        .limit(limit)
    )

    return list(db.scalars(statement))


def list_versions(db: Session, document_id: uuid.UUID) -> list[DocumentVersion]:

    statement = (
        select(DocumentVersion)
        .where(DocumentVersion.document_id == document_id)
        .order_by(DocumentVersion.version.desc())
    )

    return list(db.scalars(statement))


def latest_version(db: Session, document_id: uuid.UUID) -> DocumentVersion | None:

    statement = (
        select(DocumentVersion)
        .where(DocumentVersion.document_id == document_id)
        .order_by(DocumentVersion.version.desc())
        .limit(1)
    )

    return db.scalar(statement)


def get_version(
    db: Session, document_id: uuid.UUID, version_id: uuid.UUID
) -> DocumentVersion | None:

    statement = select(DocumentVersion).where(
        DocumentVersion.document_id == document_id,
        DocumentVersion.id == version_id,
    )

    return db.scalar(statement)
