"""Phase 12 - Health issue symptom API integration tests."""

import uuid

import pytest
from sqlalchemy.orm import Session

from app.repositories.relationships import (
    list_approved_relationships,
)
from tests.api.medical_concepts.test_health_issues import (
    create_concept,
    create_record,
)

BASE = "/api/admin/relationships/health-issue-symptoms"

PAGE = "/admin/relationships/health-issue-symptoms"


def approve_entity(client, section, concept_id):
    """Approve an existing draft clinical entity."""

    base = f"/api/admin/{section}/{concept_id}"

    response = client.post(
        f"{base}/submit",
        json={"version": 1},
    )

    assert response.status_code == 200, response.text

    response = client.post(
        f"{base}/approve",
        json={
            "version": 2,
            "notes": "Synthetic entity review.",
        },
    )

    assert response.status_code == 200, response.text


@pytest.fixture
def relationship_payload(doctor_client):
    health_issue_id = create_concept(
        doctor_client,
        kind="health_issue",
        name="Synthetic Condition A",
    )

    symptom_id = create_concept(
        doctor_client,
        kind="symptom",
        name="Synthetic Symptom A",
    )

    create_record(
        doctor_client,
        "health-issues",
        health_issue_id,
    )

    create_record(
        doctor_client,
        "symptoms",
        symptom_id,
    )

    approve_entity(
        doctor_client,
        "health-issues",
        health_issue_id,
    )

    approve_entity(
        doctor_client,
        "symptoms",
        symptom_id,
    )

    return {
        "health_issue_id": health_issue_id,
        "symptom_id": symptom_id,
        "relationship_type": "associated",
        "strength": "moderate",
        "qualifier": "Synthetic qualifier.",
        "applicability": "Synthetic clinical context.",
        "source_reference": "Synthetic reference.",
        "evidence_notes": "Test evidence only.",
    }


def create_link(client, payload):
    response = client.post(
        BASE,
        json=payload,
    )

    assert response.status_code == 201, response.text

    return response.json()


# ============================================
# TEST 01 - ADMIN PAGE
# ============================================


def test_relationship_admin_page(doctor_client):
    response = doctor_client.get(PAGE)

    assert response.status_code == 200
    assert "Health Issue Symptoms" in response.text
    assert "Create Draft Relationship" in response.text
    assert "Phase 12" in response.text

    assert "no-store" in response.headers["cache-control"]


# ============================================
# TEST 02 - CREATE AND READ
# ============================================


def test_create_and_read_relationship(
    doctor_client,
    relationship_payload,
):
    item = create_link(
        doctor_client,
        relationship_payload,
    )

    assert item["status"] == "draft"
    assert item["version"] == 1

    assert item["health_issue_name"] == "Synthetic Condition A"

    assert item["symptom_name"] == "Synthetic Symptom A"

    response = doctor_client.get(f"{BASE}/{item['id']}")

    assert response.status_code == 200
    assert response.json()["id"] == item["id"]


# ============================================
# TEST 03 - DUPLICATE
# ============================================


def test_duplicate_relationship(
    doctor_client,
    relationship_payload,
):
    create_link(
        doctor_client,
        relationship_payload,
    )

    response = doctor_client.post(
        BASE,
        json=relationship_payload,
    )

    assert response.status_code == 409


# ============================================
# TEST 04 - CSRF
# ============================================


def test_relationship_csrf_required(
    doctor_client,
    relationship_payload,
):
    response = doctor_client.post(
        BASE,
        json=relationship_payload,
        headers={
            "X-CSRF-Token": "invalid",
        },
    )

    assert response.status_code == 403


# ============================================
# TEST 05 - VALIDATION
# ============================================


@pytest.mark.parametrize(
    "invalid_fields",
    [
        {"strength": "unknown"},
        {"relationship_type": "diagnosis"},
        {"applicability": ""},
        {"source_reference": ""},
        {"status": "approved"},
        {"reviewed_by": str(uuid.uuid4())},
    ],
)
def test_relationship_validation(
    doctor_client,
    relationship_payload,
    invalid_fields,
):
    response = doctor_client.post(
        BASE,
        json={
            **relationship_payload,
            **invalid_fields,
        },
    )

    assert response.status_code == 422


# ============================================
# TEST 06 - EDIT DRAFT
# ============================================


