"""Phase 17 - Protected document metadata registry."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Query, Request, Response
from fastapi.responses import HTMLResponse

from app.api.admin.dashboard import templates
from app.api.admin.medical_concepts.clinical_entities.common import service_error
from app.api.admin.medical_concepts.concepts import require_csrf
from app.api.dependencies import DatabaseSessionDependency
from app.core.permissions import DoctorAdminDependency
from app.repositories.documents import get_version, list_documents
from app.schemas.documents import (
    DocumentCreate,
    DocumentDetail,
    DocumentRead,
    DocumentStatus,
    DocumentUpdate,
    DocumentVersionRead,
)
from app.services.admin.auth import session_csrf_token
from app.services.admin.documents import (
    archive_document,
    create_document,
    create_version,
    require_document,
    serialize_document,
)
from app.services.admin.medical_concepts.clinical_entities.common import (
    ClinicalEntityError,
    ClinicalEntityNotFound,
)

router = APIRouter(tags=["Clinical Documents"])
PAGE_PATH = "/admin/documents"
API_PATH = "/api/admin/documents"
CsrfHeader = Annotated[str | None, Header(alias="X-CSRF-Token")]


# ============================================
# ADMIN HTML PAGE
# ============================================


@router.get(PAGE_PATH, response_class=HTMLResponse, name="admin_documents")
def documents_page(request: Request, authenticated: DoctorAdminDependency):
    settings = request.app.state.settings
    response = templates.TemplateResponse(
        request=request,
        name="admin/documents.html",
        context={
            "page_title": "Clinical Documents",
            "active_page": "documents",
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.APP_ENV,
            "admin_user": authenticated.user,
            "csrf_token": session_csrf_token(authenticated.session),
        },
    )

    response.headers["Cache-Control"] = "no-store, private"

    return response


# ============================================
# LIST DOCUMENTS
# ============================================


@router.get(API_PATH, response_model=list[DocumentRead])
def document_list(
    response: Response,
    db: DatabaseSessionDependency,
    authenticated: DoctorAdminDependency,
    q: Annotated[str, Query(max_length=300)] = "",
    status: DocumentStatus | None = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):

    response.headers["Cache-Control"] = "no-store, private"

    return list_documents(
        db,
        query=q,
        status=status,
        offset=offset,
        limit=limit,
    )


# ============================================
# DOCUMENT DETAILS AND VERSION HISTORY
# ============================================


@router.get(API_PATH + "/{document_id}", response_model=DocumentDetail)
def document_detail(
    document_id: uuid.UUID,
    response: Response,
    db: DatabaseSessionDependency,
    authenticated: DoctorAdminDependency,
):

    response.headers["Cache-Control"] = "no-store, private"

    try:
        document = require_document(
            db,
            document_id,
        )

        return serialize_document(
            db,
            document,
        )

    except ClinicalEntityError as exc:
        raise service_error(exc) from exc


# ============================================
# READ EXACT DOCUMENT VERSION
# ============================================


@router.get(
    API_PATH + "/{document_id}/versions/{version_id}",
    response_model=DocumentVersionRead,
)
def document_version(
    document_id: uuid.UUID,
    version_id: uuid.UUID,
    response: Response,
    db: DatabaseSessionDependency,
    authenticated: DoctorAdminDependency,
):

    response.headers["Cache-Control"] = "no-store, private"

    try:
        require_document(
            db,
            document_id,
        )

        version = get_version(
            db,
            document_id,
            version_id,
        )

        if version is None:
            raise ClinicalEntityNotFound("Document version was not found.")

        return version

    except ClinicalEntityError as exc:
        raise service_error(exc) from exc


# ============================================
# CREATE DOCUMENT
# ============================================


@router.post(
    API_PATH,
    response_model=DocumentDetail,
    status_code=201,
)
def create_record(
    request: Request,
    data: DocumentCreate,
    db: DatabaseSessionDependency,
    authenticated: DoctorAdminDependency,
    x_csrf_token: CsrfHeader = None,
):

    require_csrf(
        authenticated,
        x_csrf_token,
    )

    document = create_document(
        db,
        data=data,
        actor_id=authenticated.user.id,
        trace_id=request.state.trace_id,
    )

    return serialize_document(
        db,
        document,
    )


# ============================================
# UPDATE DOCUMENT / CREATE NEW VERSION
# ============================================


@router.put(
    API_PATH + "/{document_id}",
    response_model=DocumentDetail,
)
@router.post(
    API_PATH + "/{document_id}/versions",
    response_model=DocumentDetail,
    status_code=201,
)
def update_record(
    request: Request,
    document_id: uuid.UUID,
    data: DocumentUpdate,
    db: DatabaseSessionDependency,
    authenticated: DoctorAdminDependency,
    x_csrf_token: CsrfHeader = None,
):

    require_csrf(
        authenticated,
        x_csrf_token,
    )

    try:
        document = create_version(
            db,
            document_id=document_id,
            data=data,
            actor_id=authenticated.user.id,
            trace_id=request.state.trace_id,
        )

        return serialize_document(
            db,
            document,
        )

    except ClinicalEntityError as exc:
        raise service_error(exc) from exc


# ============================================
# ARCHIVE DOCUMENT
# ============================================


@router.delete(
    API_PATH + "/{document_id}",
    status_code=204,
)
def delete_record(
    request: Request,
    document_id: uuid.UUID,
    expected_version_id: uuid.UUID,
    db: DatabaseSessionDependency,
    authenticated: DoctorAdminDependency,
    x_csrf_token: CsrfHeader = None,
):

    require_csrf(
        authenticated,
        x_csrf_token,
    )

    try:
        archive_document(
            db,
            document_id=document_id,
            expected_version_id=expected_version_id,
            actor_id=authenticated.user.id,
            trace_id=request.state.trace_id,
        )

    except ClinicalEntityError as exc:
        raise service_error(exc) from exc

    return Response(status_code=204)
