"""Phase 16 - Product formulation API tests."""

import uuid
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from app.repositories.formulations import (
    get_approved_formulation,
)
from tests.api.medical_concepts.test_health_issues import (
    create_concept,
)
from tests.api.test_health_issue_symptoms import (
    approve_entity,
)


@pytest.fixture
def setup_formulation(doctor_client):
    product_id = create_concept(
        doctor_client,
        kind="product",
        name="Synthetic formulation product",
    )

    ingredient_id = create_concept(
        doctor_client,
        kind="ingredient",
        name="Synthetic formulation ingredient",
    )

    response = doctor_client.post(
        "/api/admin/products",
        json={
            "concept_id": product_id,
            "description": "Synthetic product",
            "source_reference": "Synthetic product source",
        },
    )

    assert response.status_code == 201, response.text

    response = doctor_client.post(
        "/api/admin/ingredients",
        json={
            "concept_id": ingredient_id,
            "description": "Synthetic ingredient",
            "source_reference": "Synthetic ingredient source",
        },
    )

    assert response.status_code == 201, response.text

    approve_entity(
        doctor_client,
        "products",
        product_id,
    )

    approve_entity(
        doctor_client,
        "ingredients",
        ingredient_id,
    )

    base = f"/api/admin/products/{product_id}/ingredients"

    payload = {
        "serving_amount": "1",
        "serving_unit": "capsule",
        "serving_basis": "Per capsule",
        "source_reference": "Synthetic formulation source",
        "ingredients": [
            {
                "ingredient_id": ingredient_id,
                "amount": "100.125",
                "unit": "mg",
                "ingredient_role": "medicinal",
            }
        ],
    }

    return product_id, base, payload


def create_draft(client, base, payload):
    response = client.post(
        base,
        json=payload,
    )

    assert response.status_code == 201, response.text

    return response.json()


def approve_formulation(client, base, item):
    response = client.post(
        f"{base}/{item['id']}/submit",
        json={
            "revision": item["revision"],
        },
    )

    assert response.status_code == 200, response.text

    submitted = response.json()

    assert submitted["status"] == "in_review"

    response = client.post(
        f"{base}/{item['id']}/approve",
        json={
            "revision": submitted["revision"],
            "notes": "Synthetic doctor review",
        },
    )

    assert response.status_code == 200, response.text

    return response.json()


def test_create_formulation(
    doctor_client,
    setup_formulation,
):
    _, base, payload = setup_formulation

    result = create_draft(
        doctor_client,
        base,
        payload,
    )

    assert result["status"] == "draft"
    assert result["version"] == 1
    assert result["revision"] == 1

    assert len(result["ingredients"]) == 1

    assert Decimal(result["ingredients"][0]["amount"]) == Decimal("100.125")


def test_update_formulation_draft(
    doctor_client,
    setup_formulation,
):
    _, base, payload = setup_formulation

    item = create_draft(
        doctor_client,
        base,
        payload,
    )

    payload["ingredients"][0]["amount"] = "250"

    response = doctor_client.put(
        f"{base}/{item['id']}",
        json={
            **payload,
            "revision": item["revision"],
        },
    )

    assert response.status_code == 200, response.text

    updated = response.json()

    assert updated["version"] == 1
    assert updated["revision"] == 2

    assert Decimal(updated["ingredients"][0]["amount"]) == Decimal(250)


def test_stale_revision_rejected(
    doctor_client,
    setup_formulation,
):
    _, base, payload = setup_formulation

    item = create_draft(
        doctor_client,
        base,
        payload,
    )

    update_payload = {
        **payload,
        "revision": 1,
    }

    response = doctor_client.put(
        f"{base}/{item['id']}",
        json=update_payload,
    )

    assert response.status_code == 200

    response = doctor_client.put(
        f"{base}/{item['id']}",
        json=update_payload,
    )

    assert response.status_code == 409


def test_approved_formulation_immutable(
    doctor_client,
    setup_formulation,
):
    _, base, payload = setup_formulation

    draft = create_draft(
        doctor_client,
        base,
        payload,
    )

    approved = approve_formulation(
        doctor_client,
        base,
        draft,
    )

    assert approved["status"] == "approved"

    response = doctor_client.put(
        f"{base}/{approved['id']}",
        json={
            **payload,
            "revision": approved["revision"],
        },
    )

    assert response.status_code == 409

    response = doctor_client.delete(
        f"{base}/{approved['id']}",
        params={
            "revision": approved["revision"],
        },
    )

    assert response.status_code == 409


