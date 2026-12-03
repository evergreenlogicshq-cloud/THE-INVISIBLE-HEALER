"""Phase 12 - Relationship persistence queries."""

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, aliased, selectinload

from app.models.admin.medical_concepts.catalog_entities import Product, Remedy
from app.models.admin.medical_concepts.clinical_entities import HealthIssue, Symptom
from app.models.admin.medical_concepts.concept import MedicalConcept
from app.models.admin.relationships import (
    HealthIssueProduct,
    HealthIssueRemedy,
    HealthIssueSymptom,
    SymptomProduct,
    SymptomRemedy,
)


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


# ============================================
# PHASE 13 - HEALTH ISSUE PRODUCT RELATIONSHIPS
# ============================================


def product_relationship_statement():
    """Base ORM query with linked health issue and product metadata."""

    return select(HealthIssueProduct).options(
        selectinload(HealthIssueProduct.health_issue).selectinload(HealthIssue.concept),
        selectinload(HealthIssueProduct.product).selectinload(Product.concept),
    )


def get_product_relationship(
    db: Session,
    relationship_id: uuid.UUID,
    *,
    lock: bool = False,
) -> HealthIssueProduct | None:
    statement = product_relationship_statement().where(
        HealthIssueProduct.id == relationship_id
    )

    if lock:
        statement = statement.with_for_update().execution_options(
            populate_existing=True
        )

    return db.scalar(statement)


def find_duplicate_product_relationship(
    db: Session,
    *,
    health_issue_id: uuid.UUID,
    product_id: uuid.UUID,
    relationship_type: str,
    region: str,
    formulation: str,
    exclude_id: uuid.UUID | None = None,
) -> HealthIssueProduct | None:
    statement = select(HealthIssueProduct).where(
        HealthIssueProduct.health_issue_id == health_issue_id,
        HealthIssueProduct.product_id == product_id,
        HealthIssueProduct.relationship_type == relationship_type,
        HealthIssueProduct.region == region,
        HealthIssueProduct.formulation == formulation,
    )

    if exclude_id is not None:
        statement = statement.where(HealthIssueProduct.id != exclude_id)

    return db.scalar(statement)


