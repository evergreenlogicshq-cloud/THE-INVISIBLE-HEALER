"""Phase 12 - Relationship persistence queries."""

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, aliased, selectinload

from app.models.admin.medical_concepts.clinical_entities import HealthIssue, Symptom
from app.models.admin.medical_concepts.concept import MedicalConcept
from app.models.admin.relationships import HealthIssueSymptom


def relationship_statement():
    """Base ORM query with linked entity metadata."""

    return select(HealthIssueSymptom).options(
        selectinload(HealthIssueSymptom.health_issue).selectinload(HealthIssue.concept),
        selectinload(HealthIssueSymptom.symptom).selectinload(Symptom.concept),
    )


def get_relationship(
    db: Session, relationship_id: uuid.UUID, *, lock: bool = False
) -> HealthIssueSymptom | None:
    statement = relationship_statement().where(HealthIssueSymptom.id == relationship_id)

    if lock:
        statement = statement.with_for_update().execution_options(
            populate_existing=True
        )

    return db.scalar(statement)


def find_duplicate(
    db: Session,
    *,
    health_issue_id: uuid.UUID,
    symptom_id: uuid.UUID,
    relationship_type: str,
    exclude_id: uuid.UUID | None = None,
) -> HealthIssueSymptom | None:
    statement = select(HealthIssueSymptom).where(
        HealthIssueSymptom.health_issue_id == health_issue_id,
        HealthIssueSymptom.symptom_id == symptom_id,
        HealthIssueSymptom.relationship_type == relationship_type,
    )

    if exclude_id is not None:
        statement = statement.where(HealthIssueSymptom.id != exclude_id)

    return db.scalar(statement)


def list_relationships(
    db: Session,
    *,
    page: int = 1,
    page_size: int = 20,
    query: str | None = None,
    relationship_status: str | None = None,
    health_issue_id: uuid.UUID | None = None,
    symptom_id: uuid.UUID | None = None,
) -> tuple[list[HealthIssueSymptom], int]:
    """List administrative records, including draft records."""

    health_concept = aliased(MedicalConcept)
    symptom_concept = aliased(MedicalConcept)

    statement = (
        relationship_statement()
        .join(
            health_concept,
            health_concept.id == HealthIssueSymptom.health_issue_id,
        )
        .join(
            symptom_concept,
            symptom_concept.id == HealthIssueSymptom.symptom_id,
        )
    )

    if relationship_status:
        statement = statement.where(HealthIssueSymptom.status == relationship_status)

    if health_issue_id is not None:
        statement = statement.where(
            HealthIssueSymptom.health_issue_id == health_issue_id
        )

    if symptom_id is not None:
        statement = statement.where(HealthIssueSymptom.symptom_id == symptom_id)

    if query and query.strip():
        term = query.strip()

        statement = statement.where(
            or_(
                health_concept.canonical_name.icontains(term, autoescape=True),
                symptom_concept.canonical_name.icontains(term, autoescape=True),
            )
        )

    total = (
        db.scalar(select(func.count()).select_from(statement.order_by(None).subquery()))
        or 0
    )

    statement = (
        statement.order_by(
            health_concept.canonical_name,
            symptom_concept.canonical_name,
            HealthIssueSymptom.id,
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )

    return list(db.scalars(statement).all()), total


def list_approved_relationships(
    db: Session,
    *,
    health_issue_id: uuid.UUID | None = None,
    symptom_id: uuid.UUID | None = None,
) -> list[HealthIssueSymptom]:
    """Return associations eligible for approved-data lookup.

    A relationship is excluded when either linked entity
    or either linked medical concept is not approved.

    This function does not authorize diagnosis or treatment.
    """

    health_concept = aliased(MedicalConcept)
    symptom_concept = aliased(MedicalConcept)

    statement = (
        relationship_statement()
        .join(
            HealthIssue,
            HealthIssue.concept_id == HealthIssueSymptom.health_issue_id,
        )
        .join(
            Symptom,
            Symptom.concept_id == HealthIssueSymptom.symptom_id,
        )
        .join(
            health_concept,
            health_concept.id == HealthIssue.concept_id,
        )
        .join(
            symptom_concept,
            symptom_concept.id == Symptom.concept_id,
        )
        .where(
            HealthIssueSymptom.status == "approved",
            HealthIssueSymptom.reviewed_by.is_not(None),
            HealthIssueSymptom.reviewed_at.is_not(None),
            HealthIssue.status == "approved",
            Symptom.status == "approved",
            health_concept.status == "approved",
            symptom_concept.status == "approved",
            health_concept.kind == "health_issue",
            symptom_concept.kind == "symptom",
        )
    )

    if health_issue_id is not None:
        statement = statement.where(
            HealthIssueSymptom.health_issue_id == health_issue_id
        )

    if symptom_id is not None:
        statement = statement.where(HealthIssueSymptom.symptom_id == symptom_id)

    statement = statement.order_by(
        health_concept.canonical_name,
        symptom_concept.canonical_name,
        HealthIssueSymptom.id,
    )

    return list(db.scalars(statement).all())
