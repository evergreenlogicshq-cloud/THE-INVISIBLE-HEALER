"""Administrative medical relationship models."""

from app.models.admin.relationships.health_issue_product import HealthIssueProduct
from app.models.admin.relationships.health_issue_remedy import HealthIssueRemedy
from app.models.admin.relationships.health_issue_symptom import HealthIssueSymptom
from app.models.admin.relationships.symptom_product import SymptomProduct
from app.models.admin.relationships.symptom_remedy import SymptomRemedy

__all__ = [
    "HealthIssueProduct",
    "HealthIssueRemedy",
    "HealthIssueSymptom",
    "SymptomProduct",
    "SymptomRemedy",
]
