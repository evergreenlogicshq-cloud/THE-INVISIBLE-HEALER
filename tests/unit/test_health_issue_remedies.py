"""Phase 14 remedy relationship unit tests."""

import uuid
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from app.models.admin.relationships import HealthIssueRemedy
from app.schemas.relationships.health_issue_remedy import (
    HealthIssueRemedyCreate,
    HealthIssueRemedyUpdate,
)
from app.services.admin.medical_concepts.clinical_entities.common import (
    ClinicalEntityConflict,
)
from app.services.admin.relationships.health_issue_remedies import (
    check_relationship_version,
    validate_review_conflicts,
)


def payload():
    return {
        "health_issue_id": uuid.uuid4(),
        "remedy_id": uuid.uuid4(),
        "relationship_type": "helps",
        "applicability": "Synthetic context",
        "source_reference": "Synthetic source",
    }


@pytest.mark.parametrize(
    "fields",
    [
        {"relationship_type": "unknown"},
        {"applicability": " "},
        {"source_reference": " "},
        {"relationship_type": "avoid", "limitations": " "},
        {"relationship_type": "caution", "limitations": None},
        {"evidence_notes": "bad\x00text"},
        {"status": "approved"},
    ],
)
def test_invalid_relationship_data(fields):
    with pytest.raises(ValidationError):
        HealthIssueRemedyCreate(**{**payload(), **fields})


@pytest.mark.parametrize("kind", ["avoid", "caution"])
def test_warning_types_require_limitations(kind):
    data = HealthIssueRemedyCreate(
        **{
            **payload(),
            "relationship_type": kind,
            "limitations": "Synthetic restriction",
        }
    )
    assert data.limitations == "Synthetic restriction"


def test_update_requires_positive_version():
    data = {
        k: v for k, v in payload().items() if k not in ("health_issue_id", "remedy_id")
    }
    with pytest.raises(ValidationError):
        HealthIssueRemedyUpdate(**data, version=0)


def test_stale_version_is_rejected():
    relationship = HealthIssueRemedy(version=3)
    check_relationship_version(relationship, 3)
    with pytest.raises(ClinicalEntityConflict):
        check_relationship_version(relationship, 2)


def test_approved_conflict_blocks_review():
    relationship = HealthIssueRemedy(
        id=uuid.uuid4(),
        health_issue_id=uuid.uuid4(),
        remedy_id=uuid.uuid4(),
        relationship_type="helps",
    )
    with patch(
        "app.services.admin.relationships.health_issue_remedies.find_conflicting_remedy_relationships",
        return_value=[object()],
    ) as find:
        with pytest.raises(ClinicalEntityConflict):
            validate_review_conflicts(None, relationship)
        assert find.call_args.kwargs["approved_only"] is True


def test_no_conflict_allows_review():
    relationship = HealthIssueRemedy(
        id=uuid.uuid4(),
        health_issue_id=uuid.uuid4(),
        remedy_id=uuid.uuid4(),
        relationship_type="caution",
    )
    with patch(
        "app.services.admin.relationships.health_issue_remedies.find_conflicting_remedy_relationships",
        return_value=[],
    ):
        validate_review_conflicts(None, relationship)
