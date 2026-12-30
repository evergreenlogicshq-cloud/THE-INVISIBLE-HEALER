"""Central SQLAlchemy model registry.

All ORM models must be imported here for
Base.metadata and Alembic discovery.
"""

from app.models.admin import (
    AdminLoginAttempt,
    AdminSession,
    AdminUser,
    AuditEvent,
    ConceptAlias,
    Document,
    DocumentVersion,
    FormulationVersion,
    HealthIssue,
    HealthIssueProduct,
    HealthIssueRemedy,
    HealthIssueSymptom,
    Ingredient,
    MedicalConcept,
    Product,
    ProductIngredient,
    Remedy,
    Symptom,
    SymptomProduct,
    SymptomRemedy,
)

__all__ = [
    "AdminLoginAttempt",
    "AdminSession",
    "AdminUser",
    "AuditEvent",
    "ConceptAlias",
    "Document",
    "DocumentVersion",
    "FormulationVersion",
    "HealthIssue",
    "HealthIssueProduct",
    "HealthIssueRemedy",
    "HealthIssueSymptom",
    "Ingredient",
    "MedicalConcept",
    "Product",
    "ProductIngredient",
    "Remedy",
    "Symptom",
    "SymptomProduct",
    "SymptomRemedy",
]
