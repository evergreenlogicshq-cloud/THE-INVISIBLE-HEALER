"""Administrative medical relationship models."""

from app.models.admin.relationships.health_issue_product import HealthIssueProduct
from app.models.admin.relationships.health_issue_remedy import HealthIssueRemedy
from app.models.admin.relationships.health_issue_symptom import HealthIssueSymptom

__all__ = [
    "HealthIssueProduct",
    "HealthIssueRemedy",
    "HealthIssueSymptom",
]
