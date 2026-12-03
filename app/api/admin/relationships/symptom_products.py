"""Phase 15 - Protected symptom product endpoints."""

import math
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Header, Query, Request
from fastapi.responses import HTMLResponse

from app.api.admin.dashboard import templates
from app.api.admin.medical_concepts.clinical_entities.common import service_error
from app.api.admin.medical_concepts.concepts import require_csrf
from app.api.dependencies import DatabaseSessionDependency
from app.core.permissions import DoctorAdminDependency
from app.repositories.relationships import list_symptom_relationships
from app.schemas.medical_concepts.clinical_entities.common import (
    ClinicalEntityStatus,
    LifecycleAction,
    LifecycleRequest,
)
from app.schemas.relationships.health_issue_symptom import RelationshipEntityOption
from app.schemas.relationships.symptom_product import (
    ProductRelationshipType,
    SymptomProductCreate,
    SymptomProductList,
    SymptomProductRead,
    SymptomProductUpdate,
)
from app.services.admin.auth import session_csrf_token
from app.services.admin.medical_concepts.clinical_entities.common import (
    ClinicalEntityError,
)
from app.services.admin.relationships.symptom_products import (
    create_relationship,
    require_relationship,
    search_entity_options,
    serialize_relationship,
    transition_relationship,
    update_relationship,
)

router = APIRouter(tags=["Symptom Product Relationships"])

PAGE_PATH = "/admin/relationships/symptom-products"
API_PATH = "/api/admin/relationships/symptom-products"


# ============================================
# ADMIN HTML PAGE
# ============================================


@router.get(PAGE_PATH, response_class=HTMLResponse, name="admin_symptom_products")
def relationship_page(
    request: Request,
    db: DatabaseSessionDependency,
    authenticated: DoctorAdminDependency,
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
    q: Annotated[str | None, Query(max_length=200)] = None,
    relationship_status: Annotated[
        ClinicalEntityStatus | Literal[""] | None,
        Query(alias="status"),
    ] = None,
    relationship_type: ProductRelationshipType | Literal[""] | None = None,
    symptom_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
):
    page_size = 20

    items, total = list_symptom_relationships(
        db,
        kind="product",
        page=page,
        page_size=page_size,
        query=q,
        relationship_status=relationship_status,
        relationship_type=relationship_type,
        symptom_id=symptom_id,
        target_id=product_id,
    )

    settings = request.app.state.settings

    response = templates.TemplateResponse(
        request=request,
        name="admin/relationships/symptom_products.html",
        context={
            "page_title": "Symptom Products",
            "active_page": "symptom-products",
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.APP_ENV,
            "admin_user": authenticated.user,
            "csrf_token": session_csrf_token(authenticated.session),
            "relationships": [serialize_relationship(item) for item in items],
            "q": q or "",
            "selected_status": relationship_status or "",
            "selected_type": relationship_type or "",
            "symptom_id": symptom_id,
            "target_id": product_id,
            "total": total,
            "page": page,
            "pages": max(
                1,
                math.ceil(total / page_size),
            ),
            "flash": None,
            "form_errors": (),
        },
    )

    response.headers["Cache-Control"] = "no-store, private"
    response.headers["Pragma"] = "no-cache"
    response.headers["X-Content-Type-Options"] = "nosniff"

    return response


# ============================================
# LIST RELATIONSHIPS
# ============================================