def test_new_version_preserves_old_amount(
    doctor_client,
    setup_formulation,
):
    _, base, payload = setup_formulation

    first = create_draft(
        doctor_client,
        base,
        payload,
    )

    approved = approve_formulation(
        doctor_client,
        base,
        first,
    )

    payload["ingredients"][0]["amount"] = "250"

    second = create_draft(
        doctor_client,
        base,
        {
            **payload,
            "supersedes_id": approved["id"],
        },
    )

    assert second["version"] == 2

    assert second["supersedes_id"] == approved["id"]

    response = doctor_client.get(f"{base}/{approved['id']}")

    assert response.status_code == 200

    old = response.json()

    assert old["status"] == "approved"

    assert Decimal(old["ingredients"][0]["amount"]) == Decimal("100.125")

    assert Decimal(second["ingredients"][0]["amount"]) == Decimal(250)


def test_exact_approved_version_retrieval(
    doctor_client,
    setup_formulation,
    test_engine,
):
    product_id, base, payload = setup_formulation

    draft = create_draft(
        doctor_client,
        base,
        payload,
    )

    with Session(test_engine) as db:
        result = get_approved_formulation(
            db,
            product_id=uuid.UUID(str(product_id)),
            formulation_version_id=uuid.UUID(draft["id"]),
        )

        assert result is None

    approved = approve_formulation(
        doctor_client,
        base,
        draft,
    )

    with Session(test_engine) as db:
        result = get_approved_formulation(
            db,
            product_id=uuid.UUID(str(product_id)),
            formulation_version_id=uuid.UUID(approved["id"]),
        )

        assert result is not None
        assert result.version == 1

        missing = get_approved_formulation(
            db,
            product_id=uuid.UUID(str(product_id)),
            formulation_version_id=uuid.uuid4(),
        )

        assert missing is None


def test_unknown_dose_preserved(
    doctor_client,
    setup_formulation,
):
    _, base, payload = setup_formulation

    payload["ingredients"][0]["amount"] = None
    payload["ingredients"][0]["unit"] = None

    draft = create_draft(
        doctor_client,
        base,
        payload,
    )

    approved = approve_formulation(
        doctor_client,
        base,
        draft,
    )

    ingredient = approved["ingredients"][0]

    assert ingredient["amount"] is None
    assert ingredient["unit"] is None


def test_duplicate_ingredient_rejected(
    doctor_client,
    setup_formulation,
):
    _, base, payload = setup_formulation

    payload["ingredients"].append(payload["ingredients"][0].copy())

    response = doctor_client.post(
        base,
        json=payload,
    )

    assert response.status_code == 422


def test_empty_formulation_cannot_submit(
    doctor_client,
    setup_formulation,
):
    _, base, payload = setup_formulation

    payload["ingredients"] = []

    draft = create_draft(
        doctor_client,
        base,
        payload,
    )

    response = doctor_client.post(
        f"{base}/{draft['id']}/submit",
        json={
            "revision": draft["revision"],
        },
    )

    assert response.status_code == 422


def test_csrf_required(
    doctor_client,
    setup_formulation,
):
    _, base, payload = setup_formulation

    response = doctor_client.post(
        base,
        json=payload,
        headers={
            "X-CSRF-Token": "invalid-token",
        },
    )

    assert response.status_code == 403


def test_delete_draft(
    doctor_client,
    setup_formulation,
):
    _, base, payload = setup_formulation

    draft = create_draft(
        doctor_client,
        base,
        payload,
    )

    response = doctor_client.delete(
        f"{base}/{draft['id']}",
        params={
            "revision": draft["revision"],
        },
    )

    assert response.status_code == 204

    response = doctor_client.get(f"{base}/{draft['id']}")

    assert response.status_code == 404


def test_formulation_admin_page(
    doctor_client,
    setup_formulation,
):
    product_id, _, _ = setup_formulation

    response = doctor_client.get(f"/admin/products/{product_id}/ingredients")

    assert response.status_code == 200

    assert "Product Formulations" in response.text

    assert "formulation-manager" in response.text
