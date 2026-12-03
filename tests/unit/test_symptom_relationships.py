"""Phase 15 symptom relationship validation and service tests."""

import uuid
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from app.models.admin.relationships import SymptomProduct, SymptomRemedy
from app.schemas.relationships.symptom_product import (
    SymptomProductCreate,
    SymptomProductUpdate,
)
from app.schemas.relationships.symptom_remedy import (
    SymptomRemedyCreate,
    SymptomRemedyUpdate,
)
from app.services.admin.medical_concepts.clinical_entities.common import (
    ClinicalEntityConflict,
)
from app.services.relationship_service import (
    check_relationship_version,
    validate_review_conflicts,
)


def product_payload():
    return {
        "symptom_id": uuid.uuid4(),
        "product_id": uuid.uuid4(),
        "relationship_type": "intended_use",
        "intended_use": "Synthetic use",
        "region": "Canada",
        "formulation": "Capsule",
        "applicability": "Synthetic context",
        "source_reference": "Synthetic source",
    }


def remedy_payload():
    return {
        "symptom_id": uuid.uuid4(),
        "remedy_id": uuid.uuid4(),
        "relationship_type": "helps",
        "applicability": "Synthetic context",
        "source_reference": "Synthetic source",
    }


@pytest.mark.parametrize(
    ("schema", "payload", "fields"),
    [
        (
            SymptomProductCreate,
            product_payload,
            {"relationship_type": "conditional", "limitations": " "},
        ),
        (
            SymptomProductCreate,
            product_payload,
            {"relationship_type": "not_recommended", "limitations": None},
        ),
        (
            SymptomRemedyCreate,
            remedy_payload,
            {"relationship_type": "avoid", "limitations": " "},
        ),
        (
            SymptomRemedyCreate,
            remedy_payload,
            {"relationship_type": "caution", "limitations": None},
        ),
        (SymptomProductCreate, product_payload, {"region": " "}),
        (SymptomProductCreate, product_payload, {"qualifier": "bad\x00text"}),
        (SymptomRemedyCreate, remedy_payload, {"source_reference": " "}),
        (SymptomRemedyCreate, remedy_payload, {"status": "approved"}),
    ],
)
def test_invalid_data_is_rejected(schema, payload, fields):
    with pytest.raises(ValidationError):
        schema(**{**payload(), **fields})


@pytest.mark.parametrize(
    ("schema", "payload", "target"),
    [
        (SymptomProductUpdate, product_payload, "product_id"),
        (SymptomRemedyUpdate, remedy_payload, "remedy_id"),
    ],
)
def test_update_requires_positive_version(schema, payload, target):
    data = {k: v for k, v in payload().items() if k not in ("symptom_id", target)}
    with pytest.raises(ValidationError):
        schema(**data, version=0)


@pytest.mark.parametrize(
    ("kind", "model"), [("product", SymptomProduct), ("remedy", SymptomRemedy)]
)
def test_version_and_conflict_validation(kind, model):
    record = model(id=uuid.uuid4(), version=2)
    check_relationship_version(record, 2)
    with pytest.raises(ClinicalEntityConflict):
        check_relationship_version(record, 1)
    with patch(
        "app.services.relationship_service.find_conflicting_symptom_relationships",
        return_value=[object()],
    ) as find:
        with pytest.raises(ClinicalEntityConflict):
            validate_review_conflicts(None, record, kind=kind)
        assert find.call_args.kwargs["approved_only"] is True