@router.get(API_PATH, response_model=SymptomProductList, name="list_symptom_products")
def list_records(
    db: DatabaseSessionDependency,
    authenticated: DoctorAdminDependency,
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    q: Annotated[str | None, Query(max_length=200)] = None,
    relationship_status: Annotated[
        ClinicalEntityStatus | None,
        Query(alias="status"),
    ] = None,
    relationship_type: ProductRelationshipType | None = None,
    symptom_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
    published_only: bool = False,
):
    items, total = list_symptom_relationships(
        db,
        kind="product",
        page=page,
        page_size=page_size,
        query=q,
        relationship_status=relationship_status,
        relationship_type=relationship_type,
        symptom_id=symptom_id,
        target_id=product_id,
        published_only=published_only,
    )

    return SymptomProductList(
        items=[serialize_relationship(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


# ============================================
# ENTITY SEARCH
# ============================================


@router.get(
    API_PATH + "/entity-options",
    response_model=list[RelationshipEntityOption],
    name="symptom_product_options",
)
def entity_options(
    db: DatabaseSessionDependency,
    authenticated: DoctorAdminDependency,
    kind: Literal["symptom", "product"],
    q: Annotated[str, Query(min_length=1, max_length=200)],
):
    return search_entity_options(db, kind=kind, query=q)


# ============================================
# GET SINGLE RECORD
# ============================================


@router.get(
    API_PATH + "/{relationship_id}",
    response_model=SymptomProductRead,
    name="get_symptom_product",
)
def get_record(
    relationship_id: uuid.UUID,
    db: DatabaseSessionDependency,
    authenticated: DoctorAdminDependency,
):
    try:
        return serialize_relationship(require_relationship(db, relationship_id))

    except ClinicalEntityError as exc:
        raise service_error(exc) from exc


# ============================================
# CREATE DRAFT
# ============================================


@router.post(
    API_PATH,
    response_model=SymptomProductRead,
    status_code=201,
    name="create_symptom_product",
)
def create_record(
    request: Request,
    data: SymptomProductCreate,
    db: DatabaseSessionDependency,
    authenticated: DoctorAdminDependency,
    x_csrf_token: Annotated[str | None, Header()] = None,
):
    require_csrf(authenticated, x_csrf_token)

    try:
        relationship = create_relationship(
            db,
            data=data,
            actor_id=authenticated.user.id,
            trace_id=request.state.trace_id,
        )

        return serialize_relationship(relationship)

    except ClinicalEntityError as exc:
        raise service_error(exc) from exc


# ============================================
# UPDATE DRAFT
# ============================================


@router.put(
    API_PATH + "/{relationship_id}",
    response_model=SymptomProductRead,
    name="update_symptom_product",
)
def update_record(
    request: Request,
    relationship_id: uuid.UUID,
    data: SymptomProductUpdate,
    db: DatabaseSessionDependency,
    authenticated: DoctorAdminDependency,
    x_csrf_token: Annotated[str | None, Header()] = None,
):
    require_csrf(authenticated, x_csrf_token)

    try:
        relationship = update_relationship(
            db,
            relationship_id=relationship_id,
            data=data,
            actor_id=authenticated.user.id,
            trace_id=request.state.trace_id,
        )

        return serialize_relationship(relationship)

    except ClinicalEntityError as exc:
        raise service_error(exc) from exc


# ============================================
# REVIEW ACTIONS
# ============================================


@router.post(
    API_PATH + "/{relationship_id}/{action}",
    response_model=SymptomProductRead,
    name="review_symptom_product",
)
def review_record(
    request: Request,
    relationship_id: uuid.UUID,
    action: LifecycleAction,
    data: LifecycleRequest,
    db: DatabaseSessionDependency,
    authenticated: DoctorAdminDependency,
    x_csrf_token: Annotated[str | None, Header()] = None,
):
    require_csrf(authenticated, x_csrf_token)

    try:
        relationship = transition_relationship(
            db,
            relationship_id=relationship_id,
            action=action,
            data=data,
            actor_id=authenticated.user.id,
            trace_id=request.state.trace_id,
        )

        return serialize_relationship(relationship)

    except ClinicalEntityError as exc:
        raise service_error(exc) from exc


# ============================================
# SOFT DELETE
# ============================================


@router.delete(
    API_PATH + "/{relationship_id}",
    response_model=SymptomProductRead,
    name="retire_symptom_product",
)
def retire_record(
    request: Request,
    relationship_id: uuid.UUID,
    db: DatabaseSessionDependency,
    authenticated: DoctorAdminDependency,
    version: Annotated[int, Query(ge=1)],
    x_csrf_token: Annotated[str | None, Header()] = None,
):
    require_csrf(authenticated, x_csrf_token)

    try:
        relationship = transition_relationship(
            db,
            relationship_id=relationship_id,
            action="retire",
            data=LifecycleRequest(version=version),
            actor_id=authenticated.user.id,
            trace_id=request.state.trace_id,
        )

        return serialize_relationship(relationship)

    except ClinicalEntityError as exc:
        raise service_error(exc) from exc
