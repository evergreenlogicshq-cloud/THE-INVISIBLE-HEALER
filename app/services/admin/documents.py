"""Phase 17 - Append-only document metadata lifecycle."""

import uuid

from sqlalchemy.orm import Session

from app.models.admin.documents import Document, DocumentVersion
from app.models.admin.medical_concepts.clinical_entities.base import utc_now
from app.repositories.documents import (
    get_document,
    latest_version,
    list_versions,
)
from app.schemas.documents import (
    DocumentCreate,
    DocumentDetail,
    DocumentRead,
    DocumentUpdate,
    DocumentVersionRead,
)
from app.services.admin.audit import record_audit_event
from app.services.admin.medical_concepts.clinical_entities.common import (
    ClinicalEntityConflict,
    ClinicalEntityNotFound,
)

# ============================================
# DOCUMENT VALIDATION
# ============================================


def require_document(
    db: Session,
    document_id: uuid.UUID,
    *,
    lock: bool = False,
) -> Document:

    document = get_document(
        db,
        document_id,
        lock=lock,
    )

    if document is None:
        raise ClinicalEntityNotFound("Document was not found.")

    return document


# ============================================
# DOCUMENT SERIALIZATION
# ============================================


def serialize_document(
    db: Session,
    document: Document,
) -> DocumentDetail:

    return DocumentDetail(
        **DocumentRead.model_validate(document).model_dump(),
        versions=[
            DocumentVersionRead.model_validate(item)
            for item in list_versions(db, document.id)
        ],
    )


# ============================================
# AUDIT LOGGING
# ============================================


def audit_version(
    db: Session,
    version: DocumentVersion,
    action: str,
    actor_id: uuid.UUID,
    trace_id: str,
) -> None:

    record_audit_event(
        db,
        action=f"document.{action}",
        resource_type="document_version",
        resource_id=version.id,
        resource_version=version.version,
        actor_id=actor_id,
        decision="allowed",
        trace_id=trace_id,
    )


# ============================================
# CREATE LOGICAL DOCUMENT AND FIRST VERSION
# ============================================


def create_document(
    db: Session,
    *,
    data: DocumentCreate,
    actor_id: uuid.UUID,
    trace_id: str,
) -> Document:

    document = Document(
        title=data.title,
        created_by=actor_id,
        updated_by=actor_id,
    )

    db.add(document)
    db.flush()

    version = DocumentVersion(
        document_id=document.id,
        version=1,
        created_by=actor_id,
        **data.model_dump(),
    )

    db.add(version)
    db.flush()

    audit_version(
        db,
        version,
        "create",
        actor_id,
        trace_id,
    )

    return document


# ============================================
# VALIDATE CURRENT DOCUMENT VERSION
# ============================================


def require_editable_head(
    db: Session,
    document: Document,
    expected_id: uuid.UUID,
) -> DocumentVersion:

    if document.status != "active":
        raise ClinicalEntityConflict("Archived documents cannot be modified.")

    previous = latest_version(
        db,
        document.id,
    )

    if previous is None or previous.id != expected_id:
        raise ClinicalEntityConflict("Document version has changed. Reload and retry.")

    if previous.status != "draft":
        raise ClinicalEntityConflict("Only a draft can be replaced in Phase 17.")

    return previous


# ============================================
# CREATE NEW DOCUMENT VERSION
# ============================================


def create_version(
    db: Session,
    *,
    document_id: uuid.UUID,
    data: DocumentUpdate,
    actor_id: uuid.UUID,
    trace_id: str,
) -> Document:

    # Lock the logical document to prevent concurrent
    # requests from allocating the same version number.

    document = require_document(
        db,
        document_id,
        lock=True,
    )

    previous = require_editable_head(
        db,
        document,
        data.supersedes_id,
    )

    previous.status = "superseded"

    db.flush()

    version = DocumentVersion(
        document_id=document.id,
        version=previous.version + 1,
        supersedes_id=previous.id,
        created_by=actor_id,
        **data.model_dump(exclude={"supersedes_id"}),
    )

    db.add(version)

    document.title = data.title
    document.updated_by = actor_id
    document.updated_at = utc_now()

    db.flush()

    audit_version(
        db,
        previous,
        "supersede",
        actor_id,
        trace_id,
    )

    audit_version(
        db,
        version,
        "create_version",
        actor_id,
        trace_id,
    )

    return document


# ============================================
# ARCHIVE DOCUMENT
# ============================================


def archive_document(
    db: Session,
    *,
    document_id: uuid.UUID,
    expected_version_id: uuid.UUID,
    actor_id: uuid.UUID,
    trace_id: str,
) -> None:

    document = require_document(
        db,
        document_id,
        lock=True,
    )

    previous = require_editable_head(
        db,
        document,
        expected_version_id,
    )

    # Publication and revocation of reviewed
    # source documents belong to Phase 19.

    if any(
        item.status not in {"draft", "superseded"}
        for item in list_versions(db, document.id)
    ):
        raise ClinicalEntityConflict(
            "Reviewed document history cannot be archived here."
        )

    document.status = "archived"
    document.archived_at = utc_now()
    document.updated_at = document.archived_at
    document.updated_by = actor_id

    db.flush()

    record_audit_event(
        db,
        action="document.archive",
        resource_type="document",
        resource_id=document.id,
        resource_version=previous.version,
        actor_id=actor_id,
        decision="allowed",
        trace_id=trace_id,
    )
