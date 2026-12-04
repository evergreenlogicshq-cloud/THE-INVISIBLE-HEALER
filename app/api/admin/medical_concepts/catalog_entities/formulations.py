"""Phase 16 - Protected product formulation endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Query, Request, Response
from fastapi.responses import HTMLResponse

from app.api.admin.dashboard import templates
from app.api.admin.medical_concepts.clinical_entities.common import (
    service_error,
)
from app.api.admin.medical_concepts.concepts import require_csrf
from app.api.dependencies import DatabaseSessionDependency
from app.core.permissions import DoctorAdminDependency
from app.repositories.formulations import (
    list_formulations,
    search_ingredients,
)
from app.schemas.medical_concepts.catalog_entities.formulations import (
    FormulationAction,
    FormulationCreate,
    FormulationLifecycleRequest,
    FormulationRead,
    FormulationUpdate,
    IngredientOption,
)
from app.services.admin.auth import session_csrf_token
from app.services.admin.medical_concepts.catalog_entities.formulations import (
    create_formulation,
    delete_draft_formulation,
    require_formulation,
    require_product,
    serialize_formulation,
    transition_formulation,
    update_formulation,
)
from app.services.admin.medical_concepts.clinical_entities.common import (
    ClinicalEntityError,
)

router = APIRouter(
    tags=["Product Formulations"],
)

PAGE_PATH = "/admin/products/{product_id}/ingredients"

API_PATH = "/api/admin/products/{product_id}/ingredients"


# ============================================
# ADMIN HTML PAGE
# ============================================


@router.get(
    PAGE_PATH,
    response_class=HTMLResponse,
    name="admin_product_formulations",
)
def formulation_page(
    request: Request,
    product_id: uuid.UUID,
    db: DatabaseSessionDependency,
    authenticated: DoctorAdminDependency,
):
    try:
        product = require_product(
            db,
            product_id,
        )

        formulations = list_formulations(
            db,
            product_id,
        )

    except ClinicalEntityError as exc:
        raise service_error(exc) from exc

    settings = request.app.state.settings

    response = templates.TemplateResponse(
        request=request,
        name=("admin/medical_concepts/catalog_entities/formulations.html"),
        context={
            "page_title": "Product Formulations",
            "active_page": "products",
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.APP_ENV,
            "admin_user": authenticated.user,
            "csrf_token": session_csrf_token(authenticated.session),
            "product": product,
            "product_id": product_id,
            "product_name": product.concept.canonical_name,
            "formulations": [serialize_formulation(item) for item in formulations],
        },
    )

    response.headers["Cache-Control"] = "no-store"

    return response


# ============================================
# INGREDIENT OPTIONS
# ============================================


@router.get(
    API_PATH + "/options",
    response_model=list[IngredientOption],
)
def ingredient_options(
    product_id: uuid.UUID,
    db: DatabaseSessionDependency,
    authenticated: DoctorAdminDependency,
    q: Annotated[str, Query(max_length=200)] = "",
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    try:
        require_product(db, product_id)

    except ClinicalEntityError as exc:
        raise service_error(exc) from exc

    return [
        IngredientOption(
            id=item.concept_id,
            canonical_name=item.concept.canonical_name,
            status=item.status,
        )
        for item in search_ingredients(
            db,
            q,
            limit=limit,
        )
    ]


# ============================================
# LIST FORMULATION VERSIONS
# ============================================


@router.get(
    API_PATH,
    response_model=list[FormulationRead],
)
def formulation_list(
    product_id: uuid.UUID,
    db: DatabaseSessionDependency,
    authenticated: DoctorAdminDependency,
):
    try:
        require_product(
            db,
            product_id,
        )

        return [
            serialize_formulation(item)
            for item in list_formulations(
                db,
                product_id,
            )
        ]

    except ClinicalEntityError as exc:
        raise service_error(exc) from exc


# ============================================
# READ EXACT FORMULATION VERSION
# ============================================


@router.get(
    API_PATH + "/{formulation_id}",
    response_model=FormulationRead,
)
def formulation_detail(
    product_id: uuid.UUID,
    formulation_id: uuid.UUID,
    db: DatabaseSessionDependency,
    authenticated: DoctorAdminDependency,
):
    try:
        formulation = require_formulation(
            db,
            product_id=product_id,
            formulation_id=formulation_id,
        )

        return serialize_formulation(formulation)

    except ClinicalEntityError as exc:
        raise service_error(exc) from exc


# ============================================
# CREATE FORMULATION VERSION
# ============================================


@router.post(
    API_PATH,
    response_model=FormulationRead,
    status_code=201,
)
def create_record(
    request: Request,
    product_id: uuid.UUID,
    data: FormulationCreate,
    db: DatabaseSessionDependency,
    authenticated: DoctorAdminDependency,
    x_csrf_token: Annotated[str | None, Header()] = None,
):
    require_csrf(
        authenticated,
        x_csrf_token,
    )

    try:
        formulation = create_formulation(
            db,
            product_id=product_id,
            data=data,
            actor_id=authenticated.user.id,
            trace_id=request.state.trace_id,
        )

        return serialize_formulation(formulation)

    except ClinicalEntityError as exc:
        raise service_error(exc) from exc


# ============================================
# UPDATE FORMULATION DRAFT
# ============================================


@router.put(
    API_PATH + "/{formulation_id}",
    response_model=FormulationRead,
)
def update_record(
    request: Request,
    product_id: uuid.UUID,
    formulation_id: uuid.UUID,
    data: FormulationUpdate,
    db: DatabaseSessionDependency,
    authenticated: DoctorAdminDependency,
    x_csrf_token: Annotated[str | None, Header()] = None,
):
    require_csrf(
        authenticated,
        x_csrf_token,
    )

    try:
        formulation = update_formulation(
            db,
            product_id=product_id,
            formulation_id=formulation_id,
            data=data,
            actor_id=authenticated.user.id,
            trace_id=request.state.trace_id,
        )

        return serialize_formulation(formulation)

    except ClinicalEntityError as exc:
        raise service_error(exc) from exc


# ============================================
# FORMULATION LIFECYCLE
# ============================================


@router.post(
    API_PATH + "/{formulation_id}/{action}",
    response_model=FormulationRead,
)
def lifecycle_record(
    request: Request,
    product_id: uuid.UUID,
    formulation_id: uuid.UUID,
    action: FormulationAction,
    data: FormulationLifecycleRequest,
    db: DatabaseSessionDependency,
    authenticated: DoctorAdminDependency,
    x_csrf_token: Annotated[str | None, Header()] = None,
):
    require_csrf(
        authenticated,
        x_csrf_token,
    )

    try:
        formulation = transition_formulation(
            db,
            product_id=product_id,
            formulation_id=formulation_id,
            action=action,
            data=data,
            actor_id=authenticated.user.id,
            trace_id=request.state.trace_id,
        )

        return serialize_formulation(formulation)

    except ClinicalEntityError as exc:
        raise service_error(exc) from exc


# ============================================
# DELETE UNREVIEWED DRAFT
# ============================================


@router.delete(
    API_PATH + "/{formulation_id}",
    status_code=204,
)
def delete_record(
    request: Request,
    product_id: uuid.UUID,
    formulation_id: uuid.UUID,
    revision: Annotated[int, Query(ge=1)],
    db: DatabaseSessionDependency,
    authenticated: DoctorAdminDependency,
    x_csrf_token: Annotated[str | None, Header()] = None,
):
    require_csrf(
        authenticated,
        x_csrf_token,
    )

    try:
        delete_draft_formulation(
            db,
            product_id=product_id,
            formulation_id=formulation_id,
            revision=revision,
            actor_id=authenticated.user.id,
            trace_id=request.state.trace_id,
        )

    except ClinicalEntityError as exc:
        raise service_error(exc) from exc

    return Response(status_code=204)
