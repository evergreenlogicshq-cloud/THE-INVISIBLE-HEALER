"""The Invisible Healer - Central API Router.

Phases 01-17:
    - Health endpoints
    - Admin authentication
    - Protected Admin dashboard
    - Doctor administrator directory
    - Medical concepts
    - Clinical and catalog entities
    - Medical relationships
    - Product ingredient formulations
    - Document metadata registry
"""

from fastapi import APIRouter

from app.api.admin.audit import router as admin_audit_router
from app.api.admin.auth import router as admin_auth_router
from app.api.admin.dashboard import router as admin_dashboard_router
from app.api.admin.documents import router as admin_documents_router
from app.api.admin.medical_concepts.catalog_entities import (
    router as admin_catalog_router,
)
from app.api.admin.medical_concepts.catalog_entities.formulations import (
    router as admin_formulations_router,
)
from app.api.admin.medical_concepts.clinical_entities import (
    router as admin_clinical_router,
)
from app.api.admin.medical_concepts.concepts import (
    router as admin_concepts_router,
)
from app.api.admin.relationships import (
    router as admin_relationships_router,
)
from app.api.admin.users import router as admin_users_router
from app.api.routes.health import router as health_router

api_router = APIRouter()

api_router.include_router(health_router)
api_router.include_router(admin_auth_router)
api_router.include_router(admin_dashboard_router)
api_router.include_router(admin_users_router)
api_router.include_router(admin_audit_router)
api_router.include_router(admin_concepts_router)
api_router.include_router(admin_clinical_router)
api_router.include_router(admin_formulations_router)
api_router.include_router(admin_catalog_router)
api_router.include_router(admin_relationships_router)
# Phase 17
api_router.include_router(admin_documents_router)
