"""Administrative medical relationship routes."""

from fastapi import APIRouter

from app.api.admin.relationships.health_issue_products import router as products_router
from app.api.admin.relationships.health_issue_remedies import router as remedies_router
from app.api.admin.relationships.health_issue_symptoms import router as symptoms_router
from app.api.admin.relationships.symptom_products import (
    router as symptom_products_router,
)
from app.api.admin.relationships.symptom_remedies import (
    router as symptom_remedies_router,
)

router = APIRouter()
router.include_router(symptoms_router)
router.include_router(products_router)
router.include_router(remedies_router)
router.include_router(symptom_products_router)
router.include_router(symptom_remedies_router)

__all__ = ["router"]
