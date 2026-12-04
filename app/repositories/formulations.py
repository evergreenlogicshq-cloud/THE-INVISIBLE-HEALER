"""Phase 16 - Product formulation repository."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.admin.medical_concepts.catalog_entities.formulations import (
    FormulationVersion,
    ProductIngredient,
)
from app.models.admin.medical_concepts.catalog_entities.ingredient import Ingredient
from app.models.admin.medical_concepts.catalog_entities.product import Product
from app.models.admin.medical_concepts.concept import MedicalConcept


def get_product(
    db: Session, product_id: uuid.UUID, *, lock: bool = False
) -> Product | None:
    """Retrieve a product by its existing concept identifier."""

    statement = select(Product).where(Product.concept_id == product_id)

    if lock:
        statement = statement.with_for_update()

    return db.scalar(statement)


def get_formulation(
    db: Session,
    *,
    product_id: uuid.UUID,
    formulation_id: uuid.UUID,
    lock: bool = False,
) -> FormulationVersion | None:
    """Retrieve a formulation belonging to the specified product."""

    statement = (
        select(FormulationVersion)
        .where(
            FormulationVersion.id == formulation_id,
            FormulationVersion.product_id == product_id,
        )
        .options(
            selectinload(FormulationVersion.ingredients)
            .selectinload(ProductIngredient.ingredient)
            .selectinload(Ingredient.concept)
        )
    )

    if lock:
        statement = statement.with_for_update()

    return db.scalar(statement)


def list_formulations(db: Session, product_id: uuid.UUID) -> list[FormulationVersion]:
    """Return product formulation history."""

    statement = (
        select(FormulationVersion)
        .where(FormulationVersion.product_id == product_id)
        .options(
            selectinload(FormulationVersion.ingredients)
            .selectinload(ProductIngredient.ingredient)
            .selectinload(Ingredient.concept)
        )
        .order_by(FormulationVersion.version.desc())
    )

    return list(db.scalars(statement).all())


def next_formulation_version(db: Session, product_id: uuid.UUID) -> int:
    """Calculate the next formulation version number.

    The calling service must lock the product before
    allocating a new version.
    """

    statement = select(func.max(FormulationVersion.version)).where(
        FormulationVersion.product_id == product_id
    )

    current_version = db.scalar(statement)

    return (current_version or 0) + 1


def latest_formulation(db: Session, product_id: uuid.UUID) -> FormulationVersion | None:
    """Retrieve the latest formulation regardless of status."""

    statement = (
        select(FormulationVersion)
        .where(FormulationVersion.product_id == product_id)
        .order_by(FormulationVersion.version.desc())
        .limit(1)
    )

    return db.scalar(statement)


def search_ingredients(
    db: Session,
    query: str = "",
    *,
    limit: int = 50,
) -> list[Ingredient]:
    """Find active ingredient catalog records."""

    statement = (
        select(Ingredient)
        .join(
            MedicalConcept,
            Ingredient.concept_id == MedicalConcept.id,
        )
        .where(
            Ingredient.status != "retired",
            MedicalConcept.status != "retired",
        )
        .options(selectinload(Ingredient.concept))
    )

    if query.strip():
        statement = statement.where(
            MedicalConcept.canonical_name.icontains(
                query.strip(),
                autoescape=True,
            )
        )

    statement = statement.order_by(MedicalConcept.canonical_name).limit(
        min(max(limit, 1), 100)
    )

    return list(db.scalars(statement).all())


def get_ingredients_by_ids(
    db: Session, ingredient_ids: list[uuid.UUID]
) -> list[Ingredient]:
    """Retrieve ingredient identities for formulation validation."""

    if not ingredient_ids:
        return []

    statement = (
        select(Ingredient)
        .where(Ingredient.concept_id.in_(ingredient_ids))
        .options(selectinload(Ingredient.concept))
    )

    return list(db.scalars(statement).all())


def get_approved_formulation(
    db: Session,
    *,
    product_id: uuid.UUID,
    formulation_version_id: uuid.UUID,
) -> FormulationVersion | None:
    """Retrieve only the requested approved formulation.

    Never substitute another formulation version.

    A missing result must be treated as unavailable
    formulation information, not as a successful safety check.
    """

    formulation = get_formulation(
        db,
        product_id=product_id,
        formulation_id=formulation_version_id,
    )

    if formulation is None:
        return None

    if formulation.status != "approved":
        return None

    product = formulation.product

    if product.status != "approved" or product.concept.status != "approved":
        return None

    if not formulation.ingredients:
        return None

    for item in formulation.ingredients:
        if (
            item.ingredient.status != "approved"
            or item.ingredient.concept.status != "approved"
        ):
            return None

    return formulation
