"""Phase 13 - Health issue product relationship service."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.admin.medical_concepts.catalog_entities import Product
from app.models.admin.medical_concepts.clinical_entities import HealthIssue
from app.models.admin.medical_concepts.concept import MedicalConcept
from app.models.admin.relationships import HealthIssueProduct
from app.repositories.relationships import (
    find_duplicate_product_relationship,
    get_product_relationship,
)
from app.schemas.medical_concepts.clinical_entities.common import (
    LifecycleAction,
    LifecycleRequest,
)
from app.schemas.relationships.health_issue_product import (
    HealthIssueProductCreate,
    HealthIssueProductRead,
    HealthIssueProductUpdate,
)
from app.schemas.relationships.health_issue_symptom import RelationshipEntityOption
from app.services.admin.audit import record_audit_event
from app.services.admin.medical_concepts.clinical_entities.common import (
    ClinicalEntityConflict,
    ClinicalEntityNotFound,
    ClinicalEntityValidationError,
    get_locked_concept,
    validate_concept,
)


def validate_linked_entities(
    db: Session,
    *,
    health_issue_id: uuid.UUID,
    product_id: uuid.UUID,
    require_approved: bool = False,
) -> None:
    """Validate and lock both association endpoints."""

    if health_issue_id == product_id:
        raise ClinicalEntityValidationError(
            "A health issue can not be linked to itself"
        )

    concepts = {
        concept_id: get_locked_concept(db, concept_id)
        for concept_id in sorted((health_issue_id, product_id))
    }

    validate_concept(
        concepts[health_issue_id], "health_issue", require_approved=require_approved
    )
    validate_concept(concepts[product_id], "product", require_approved=require_approved)

    health_issue = db.scalar(
        select(HealthIssue)
        .where(HealthIssue.concept_id == health_issue_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    product = db.scalar(
        select(Product)
        .where(Product.concept_id == product_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )

    if health_issue is None:
        raise ClinicalEntityNotFound("Health Issue record was not found")

    if product is None:
        raise ClinicalEntityNotFound("Product record was not found")

    for entity in (health_issue, product):
        if entity.status == "retired":
            raise ClinicalEntityConflict("Retired entities cannot be linked")

        if require_approved and entity.status != "approved":
            raise ClinicalEntityConflict("Both linked entities must be approved")


def require_relationship(
    db: Session, relationship_id: uuid.UUID, *, lock: bool = False
) -> HealthIssueProduct:
    relationship = get_product_relationship(db, relationship_id, lock=lock)

    if relationship is None:
        raise ClinicalEntityNotFound("Health issue product relationship was not found")

    return relationship


def check_relationship_version(
    relationship: HealthIssueProduct, expected_version: int
) -> None:
    if relationship.version != expected_version:
        raise ClinicalEntityConflict(
            "This relationship is changed. Reload the record before continuing"
        )


def serialize_relationship(relationship: HealthIssueProduct) -> HealthIssueProductRead:
    """Serialize association and linked entity names."""

    return HealthIssueProductRead(
        id=relationship.id,
        health_issue_id=relationship.health_issue_id,
        health_issue_name=relationship.health_issue.concept.canonical_name,
        product_id=relationship.product_id,
        product_name=relationship.product.concept.canonical_name,
        relationship_type=relationship.relationship_type,
        direction=relationship.direction,
        intended_use=relationship.intended_use,
        region=relationship.region,
        formulation=relationship.formulation,
        applicability=relationship.applicability,
        limitations=relationship.limitations,
        source_reference=relationship.source_reference,
        evidence_notes=relationship.evidence_notes,
        status=relationship.status,
        version=relationship.version,
        created_by=relationship.created_by,
        updated_by=relationship.updated_by,
        reviewed_by=relationship.reviewed_by,
        review_notes=relationship.review_notes,
        created_at=relationship.created_at,
        updated_at=relationship.updated_at,
        reviewed_at=relationship.reviewed_at,
        retired_at=relationship.retired_at,
    )


# ============================================
# TRANSACTION AND AUDIT
# ============================================


def save_relationship(
    db: Session,
    *,
    relationship: HealthIssueProduct,
    action: str,
    actor_id: uuid.UUID,
    trace_id: str,
) -> HealthIssueProduct:
    """Commit relationship and audit event atomically."""

    db.flush()

    record_audit_event(
        db,
        action=f"health_issue_product.{action}",
        resource_type="health_issue_product",
        resource_id=relationship.id,
        resource_version=relationship.version,
        decision="allowed",
        actor_id=actor_id,
        trace_id=trace_id,
    )

    db.commit()
    db.refresh(relationship)

    return relationship


# ============================================
# CREATE RELATIONSHIP
# ============================================


def create_relationship(
    db: Session,
    *,
    data: HealthIssueProductCreate,
    actor_id: uuid.UUID,
    trace_id: str,
) -> HealthIssueProduct:
    """Create a new draft association."""

    try:
        validate_linked_entities(
            db,
            health_issue_id=data.health_issue_id,
            product_id=data.product_id,
        )

        duplicate = find_duplicate_product_relationship(
            db,
            health_issue_id=data.health_issue_id,
            product_id=data.product_id,
            relationship_type=data.relationship_type,
            region=data.region,
            formulation=data.formulation,
        )

        if duplicate is not None:
            raise ClinicalEntityConflict("This relationship already exists.")

        relationship = HealthIssueProduct(
            **data.model_dump(),
            direction="health_issue_to_product",
            status="draft",
            version=1,
            created_by=actor_id,
            updated_by=actor_id,
        )

        db.add(relationship)

        return save_relationship(
            db,
            relationship=relationship,
            action="create",
            actor_id=actor_id,
            trace_id=trace_id,
        )

    except IntegrityError as exc:
        db.rollback()

        raise ClinicalEntityConflict(
            "Relationship conflicts with existing data."
        ) from exc

    except Exception:
        db.rollback()
        raise


# ============================================
# UPDATE RELATIONSHIP
# ============================================


def update_relationship(
    db: Session,
    *,
    relationship_id: uuid.UUID,
    data: HealthIssueProductUpdate,
    actor_id: uuid.UUID,
    trace_id: str,
) -> HealthIssueProduct:
    """Update only draft association metadata."""

    try:
        existing = require_relationship(
            db,
            relationship_id,
        )

        validate_linked_entities(
            db,
            health_issue_id=existing.health_issue_id,
            product_id=existing.product_id,
        )

        relationship = require_relationship(
            db,
            relationship_id,
            lock=True,
        )

        check_relationship_version(
            relationship,
            data.version,
        )

        if relationship.status != "draft":
            raise ClinicalEntityConflict("Only draft relationships can be edited.")

        duplicate = find_duplicate_product_relationship(
            db,
            health_issue_id=relationship.health_issue_id,
            product_id=relationship.product_id,
            relationship_type=data.relationship_type,
            region=data.region,
            formulation=data.formulation,
            exclude_id=relationship.id,
        )

        if duplicate is not None:
            raise ClinicalEntityConflict("This relationship already exists.")

        for key, value in data.model_dump(exclude={"version"}).items():
            setattr(relationship, key, value)

        relationship.version += 1
        relationship.updated_by = actor_id
        relationship.updated_at = datetime.now(UTC)

        relationship.reviewed_by = None
        relationship.reviewed_at = None
        relationship.review_notes = None

        return save_relationship(
            db,
            relationship=relationship,
            action="update",
            actor_id=actor_id,
            trace_id=trace_id,
        )

    except IntegrityError as exc:
        db.rollback()

        raise ClinicalEntityConflict(
            "Relationship conflicts with existing data."
        ) from exc

    except Exception:
        db.rollback()
        raise


# ============================================
# REVIEW LIFECYCLE
# ============================================


def transition_relationship(
    db: Session,
    *,
    relationship_id: uuid.UUID,
    action: LifecycleAction,
    data: LifecycleRequest,
    actor_id: uuid.UUID,
    trace_id: str,
) -> HealthIssueProduct:
    """Apply a controlled relationship lifecycle transition."""

    try:
        existing = require_relationship(
            db,
            relationship_id,
        )

        if action in ("submit", "approve"):
            validate_linked_entities(
                db,
                health_issue_id=existing.health_issue_id,
                product_id=existing.product_id,
                require_approved=(action == "approve"),
            )

        relationship = require_relationship(
            db,
            relationship_id,
            lock=True,
        )

        check_relationship_version(
            relationship,
            data.version,
        )

        if relationship.status == "retired":
            raise ClinicalEntityConflict("Retired relationships cannot be modified.")

        now = datetime.now(UTC)

        if action == "submit":
            if relationship.status != "draft":
                raise ClinicalEntityConflict(
                    "Only draft relationships can be submitted."
                )

            if not relationship.applicability.strip():
                raise ClinicalEntityValidationError(
                    "Clinical applicability is required."
                )

            if not relationship.source_reference.strip():
                raise ClinicalEntityValidationError("An evidence source is required.")

            relationship.status = "in_review"
            relationship.reviewed_by = None
            relationship.reviewed_at = None
            relationship.review_notes = None

        elif action == "approve":
            if relationship.status != "in_review":
                raise ClinicalEntityConflict(
                    "Only relationships in review can be approved."
                )

            if not data.notes:
                raise ClinicalEntityValidationError("Approval requires review notes.")

            relationship.status = "approved"
            relationship.reviewed_by = actor_id
            relationship.reviewed_at = now
            relationship.review_notes = data.notes

        elif action == "reject":
            if relationship.status != "in_review":
                raise ClinicalEntityConflict(
                    "Only relationships in review can be rejected."
                )

            if not data.notes:
                raise ClinicalEntityValidationError("A rejection reason is required.")

            relationship.status = "draft"
            relationship.reviewed_by = actor_id
            relationship.reviewed_at = now
            relationship.review_notes = data.notes

        elif action == "retire":
            relationship.status = "retired"
            relationship.retired_at = now

        else:
            raise ClinicalEntityValidationError("Unsupported lifecycle action.")

        relationship.version += 1
        relationship.updated_by = actor_id
        relationship.updated_at = now

        return save_relationship(
            db,
            relationship=relationship,
            action=action,
            actor_id=actor_id,
            trace_id=trace_id,
        )

    except Exception:
        db.rollback()
        raise


# ============================================
# ADMIN AUTOCOMPLETE
# ============================================


def search_entity_options(
    db: Session,
    *,
    kind: str,
    query: str,
) -> list[RelationshipEntityOption]:
    """Find persisted health issues or products."""

    if kind == "health_issue":
        model = HealthIssue

    elif kind == "product":
        model = Product

    else:
        raise ClinicalEntityValidationError("Unsupported relationship entity kind.")

    statement = (
        select(
            MedicalConcept.id,
            MedicalConcept.canonical_name,
            MedicalConcept.namespace,
            model.status,
        )
        .join(
            model,
            model.concept_id == MedicalConcept.id,
        )
        .where(
            MedicalConcept.kind == kind,
            MedicalConcept.status != "retired",
            model.status != "retired",
            MedicalConcept.canonical_name.icontains(
                query.strip(),
                autoescape=True,
            ),
        )
        .order_by(
            MedicalConcept.canonical_name,
            MedicalConcept.id,
        )
        .limit(30)
    )

    return [
        RelationshipEntityOption(
            id=row.id,
            canonical_name=row.canonical_name,
            namespace=row.namespace,
            status=row.status,
        )
        for row in db.execute(statement).all()
    ]
