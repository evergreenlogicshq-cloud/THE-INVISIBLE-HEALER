"""Phase 16 - Product formulation business logic."""

import uuid

from sqlalchemy.orm import Session

from app.models.admin.medical_concepts.catalog_entities.formulations import (
    FormulationVersion,
    ProductIngredient,
)
from app.models.admin.medical_concepts.clinical_entities.base import utc_now
from app.repositories.formulations import (
    get_formulation,
    get_ingredients_by_ids,
    get_product,
    latest_formulation,
    next_formulation_version,
)
from app.schemas.medical_concepts.catalog_entities.formulations import (
    FormulationAction,
    FormulationCreate,
    FormulationLifecycleRequest,
    FormulationRead,
    FormulationUpdate,
    ProductIngredientRead,
    ProductIngredientWrite,
)
from app.services.admin.audit import record_audit_event
from app.services.admin.medical_concepts.clinical_entities.common import (
    ClinicalEntityConflict,
    ClinicalEntityNotFound,
    ClinicalEntityValidationError,
)


def require_product(
    db: Session,
    product_id: uuid.UUID,
    *,
    lock: bool = False,
):
    """Require an existing product."""

    product = get_product(db, product_id, lock=lock)

    if product is None:
        raise ClinicalEntityNotFound("Product was not found.")

    return product


def require_formulation(
    db: Session,
    *,
    product_id: uuid.UUID,
    formulation_id: uuid.UUID,
    lock: bool = False,
) -> FormulationVersion:
    """Require a formulation within the specified product."""

    formulation = get_formulation(
        db,
        product_id=product_id,
        formulation_id=formulation_id,
        lock=lock,
    )

    if formulation is None:
        raise ClinicalEntityNotFound("Formulation version was not found.")

    return formulation


def validate_ingredients(
    db: Session,
    ingredients: list[ProductIngredientWrite],
    *,
    approved_only: bool = False,
) -> None:
    """Validate ingredient catalog identities."""

    ingredient_ids = [item.ingredient_id for item in ingredients]

    if len(ingredient_ids) != len(set(ingredient_ids)):
        raise ClinicalEntityValidationError("Duplicate ingredients are not permitted.")

    records = get_ingredients_by_ids(db, ingredient_ids)

    if len(records) != len(ingredient_ids):
        raise ClinicalEntityValidationError(
            "One or more ingredient records do not exist."
        )

    for ingredient in records:
        if ingredient.status == "retired" or ingredient.concept.status == "retired":
            raise ClinicalEntityValidationError("Retired ingredients cannot be used.")

        if approved_only and (
            ingredient.status != "approved" or ingredient.concept.status != "approved"
        ):
            raise ClinicalEntityValidationError(
                "All ingredients must be approved before formulation approval."
            )


def validate_product_status(product) -> None:
    """Prevent modifications to retired product formulations."""

    if product.status == "retired" or product.concept.status == "retired":
        raise ClinicalEntityValidationError(
            "Retired products cannot receive formulation changes."
        )


def check_revision(
    formulation: FormulationVersion,
    revision: int,
) -> None:
    """Prevent stale concurrent updates."""

    if formulation.revision != revision:
        raise ClinicalEntityConflict(
            "The formulation has changed. Reload the page before continuing."
        )


def replace_ingredients(
    db: Session,
    formulation: FormulationVersion,
    ingredients: list[ProductIngredientWrite],
) -> None:
    """Replace ingredients in an editable draft only."""

    if formulation.status != "draft":
        raise ClinicalEntityConflict("Only draft formulations can be modified.")

    formulation.ingredients.clear()

    # Delete previous draft rows before inserting replacements.
    # This avoids conflicts with the version/ingredient uniqueness rule.
    db.flush()

    for item in ingredients:
        formulation.ingredients.append(
            ProductIngredient(
                **item.model_dump(),
            )
        )