def list_product_relationships(
    db: Session,
    *,
    page: int = 1,
    page_size: int = 20,
    query: str | None = None,
    relationship_status: str | None = None,
    relationship_type: str | None = None,
    health_issue_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
) -> tuple[list[HealthIssueProduct], int]:
    """List administrative product relationships."""

    health_concept = aliased(MedicalConcept)
    product_concept = aliased(MedicalConcept)

    statement = (
        product_relationship_statement()
        .join(
            health_concept,
            health_concept.id == HealthIssueProduct.health_issue_id,
        )
        .join(
            product_concept,
            product_concept.id == HealthIssueProduct.product_id,
        )
    )

    if relationship_status:
        statement = statement.where(HealthIssueProduct.status == relationship_status)

    if relationship_type:
        statement = statement.where(
            HealthIssueProduct.relationship_type == relationship_type
        )

    if health_issue_id is not None:
        statement = statement.where(
            HealthIssueProduct.health_issue_id == health_issue_id
        )

    if product_id is not None:
        statement = statement.where(HealthIssueProduct.product_id == product_id)

    if query and query.strip():
        term = query.strip()

        statement = statement.where(
            or_(
                health_concept.canonical_name.icontains(term, autoescape=True),
                product_concept.canonical_name.icontains(term, autoescape=True),
            )
        )

    total = (
        db.scalar(select(func.count()).select_from(statement.order_by(None).subquery()))
        or 0
    )

    statement = (
        statement.order_by(
            health_concept.canonical_name,
            product_concept.canonical_name,
            HealthIssueProduct.id,
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )

    return list(db.scalars(statement).all()), total


def approved_product_relationship_statement():
    """Build the approved product relationship query."""

    health_concept = aliased(MedicalConcept)
    product_concept = aliased(MedicalConcept)

    return (
        product_relationship_statement()
        .join(
            HealthIssue,
            HealthIssue.concept_id == HealthIssueProduct.health_issue_id,
        )
        .join(
            Product,
            Product.concept_id == HealthIssueProduct.product_id,
        )
        .join(
            health_concept,
            health_concept.id == HealthIssue.concept_id,
        )
        .join(
            product_concept,
            product_concept.id == Product.concept_id,
        )
        .where(
            HealthIssueProduct.status == "approved",
            HealthIssueProduct.reviewed_by.is_not(None),
            HealthIssueProduct.reviewed_at.is_not(None),
            HealthIssue.status == "approved",
            Product.status == "approved",
            health_concept.status == "approved",
            product_concept.status == "approved",
            health_concept.kind == "health_issue",
            product_concept.kind == "product",
        )
        .order_by(
            health_concept.canonical_name,
            product_concept.canonical_name,
            HealthIssueProduct.id,
        )
    )


def list_approved_product_relationships(
    db: Session,
    *,
    health_issue_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
) -> list[HealthIssueProduct]:
    """Retrieve approved associations, including negative constraints.

    Returned records are reviewed knowledge, not recommendations.
    """

    statement = approved_product_relationship_statement()

    if health_issue_id is not None:
        statement = statement.where(
            HealthIssueProduct.health_issue_id == health_issue_id
        )

    if product_id is not None:
        statement = statement.where(HealthIssueProduct.product_id == product_id)

    return list(db.scalars(statement).all())


def list_product_negative_constraints(
    db: Session,
    *,
    health_issue_id: uuid.UUID,
    product_id: uuid.UUID | None = None,
) -> list[HealthIssueProduct]:
    """Retrieve reviewed restrictions for clinical safety checking.

    Do not filter restrictions by region or formulation prematurely.
    Unknown context must not be interpreted as a safe match.
    """

    statement = product_relationship_statement().where(
        HealthIssueProduct.health_issue_id == health_issue_id,
        HealthIssueProduct.status == "approved",
        HealthIssueProduct.reviewed_by.is_not(None),
        HealthIssueProduct.reviewed_at.is_not(None),
        HealthIssueProduct.relationship_type.in_(("conditional", "not_recommended")),
    )

    if product_id is not None:
        statement = statement.where(HealthIssueProduct.product_id == product_id)

    statement = statement.order_by(
        HealthIssueProduct.product_id,
        HealthIssueProduct.relationship_type,
        HealthIssueProduct.id,
    )

    return list(db.scalars(statement).all())


# Phase 14 - Health issue remedy relationships


def remedy_relationship_statement():
    """Load relationship endpoints and their medical concepts."""
    return select(HealthIssueRemedy).options(
        selectinload(HealthIssueRemedy.health_issue).selectinload(HealthIssue.concept),
        selectinload(HealthIssueRemedy.remedy).selectinload(Remedy.concept),
    )


def get_remedy_relationship(
    db: Session, relationship_id: uuid.UUID, *, lock: bool = False
) -> HealthIssueRemedy | None:
    statement = remedy_relationship_statement().where(
        HealthIssueRemedy.id == relationship_id
    )
    if lock:
        statement = statement.with_for_update().execution_options(
            populate_existing=True
        )
    return db.scalar(statement)


def find_duplicate_remedy_relationship(
    db: Session,
    *,
    health_issue_id: uuid.UUID,
    remedy_id: uuid.UUID,
    relationship_type: str,
    exclude_id: uuid.UUID | None = None,
) -> HealthIssueRemedy | None:
    statement = select(HealthIssueRemedy).where(
        HealthIssueRemedy.health_issue_id == health_issue_id,
        HealthIssueRemedy.remedy_id == remedy_id,
        HealthIssueRemedy.relationship_type == relationship_type,
    )
    if exclude_id is not None:
        statement = statement.where(HealthIssueRemedy.id != exclude_id)
    return db.scalar(statement)


def find_conflicting_remedy_relationships(
    db: Session,
    *,
    health_issue_id: uuid.UUID,
    remedy_id: uuid.UUID,
    relationship_type: str,
    exclude_id: uuid.UUID | None = None,
    approved_only: bool = False,
) -> list[HealthIssueRemedy]:
    """Find direct helps/avoid contradictions without interpreting context."""
    opposite = {"helps": "avoid", "avoid": "helps"}.get(relationship_type)
    if opposite is None:
        return []
    statement = select(HealthIssueRemedy).where(
        HealthIssueRemedy.health_issue_id == health_issue_id,
        HealthIssueRemedy.remedy_id == remedy_id,
        HealthIssueRemedy.relationship_type == opposite,
        HealthIssueRemedy.status == "approved"
        if approved_only
        else HealthIssueRemedy.status.in_(("draft", "in_review", "approved")),
    )
    if exclude_id is not None:
        statement = statement.where(HealthIssueRemedy.id != exclude_id)
    return list(db.scalars(statement.order_by(HealthIssueRemedy.id)).all())


def list_remedy_relationships(
    db: Session,
    *,
    page: int = 1,
    page_size: int = 20,
    query: str | None = None,
    relationship_status: str | None = None,
    relationship_type: str | None = None,
    health_issue_id: uuid.UUID | None = None,
    remedy_id: uuid.UUID | None = None,
) -> tuple[list[HealthIssueRemedy], int]:
    health_concept = aliased(MedicalConcept)
    remedy_concept = aliased(MedicalConcept)
    statement = (
        remedy_relationship_statement()
        .join(health_concept, health_concept.id == HealthIssueRemedy.health_issue_id)
        .join(remedy_concept, remedy_concept.id == HealthIssueRemedy.remedy_id)
    )
    if relationship_status:
        statement = statement.where(HealthIssueRemedy.status == relationship_status)
    if relationship_type:
        statement = statement.where(
            HealthIssueRemedy.relationship_type == relationship_type
        )
    if health_issue_id is not None:
        statement = statement.where(
            HealthIssueRemedy.health_issue_id == health_issue_id
        )
    if remedy_id is not None:
        statement = statement.where(HealthIssueRemedy.remedy_id == remedy_id)
    if query and query.strip():
        term = query.strip()
        statement = statement.where(
            or_(
                health_concept.canonical_name.icontains(term, autoescape=True),
                remedy_concept.canonical_name.icontains(term, autoescape=True),
            )
        )
    total = (
        db.scalar(select(func.count()).select_from(statement.order_by(None).subquery()))
        or 0
    )
    statement = (
        statement.order_by(
            health_concept.canonical_name,
            remedy_concept.canonical_name,
            HealthIssueRemedy.id,
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return list(db.scalars(statement).all()), total


def list_approved_remedy_relationships(
    db: Session,
    *,
    health_issue_id: uuid.UUID | None = None,
    remedy_id: uuid.UUID | None = None,
) -> list[HealthIssueRemedy]:
    """Return reviewed relationships only when both endpoints remain approved.

    These records are not treatment recommendations.
    """
    health_concept = aliased(MedicalConcept)
    remedy_concept = aliased(MedicalConcept)
    statement = (
        remedy_relationship_statement()
        .join(HealthIssue, HealthIssue.concept_id == HealthIssueRemedy.health_issue_id)
        .join(Remedy, Remedy.concept_id == HealthIssueRemedy.remedy_id)
        .join(health_concept, health_concept.id == HealthIssue.concept_id)
        .join(remedy_concept, remedy_concept.id == Remedy.concept_id)
        .where(
            HealthIssueRemedy.status == "approved",
            HealthIssueRemedy.reviewed_by.is_not(None),
            HealthIssueRemedy.reviewed_at.is_not(None),
            HealthIssue.status == "approved",
            Remedy.status == "approved",
            health_concept.status == "approved",
            remedy_concept.status == "approved",
            health_concept.kind == "health_issue",
            remedy_concept.kind == "remedy",
        )
    )
    if health_issue_id is not None:
        statement = statement.where(
            HealthIssueRemedy.health_issue_id == health_issue_id
        )
    if remedy_id is not None:
        statement = statement.where(HealthIssueRemedy.remedy_id == remedy_id)
    return list(
        db.scalars(
            statement.order_by(
                health_concept.canonical_name,
                remedy_concept.canonical_name,
                HealthIssueRemedy.id,
            )
        ).all()
    )


# ============================================
# PHASE 15 - SYMPTOM RELATIONSHIPS
# ============================================


def symptom_relationship_models(kind: str):
    """Resolve the association model and catalog endpoint."""

    if kind == "product":
        return SymptomProduct, Product, "product"

    if kind == "remedy":
        return SymptomRemedy, Remedy, "remedy"

    raise ValueError("Unsupported symptom relationship kind.")


def symptom_relationship_statement(kind: str):
    """Base query with linked symptom and catalog metadata."""

    model, target, attribute = symptom_relationship_models(kind)

    return select(model).options(
        selectinload(model.symptom).selectinload(Symptom.concept),
        selectinload(getattr(model, attribute)).selectinload(target.concept),
    )


# ============================================
# GET SINGLE RELATIONSHIP
# ============================================


def get_symptom_relationship(
    db: Session,
    *,
    kind: str,
    relationship_id: uuid.UUID,
    lock: bool = False,
) -> SymptomProduct | SymptomRemedy | None:
    model, _, _ = symptom_relationship_models(kind)

    statement = symptom_relationship_statement(kind).where(model.id == relationship_id)

    if lock:
        statement = statement.with_for_update().execution_options(
            populate_existing=True
        )

    return db.scalar(statement)


# ============================================
# DUPLICATE DETECTION
# ============================================


def find_duplicate_symptom_relationship(
    db: Session,
    *,
    kind: str,
    symptom_id: uuid.UUID,
    target_id: uuid.UUID,
    relationship_type: str,
    region: str | None = None,
    formulation: str | None = None,
    exclude_id: uuid.UUID | None = None,
):
    model, _, attribute = symptom_relationship_models(kind)

    statement = select(model).where(
        model.symptom_id == symptom_id,
        getattr(model, f"{attribute}_id") == target_id,
        model.relationship_type == relationship_type,
    )

    if kind == "product":
        statement = statement.where(
            model.region == region,
            model.formulation == formulation,
        )

    if exclude_id is not None:
        statement = statement.where(model.id != exclude_id)

    return db.scalar(statement)


# ============================================
# ADMINISTRATIVE RELATIONSHIP LIST
# ============================================


def list_symptom_relationships(
    db: Session,
    *,
    kind: str,
    page: int = 1,
    page_size: int = 20,
    query: str | None = None,
    relationship_status: str | None = None,
    relationship_type: str | None = None,
    symptom_id: uuid.UUID | None = None,
    target_id: uuid.UUID | None = None,
    published_only: bool = False,
):
    """Browse associations in either direction."""

    model, target, attribute = symptom_relationship_models(kind)

    symptom_concept = aliased(MedicalConcept)

    target_concept = aliased(MedicalConcept)

    statement = (
        symptom_relationship_statement(kind)
        .join(
            symptom_concept,
            symptom_concept.id == model.symptom_id,
        )
        .join(
            target_concept,
            target_concept.id == getattr(model, f"{attribute}_id"),
        )
    )

    if published_only:
        statement = (
            statement.join(Symptom, Symptom.concept_id == model.symptom_id)
            .join(target, target.concept_id == getattr(model, f"{attribute}_id"))
            .where(
                model.status == "approved",
                model.reviewed_by.is_not(None),
                model.reviewed_at.is_not(None),
                Symptom.status == "approved",
                target.status == "approved",
                symptom_concept.status == "approved",
                target_concept.status == "approved",
                symptom_concept.kind == "symptom",
                target_concept.kind == kind,
            )
        )

    if relationship_status:
        statement = statement.where(model.status == relationship_status)

    if relationship_type:
        statement = statement.where(model.relationship_type == relationship_type)

    if symptom_id is not None:
        statement = statement.where(model.symptom_id == symptom_id)

    if target_id is not None:
        statement = statement.where(getattr(model, f"{attribute}_id") == target_id)

    if query and query.strip():
        term = query.strip()

        statement = statement.where(
            or_(
                symptom_concept.canonical_name.icontains(
                    term,
                    autoescape=True,
                ),
                target_concept.canonical_name.icontains(
                    term,
                    autoescape=True,
                ),
            )
        )

    total = (
        db.scalar(select(func.count()).select_from(statement.order_by(None).subquery()))
        or 0
    )

    statement = (
        statement.order_by(
            symptom_concept.canonical_name,
            target_concept.canonical_name,
            model.id,
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )

    items = list(db.scalars(statement).all())

    return items, total


# ============================================
# APPROVED RELATIONSHIPS
# ============================================


def approved_symptom_relationship_statement(kind: str):
    """Exclude unapproved or retired associations and endpoints."""

    model, target, attribute = symptom_relationship_models(kind)

    symptom_concept = aliased(MedicalConcept)

    target_concept = aliased(MedicalConcept)

    return (
        symptom_relationship_statement(kind)
        .join(
            Symptom,
            Symptom.concept_id == model.symptom_id,
        )
        .join(
            target,
            target.concept_id == getattr(model, f"{attribute}_id"),
        )
        .join(
            symptom_concept,
            symptom_concept.id == Symptom.concept_id,
        )
        .join(
            target_concept,
            target_concept.id == target.concept_id,
        )
        .where(
            model.status == "approved",
            model.reviewed_by.is_not(None),
            model.reviewed_at.is_not(None),
            Symptom.status == "approved",
            target.status == "approved",
            symptom_concept.status == "approved",
            target_concept.status == "approved",
            symptom_concept.kind == "symptom",
            target_concept.kind == kind,
        )
        .order_by(
            symptom_concept.canonical_name,
            target_concept.canonical_name,
            model.id,
        )
    )


def list_approved_symptom_products(
    db: Session,
    *,
    symptom_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
) -> list[SymptomProduct]:
    """Return reviewed product links, not treatment recommendations."""

    statement = approved_symptom_relationship_statement("product")

    if symptom_id is not None:
        statement = statement.where(SymptomProduct.symptom_id == symptom_id)

    if product_id is not None:
        statement = statement.where(SymptomProduct.product_id == product_id)

    return list(db.scalars(statement).all())


def list_approved_symptom_remedies(
    db: Session,
    *,
    symptom_id: uuid.UUID | None = None,
    remedy_id: uuid.UUID | None = None,
) -> list[SymptomRemedy]:
    """Return reviewed remedy links, not treatment recommendations."""

    statement = approved_symptom_relationship_statement("remedy")

    if symptom_id is not None:
        statement = statement.where(SymptomRemedy.symptom_id == symptom_id)

    if remedy_id is not None:
        statement = statement.where(SymptomRemedy.remedy_id == remedy_id)

    return list(db.scalars(statement).all())


# ============================================
# NEGATIVE PRODUCT CONSTRAINTS
# ============================================


def list_symptom_product_negative_constraints(
    db: Session,
    *,
    symptom_id: uuid.UUID,
    product_id: uuid.UUID | None = None,
) -> list[SymptomProduct]:
    """Retrieve reviewed product restrictions for safety checking."""

    statement = symptom_relationship_statement("product").where(
        SymptomProduct.symptom_id == symptom_id,
        SymptomProduct.status == "approved",
        SymptomProduct.reviewed_by.is_not(None),
        SymptomProduct.reviewed_at.is_not(None),
        SymptomProduct.relationship_type.in_(("conditional", "not_recommended")),
    )

    if product_id is not None:
        statement = statement.where(SymptomProduct.product_id == product_id)

    return list(db.scalars(statement).all())


# ============================================
# CONFLICT DETECTION
# ============================================


def find_conflicting_symptom_relationships(
    db: Session,
    *,
    kind: str,
    relationship,
    approved_only: bool = False,
):
    """Find potentially contradictory clinical assertions."""

    model, _, attribute = symptom_relationship_models(kind)

    target_id = getattr(
        relationship,
        f"{attribute}_id",
    )

    if kind == "product":
        positive_type = "intended_use"
        negative_type = "not_recommended"

    else:
        positive_type = "helps"
        negative_type = "avoid"

    if relationship.relationship_type == positive_type:
        opposing_types = (negative_type,)

    elif relationship.relationship_type == negative_type:
        opposing_types = (positive_type,)

    else:
        return []

    statement = select(model).where(
        model.id != relationship.id,
        model.symptom_id == relationship.symptom_id,
        getattr(model, f"{attribute}_id") == target_id,
        model.relationship_type.in_(opposing_types),
        model.status != "retired",
    )

    if approved_only:
        statement = statement.where(model.status == "approved")

    return list(db.scalars(statement).all())
