"""Phase 15 - shared, reviewed symptom association operations.

These records do not authorize treatment or bypass interaction checks.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.admin.medical_concepts.catalog_entities import Product, Remedy
from app.models.admin.medical_concepts.clinical_entities import Symptom
from app.models.admin.medical_concepts.concept import MedicalConcept
from app.repositories.relationships import (
    find_conflicting_symptom_relationships,
    find_duplicate_symptom_relationship,
    get_symptom_relationship,
    symptom_relationship_models,
)
from app.schemas.medical_concepts.clinical_entities.common import (
    LifecycleAction,
    LifecycleRequest,
)
from app.schemas.relationships.health_issue_symptom import RelationshipEntityOption
from app.schemas.relationships.symptom_product import (
    SymptomProductCreate,
    SymptomProductRead,
    SymptomProductUpdate,
)
from app.schemas.relationships.symptom_remedy import (
    SymptomRemedyCreate,
    SymptomRemedyRead,
    SymptomRemedyUpdate,
)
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
    kind: str,
    symptom_id: uuid.UUID,
    target_id: uuid.UUID,
    require_approved: bool = False,
) -> None:
    """Lock endpoint concepts in deterministic order before validating them."""
    _, target_model, _ = symptom_relationship_models(kind)
    if symptom_id == target_id:
        raise ClinicalEntityValidationError("A symptom cannot be linked to itself.")
    concepts = {
        ident: get_locked_concept(db, ident)
        for ident in sorted((symptom_id, target_id))
    }
    validate_concept(concepts[symptom_id], "symptom", require_approved=require_approved)
    validate_concept(concepts[target_id], kind, require_approved=require_approved)
    symptom = db.scalar(
        select(Symptom)
        .where(Symptom.concept_id == symptom_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    target = db.scalar(
        select(target_model)
        .where(target_model.concept_id == target_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if symptom is None or target is None:
        raise ClinicalEntityNotFound(
            "A linked symptom or catalog record was not found."
        )
    for entity in (symptom, target):
        if entity.status == "retired":
            raise ClinicalEntityConflict("Retired entities cannot be linked.")
        if require_approved and entity.status != "approved":
            raise ClinicalEntityConflict("Both linked entities must be approved.")


def require_relationship(
    db: Session, relationship_id: uuid.UUID, *, kind: str, lock: bool = False
):
    relationship = get_symptom_relationship(
        db, kind=kind, relationship_id=relationship_id, lock=lock
    )
    if relationship is None:
        raise ClinicalEntityNotFound("Symptom relationship was not found.")
    return relationship


def check_relationship_version(relationship, expected_version: int) -> None:
    if relationship.version != expected_version:
        raise ClinicalEntityConflict(
            "This relationship has changed. Reload the record before continuing."
        )


def serialize_relationship(relationship, *, kind: str):
    model, _, attribute = symptom_relationship_models(kind)
    payload = {
        column.name: getattr(relationship, column.name)
        for column in model.__table__.columns
    }
    payload["symptom_name"] = relationship.symptom.concept.canonical_name
    payload[f"{kind}_name"] = getattr(relationship, attribute).concept.canonical_name
    return (
        SymptomProductRead if kind == "product" else SymptomRemedyRead
    ).model_validate(payload)


def save_relationship(
    db: Session,
    *,
    kind: str,
    relationship,
    action: str,
    actor_id: uuid.UUID,
    trace_id: str,
):
    db.flush()
    resource = f"symptom_{kind}"
    record_audit_event(
        db,
        action=f"{resource}.{action}",
        resource_type=resource,
        resource_id=relationship.id,
        resource_version=relationship.version,
        decision="allowed",
        actor_id=actor_id,
        trace_id=trace_id,
    )
    db.commit()
    db.refresh(relationship)
    return relationship


def create_relationship(
    db: Session, *, kind: str, data, actor_id: uuid.UUID, trace_id: str
):
    model, _, attribute = symptom_relationship_models(kind)
    schema = SymptomProductCreate if kind == "product" else SymptomRemedyCreate
    if not isinstance(data, schema):
        raise ClinicalEntityValidationError("Invalid relationship payload.")
    try:
        target_id = getattr(data, f"{attribute}_id")
        validate_linked_entities(
            db, kind=kind, symptom_id=data.symptom_id, target_id=target_id
        )
        duplicate = find_duplicate_symptom_relationship(
            db,
            kind=kind,
            symptom_id=data.symptom_id,
            target_id=target_id,
            relationship_type=data.relationship_type,
            region=getattr(data, "region", None),
            formulation=getattr(data, "formulation", None),
        )
        if duplicate is not None:
            raise ClinicalEntityConflict("This relationship already exists.")
        relationship = model(
            **data.model_dump(),
            direction=f"symptom_to_{kind}",
            status="draft",
            version=1,
            created_by=actor_id,
            updated_by=actor_id,
        )
        db.add(relationship)
        return save_relationship(
            db,
            kind=kind,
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


def update_relationship(
    db: Session,
    *,
    kind: str,
    relationship_id: uuid.UUID,
    data,
    actor_id: uuid.UUID,
    trace_id: str,
):
    schema = SymptomProductUpdate if kind == "product" else SymptomRemedyUpdate
    if not isinstance(data, schema):
        raise ClinicalEntityValidationError("Invalid relationship payload.")
    try:
        existing = require_relationship(db, kind=kind, relationship_id=relationship_id)
        validate_linked_entities(
            db,
            kind=kind,
            symptom_id=existing.symptom_id,
            target_id=getattr(existing, f"{kind}_id"),
        )
        relationship = require_relationship(
            db, kind=kind, relationship_id=relationship_id, lock=True
        )
        check_relationship_version(relationship, data.version)
        if relationship.status != "draft":
            raise ClinicalEntityConflict("Only draft relationships can be edited.")
        duplicate = find_duplicate_symptom_relationship(
            db,
            kind=kind,
            symptom_id=relationship.symptom_id,
            target_id=getattr(relationship, f"{kind}_id"),
            relationship_type=data.relationship_type,
            region=getattr(data, "region", None),
            formulation=getattr(data, "formulation", None),
            exclude_id=relationship.id,
        )
        if duplicate is not None:
            raise ClinicalEntityConflict("This relationship already exists.")
        for key, value in data.model_dump(exclude={"version"}).items():
            setattr(relationship, key, value)
        relationship.version += 1
        relationship.updated_by = actor_id
        relationship.updated_at = datetime.now(UTC)
        relationship.reviewed_by = relationship.reviewed_at = (
            relationship.review_notes
        ) = None
        return save_relationship(
            db,
            kind=kind,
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


def validate_review_conflicts(db: Session, relationship, *, kind: str) -> None:
    """Block opposing approved claims, irrespective of free-text context."""
    if find_conflicting_symptom_relationships(
        db, kind=kind, relationship=relationship, approved_only=True
    ):
        raise ClinicalEntityConflict(
            "Conflicting approved relationship found. Resolve the contradiction before approval."
        )


def transition_relationship(
    db: Session,
    *,
    kind: str,
    relationship_id: uuid.UUID,
    action: LifecycleAction,
    data: LifecycleRequest,
    actor_id: uuid.UUID,
    trace_id: str,
):
    try:
        existing = require_relationship(db, kind=kind, relationship_id=relationship_id)
        if action in ("submit", "approve"):
            validate_linked_entities(
                db,
                kind=kind,
                symptom_id=existing.symptom_id,
                target_id=getattr(existing, f"{kind}_id"),
                require_approved=action == "approve",
            )
        relationship = require_relationship(
            db, kind=kind, relationship_id=relationship_id, lock=True
        )
        check_relationship_version(relationship, data.version)
        if relationship.status == "retired":
            raise ClinicalEntityConflict("Retired relationships cannot be modified.")
        now = datetime.now(UTC)
        if action == "submit":
            if relationship.status != "draft":
                raise ClinicalEntityConflict(
                    "Only draft relationships can be submitted."
                )
            if (
                not relationship.applicability.strip()
                or not relationship.source_reference.strip()
            ):
                raise ClinicalEntityValidationError(
                    "Applicability and an evidence source are required."
                )
            relationship.status = "in_review"
            relationship.reviewed_by = relationship.reviewed_at = (
                relationship.review_notes
            ) = None
        elif action == "approve":
            if relationship.status != "in_review":
                raise ClinicalEntityConflict(
                    "Only relationships in review can be approved."
                )
            if not data.notes:
                raise ClinicalEntityValidationError("Approval requires review notes.")
            validate_review_conflicts(db, relationship, kind=kind)
            relationship.status = "approved"
            (
                relationship.reviewed_by,
                relationship.reviewed_at,
                relationship.review_notes,
            ) = actor_id, now, data.notes
        elif action == "reject":
            if relationship.status != "in_review":
                raise ClinicalEntityConflict(
                    "Only relationships in review can be rejected."
                )
            if not data.notes:
                raise ClinicalEntityValidationError("A rejection reason is required.")
            relationship.status = "draft"
            (
                relationship.reviewed_by,
                relationship.reviewed_at,
                relationship.review_notes,
            ) = actor_id, now, data.notes
        elif action == "retire":
            relationship.status = "retired"
            relationship.retired_at = now
        else:
            raise ClinicalEntityValidationError("Unsupported lifecycle action.")
        relationship.version += 1
        relationship.updated_by, relationship.updated_at = actor_id, now
        return save_relationship(
            db,
            kind=kind,
            relationship=relationship,
            action=action,
            actor_id=actor_id,
            trace_id=trace_id,
        )
    except Exception:
        db.rollback()
        raise


def search_entity_options(
    db: Session, *, kind: str, query: str
) -> list[RelationshipEntityOption]:
    model = {"symptom": Symptom, "product": Product, "remedy": Remedy}.get(kind)
    if model is None:
        raise ClinicalEntityValidationError("Unsupported relationship entity kind.")
    if not query.strip():
        return []
    statement = (
        select(
            MedicalConcept.id,
            MedicalConcept.canonical_name,
            MedicalConcept.namespace,
            model.status,
        )
        .join(model, model.concept_id == MedicalConcept.id)
        .where(
            MedicalConcept.kind == kind,
            MedicalConcept.status != "retired",
            model.status != "retired",
            MedicalConcept.canonical_name.icontains(query.strip(), autoescape=True),
        )
        .order_by(MedicalConcept.canonical_name, MedicalConcept.id)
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