def audit_formulation(
    db: Session,
    *,
    formulation: FormulationVersion,
    action: str,
    actor_id: uuid.UUID,
    trace_id: str,
) -> None:
    """Record the formulation operation transactionally."""

    record_audit_event(
        db,
        action=f"formulation.{action}",
        resource_type="formulation_version",
        resource_id=formulation.id,
        resource_version=formulation.version,
        actor_id=actor_id,
        decision="allowed",
        trace_id=trace_id,
    )


def create_formulation(
    db: Session,
    *,
    product_id: uuid.UUID,
    data: FormulationCreate,
    actor_id: uuid.UUID,
    trace_id: str,
) -> FormulationVersion:
    """Create an independently versioned formulation draft."""

    product = require_product(db, product_id, lock=True)
    validate_product_status(product)
    previous = latest_formulation(db, product_id)

    if previous is not None:
        if previous.status != "approved":
            raise ClinicalEntityConflict(
                "Complete the existing formulation draft "
                "before creating another version."
            )

        if data.supersedes_id != previous.id:
            raise ClinicalEntityConflict(
                "A new formulation must supersede the latest approved formulation."
            )

    elif data.supersedes_id is not None:
        raise ClinicalEntityValidationError(
            "The first formulation cannot supersede another version."
        )

    validate_ingredients(db, data.ingredients)

    formulation = FormulationVersion(
        product_id=product_id,
        version=next_formulation_version(db, product_id),
        revision=1,
        supersedes_id=data.supersedes_id,
        serving_amount=data.serving_amount,
        serving_unit=data.serving_unit,
        serving_basis=data.serving_basis,
        source_reference=data.source_reference,
        notes=data.notes,
        status="draft",
        created_by=actor_id,
        updated_by=actor_id,
    )

    db.add(formulation)
    db.flush()
    replace_ingredients(db, formulation, data.ingredients)
    db.flush()

    audit_formulation(
        db,
        formulation=formulation,
        action="create",
        actor_id=actor_id,
        trace_id=trace_id,
    )

    return formulation


def update_formulation(
    db: Session,
    *,
    product_id: uuid.UUID,
    formulation_id: uuid.UUID,
    data: FormulationUpdate,
    actor_id: uuid.UUID,
    trace_id: str,
) -> FormulationVersion:
    """Update a formulation draft without changing its version."""

    product = require_product(db, product_id, lock=True)
    validate_product_status(product)
    formulation = require_formulation(
        db,
        product_id=product_id,
        formulation_id=formulation_id,
        lock=True,
    )

    check_revision(formulation, data.revision)

    if formulation.status != "draft":
        raise ClinicalEntityConflict(
            "Approved or submitted formulations cannot be edited."
        )

    validate_ingredients(db, data.ingredients)
    formulation.serving_amount = data.serving_amount
    formulation.serving_unit = data.serving_unit
    formulation.serving_basis = data.serving_basis
    formulation.source_reference = data.source_reference
    formulation.notes = data.notes
    replace_ingredients(db, formulation, data.ingredients)
    formulation.revision += 1
    formulation.updated_by = actor_id
    formulation.updated_at = utc_now()

    db.flush()

    audit_formulation(
        db,
        formulation=formulation,
        action="update",
        actor_id=actor_id,
        trace_id=trace_id,
    )

    return formulation


def validate_approval_requirements(
    db: Session,
    formulation: FormulationVersion,
) -> None:
    """Validate the minimum formulation review requirements."""

    if not formulation.ingredients:
        raise ClinicalEntityValidationError(
            "A formulation must contain at least one ingredient."
        )

    if not formulation.source_reference.strip():
        raise ClinicalEntityValidationError("A source reference is required.")

    ingredient_data = [
        ProductIngredientWrite(
            ingredient_id=item.ingredient_id,
            amount=item.amount,
            unit=item.unit,
            ingredient_role=item.ingredient_role,
            preparation=item.preparation,
            notes=item.notes,
        )
        for item in formulation.ingredients
    ]

    validate_ingredients(db, ingredient_data, approved_only=True)