def test_update_relationship(
    doctor_client,
    relationship_payload,
):
    item = create_link(
        doctor_client,
        relationship_payload,
    )

    update = {
        key: value
        for key, value in relationship_payload.items()
        if key
        not in (
            "health_issue_id",
            "symptom_id",
        )
    }

    update["version"] = 1
    update["strength"] = "strong"

    response = doctor_client.put(
        f"{BASE}/{item['id']}",
        json=update,
    )

    assert response.status_code == 200, response.text

    result = response.json()

    assert result["strength"] == "strong"
    assert result["version"] == 2

    # Reusing the old version must fail.
    response = doctor_client.put(
        f"{BASE}/{item['id']}",
        json=update,
    )

    assert response.status_code == 409


# ============================================
# TEST 07 - REVIEW LIFECYCLE
# ============================================


def test_relationship_review_lifecycle(
    doctor_client,
    relationship_payload,
    test_engine,
):
    item = create_link(
        doctor_client,
        relationship_payload,
    )

    path = f"{BASE}/{item['id']}"

    # Draft cannot be approved directly.
    response = doctor_client.post(
        f"{path}/approve",
        json={
            "version": 1,
            "notes": "Synthetic approval.",
        },
    )

    assert response.status_code == 409

    response = doctor_client.post(
        f"{path}/submit",
        json={"version": 1},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "in_review"

    # In-review data is not eligible for retrieval.
    with Session(test_engine) as db:
        assert list_approved_relationships(db) == []

    # Approval requires notes.
    response = doctor_client.post(
        f"{path}/approve",
        json={"version": 2},
    )

    assert response.status_code == 422

    response = doctor_client.post(
        f"{path}/approve",
        json={
            "version": 2,
            "notes": "Synthetic reviewer approval.",
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert result["status"] == "approved"
    assert result["version"] == 3
    assert result["reviewed_by"] is not None
    assert result["reviewed_at"] is not None

    with Session(test_engine) as db:
        approved = list_approved_relationships(db)

        assert len(approved) == 1
        assert str(approved[0].id) == item["id"]

    # Soft delete.
    response = doctor_client.delete(
        path,
        params={"version": 3},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "retired"

    with Session(test_engine) as db:
        assert list_approved_relationships(db) == []


# ============================================
# TEST 08 - REJECT TO DRAFT
# ============================================


def test_relationship_rejection(
    doctor_client,
    relationship_payload,
):
    item = create_link(
        doctor_client,
        relationship_payload,
    )

    path = f"{BASE}/{item['id']}"

    response = doctor_client.post(
        f"{path}/submit",
        json={"version": 1},
    )

    assert response.status_code == 200

    response = doctor_client.post(
        f"{path}/reject",
        json={
            "version": 2,
            "notes": "Additional evidence required.",
        },
    )

    assert response.status_code == 200

    assert response.json()["status"] == "draft"
    assert response.json()["version"] == 3


# ============================================
# TEST 09 - SELECT EXISTING ENTITIES
# ============================================


def test_relationship_entity_options(
    doctor_client,
    relationship_payload,
):
    response = doctor_client.get(
        f"{BASE}/entity-options",
        params={
            "kind": "health_issue",
            "q": "Synthetic Condition",
        },
    )

    assert response.status_code == 200

    results = response.json()

    assert len(results) == 1

    assert results[0]["id"] == relationship_payload["health_issue_id"]


# ============================================
# TEST 10 - LIST FILTERS
# ============================================


def test_relationship_list_filters(
    doctor_client,
    relationship_payload,
):
    create_link(
        doctor_client,
        relationship_payload,
    )

    response = doctor_client.get(
        BASE,
        params={
            "status": "draft",
            "q": "Synthetic Symptom",
        },
    )

    assert response.status_code == 200
    assert response.json()["total"] == 1

    response = doctor_client.get(
        BASE,
        params={"status": "approved"},
    )

    assert response.status_code == 200
    assert response.json()["total"] == 0


# ============================================
# TEST 11 - AUTHENTICATION
# ============================================


def test_unauthenticated_relationship_access(
    doctor_client,
):
    doctor_client.cookies.clear()

    response = doctor_client.get(
        BASE,
        follow_redirects=False,
    )

    assert response.status_code in (401, 403)

    response = doctor_client.get(
        PAGE,
        follow_redirects=False,
    )

    assert response.status_code in (
        303,
        307,
        401,
        403,
    )


# ============================================
# TEST 12 - RECORD NOT FOUND
# ============================================


def test_relationship_not_found(doctor_client):
    response = doctor_client.get(f"{BASE}/{uuid.uuid4()}")

    assert response.status_code == 404