def transition_formulation(
    db: Session,
    *,
    product_id: uuid.UUID,
    formulation_id: uuid.UUID,
    action: FormulationAction,
    data: FormulationLifecycleRequest,
    actor_id: uuid.UUID,
    trace_id: str,
) -> FormulationVersion:
    """Apply a controlled formulation lifecycle transition."""

    product = require_product(db, product_id, lock=True)
    validate_product_status(product)
    formulation = require_formulation(
        db,
        product_id=product_id,
        formulation_id=formulation_id,
        lock=True,
    )

    check_revision(formulation, data.revision)

    if action == "submit":
        if formulation.status != "draft":
            raise ClinicalEntityConflict("Only draft formulations can be submitted.")

        validate_approval_requirements(db, formulation)
        formulation.status = "in_review"

    elif action == "approve":
        if formulation.status != "in_review":
            raise ClinicalEntityConflict("Only submitted formulations can be approved.")

        if product.status != "approved" or product.concept.status != "approved":
            raise ClinicalEntityValidationError("The product must be approved first.")

        validate_approval_requirements(db, formulation)
        formulation.status = "approved"
        formulation.reviewed_by = actor_id
        formulation.reviewed_at = utc_now()
        formulation.review_notes = data.notes

    elif action == "reject":
        if formulation.status != "in_review":
            raise ClinicalEntityConflict("Only submitted formulations can be rejected.")

        if not data.notes:
            raise ClinicalEntityValidationError("Rejection requires review notes.")

        formulation.status = "draft"
        formulation.review_notes = data.notes
        formulation.reviewed_by = actor_id
        formulation.reviewed_at = utc_now()

    else:
        raise ClinicalEntityValidationError("Unsupported formulation action.")

    formulation.revision += 1
    formulation.updated_by = actor_id
    formulation.updated_at = utc_now()

    db.flush()

    audit_formulation(
        db,
        formulation=formulation,
        action=action,
        actor_id=actor_id,
        trace_id=trace_id,
    )

    return formulation


def delete_draft_formulation(
    db: Session,
    *,
    product_id: uuid.UUID,
    formulation_id: uuid.UUID,
    revision: int,
    actor_id: uuid.UUID,
    trace_id: str,
) -> None:
    """Delete an unreviewed draft.

    Approved formulations and reviewed records
    remain in the formulation history.
    """

    product = require_product(db, product_id, lock=True)
    validate_product_status(product)
    formulation = require_formulation(
        db,
        product_id=product_id,
        formulation_id=formulation_id,
        lock=True,
    )

    check_revision(formulation, revision)

    if formulation.status != "draft" or formulation.reviewed_by is not None:
        raise ClinicalEntityConflict("Only unreviewed drafts can be deleted.")

    audit_formulation(
        db,
        formulation=formulation,
        action="delete_draft",
        actor_id=actor_id,
        trace_id=trace_id,
    )

    db.delete(formulation)
    db.flush()


def serialize_formulation(formulation: FormulationVersion) -> FormulationRead:
    """Serialize a formulation with its ingredient identities."""

    return FormulationRead(
        id=formulation.id,
        product_id=formulation.product_id,
        version=formulation.version,
        revision=formulation.revision,
        supersedes_id=formulation.supersedes_id,
        serving_amount=formulation.serving_amount,
        serving_unit=formulation.serving_unit,
        serving_basis=formulation.serving_basis,
        source_reference=formulation.source_reference,
        notes=formulation.notes,
        status=formulation.status,
        created_by=formulation.created_by,
        updated_by=formulation.updated_by,
        reviewed_by=formulation.reviewed_by,
        review_notes=formulation.review_notes,
        created_at=formulation.created_at,
        updated_at=formulation.updated_at,
        reviewed_at=formulation.reviewed_at,
        ingredients=[
            ProductIngredientRead(
                id=item.id,
                formulation_version_id=item.formulation_version_id,
                ingredient_id=item.ingredient_id,
                ingredient_name=item.ingredient.concept.canonical_name,
                amount=item.amount,
                unit=item.unit,
                ingredient_role=item.ingredient_role,
                preparation=item.preparation,
                notes=item.notes,
                created_at=item.created_at,
            )
            for item in formulation.ingredients
        ],
    )
