"""Phase 13 - health issue and product relationship integration tests."""

import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.admin.audit import AuditEvent
from app.models.admin.medical_concepts.catalog_entities import Product
from app.repositories.relationships import (
    list_approved_product_relationships,
    list_product_negative_constraints,
)
from tests.api.medical_concepts.test_health_issues import create_concept, create_record
from tests.api.test_health_issue_symptoms import approve_entity

BASE = "/api/admin/relationships/health-issue-products"
PAGE = "/admin/relationships/health-issue-products"


@pytest.fixture
def relationship_payload(doctor_client):
    client = doctor_client
    health_id = create_concept(
        client, kind="health_issue", name="Synthetic Health Issue"
    )
    product_id = create_concept(client, kind="product", name="Synthetic Product")
    create_record(client, "health-issues", health_id)
    response = client.post(
        "/api/admin/products",
        json={
            "concept_id": product_id,
            "description": "Synthetic product",
            "source_reference": "Synthetic label",
        },
    )
    assert response.status_code == 201, response.text
    approve_entity(client, "health-issues", health_id)
    approve_entity(client, "products", product_id)
    return {
        "health_issue_id": health_id,
        "product_id": product_id,
        "relationship_type": "intended_use",
        "intended_use": "Synthetic use",
        "region": "Canada",
        "formulation": "Capsule",
        "applicability": "Synthetic context",
        "source_reference": "Synthetic reference",
        "evidence_notes": "Unverified synthetic evidence",
    }


def create_link(client, payload):
    response = client.post(BASE, json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def approve_link(client, item):
    path = f"{BASE}/{item['id']}"
    response = client.post(f"{path}/submit", json={"version": item["version"]})
    assert response.status_code == 200, response.text
    response = client.post(
        f"{path}/approve",
        json={"version": response.json()["version"], "notes": "Synthetic review"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_page_and_navigation(doctor_client):
    response = doctor_client.get(PAGE)
    assert response.status_code == 200
    assert "Create Draft Relationship" in response.text
    assert "Health Issue Products" in response.text
    assert "no-store" in response.headers["cache-control"]
    assert "health_issue_products.js" in response.text


def test_create_read_and_evidence_round_trip(doctor_client, relationship_payload):
    item = create_link(doctor_client, relationship_payload)
    assert item["status"] == "draft" and item["version"] == 1
    assert item["health_issue_name"] == "Synthetic Health Issue"
    assert item["product_name"] == "Synthetic Product"
    assert item["direction"] == "health_issue_to_product"
    assert item["evidence_notes"] == relationship_payload["evidence_notes"]
    assert (item["region"], item["formulation"]) == ("canada", "capsule")
    response = doctor_client.get(f"{BASE}/{item['id']}")
    assert response.status_code == 200 and response.json() == item


def test_duplicate_scope_normalization_and_distinct_scopes(
    doctor_client, relationship_payload
):
    create_link(doctor_client, relationship_payload)
    assert (
        doctor_client.post(
            BASE,
            json={
                **relationship_payload,
                "region": "  CANADA  ",
                "formulation": "CAPSULE",
            },
        ).status_code
        == 409
    )
    assert (
        doctor_client.post(
            BASE, json={**relationship_payload, "formulation": "Liquid"}
        ).status_code
        == 201
    )
    assert (
        doctor_client.post(
            BASE,
            json={
                **relationship_payload,
                "relationship_type": "conditional",
                "limitations": "Synthetic restriction",
            },
        ).status_code
        == 201
    )


@pytest.mark.parametrize(
    "fields",
    [
        {"relationship_type": "unsupported"},
        {"intended_use": " "},
        {"region": " "},
        {"formulation": " "},
        {"applicability": " "},
        {"source_reference": " "},
        {"relationship_type": "conditional", "limitations": " "},
        {"relationship_type": "not_recommended", "limitations": None},
        {"evidence_notes": "Bad\x00text"},
        {"region": "ß" * 100},
        {"formulation": "ß" * 250},
        {"status": "approved"},
    ],
)
def test_invalid_payloads_rejected(doctor_client, relationship_payload, fields):
    response = doctor_client.post(BASE, json={**relationship_payload, **fields})
    assert response.status_code == 422


def test_draft_edit_and_stale_version(doctor_client, relationship_payload):
    item = create_link(doctor_client, relationship_payload)
    update = {
        k: v
        for k, v in relationship_payload.items()
        if k not in ("health_issue_id", "product_id")
    }
    update.update(version=1, intended_use="Revised use", region=" CANADA ")
    response = doctor_client.put(f"{BASE}/{item['id']}", json=update)
    assert response.status_code == 200, response.text
    assert (
        response.json()["version"] == 2
        and response.json()["intended_use"] == "Revised use"
    )
    assert doctor_client.put(f"{BASE}/{item['id']}", json=update).status_code == 409


def test_lifecycle_and_audit(doctor_client, relationship_payload, test_engine):
    item = create_link(doctor_client, relationship_payload)
    path = f"{BASE}/{item['id']}"
    assert (
        doctor_client.post(
            f"{path}/approve", json={"version": 1, "notes": "Review"}
        ).status_code
        == 409
    )
    assert doctor_client.post(f"{path}/submit", json={"version": 1}).status_code == 200
    assert doctor_client.post(f"{path}/approve", json={"version": 2}).status_code == 422
    rejected = doctor_client.post(
        f"{path}/reject", json={"version": 2, "notes": "Revise"}
    )
    assert rejected.status_code == 200 and rejected.json()["status"] == "draft"
    assert doctor_client.post(f"{path}/submit", json={"version": 3}).status_code == 200
    approved = doctor_client.post(
        f"{path}/approve", json={"version": 4, "notes": "Reviewed"}
    )
    assert approved.status_code == 200 and approved.json()["status"] == "approved"
    update = {
        k: v
        for k, v in relationship_payload.items()
        if k not in ("health_issue_id", "product_id")
    }
    assert doctor_client.put(path, json={**update, "version": 5}).status_code == 409
    assert doctor_client.delete(path, params={"version": 4}).status_code == 409
    assert (
        doctor_client.delete(path, params={"version": 5}).json()["status"] == "retired"
    )
    assert doctor_client.post(f"{path}/submit", json={"version": 6}).status_code == 409
    with Session(test_engine) as db:
        events = db.scalars(
            select(AuditEvent)
            .where(
                AuditEvent.resource_type == "health_issue_product",
                AuditEvent.resource_id == item["id"],
            )
            .order_by(AuditEvent.occurred_at)
        ).all()
        assert [(event.action, event.resource_version) for event in events] == [
            ("health_issue_product.create", "1"),
            ("health_issue_product.submit", "2"),
            ("health_issue_product.reject", "3"),
            ("health_issue_product.submit", "4"),
            ("health_issue_product.approve", "5"),
            ("health_issue_product.retire", "6"),
        ]
        assert all(event.actor_id and event.decision == "allowed" for event in events)


def test_approved_and_negative_constraints(
    doctor_client, relationship_payload, test_engine
):
    health_id = uuid.UUID(relationship_payload["health_issue_id"])
    product_id = uuid.UUID(relationship_payload["product_id"])
    positive = create_link(doctor_client, relationship_payload)
    negative = create_link(
        doctor_client,
        {
            **relationship_payload,
            "relationship_type": "not_recommended",
            "limitations": "Synthetic restriction",
        },
    )
    with Session(test_engine) as db:
        assert list_approved_product_relationships(db, health_issue_id=health_id) == []
        assert list_product_negative_constraints(db, health_issue_id=health_id) == []
    approve_link(doctor_client, positive)
    negative = approve_link(doctor_client, negative)
    with Session(test_engine) as db:
        assert (
            len(
                list_approved_product_relationships(
                    db, health_issue_id=health_id, product_id=product_id
                )
            )
            == 2
        )
        restrictions = list_product_negative_constraints(
            db, health_issue_id=health_id, product_id=product_id
        )
        assert [str(item.id) for item in restrictions] == [negative["id"]]
        product = db.get(Product, product_id)
        product.status = "retired"
        db.commit()
        assert list_approved_product_relationships(db, health_issue_id=health_id) == []
        assert [
            str(item.id)
            for item in list_product_negative_constraints(db, health_issue_id=health_id)
        ] == [negative["id"]]


def test_options_filters_and_pagination(doctor_client, relationship_payload):
    create_link(doctor_client, relationship_payload)
    create_link(
        doctor_client,
        {
            **relationship_payload,
            "relationship_type": "conditional",
            "limitations": "Conditions apply",
        },
    )
    for kind, expected in [
        ("health_issue", relationship_payload["health_issue_id"]),
        ("product", relationship_payload["product_id"]),
    ]:
        result = doctor_client.get(
            f"{BASE}/entity-options", params={"kind": kind, "q": "Synthetic"}
        )
        assert result.status_code == 200 and any(
            item["id"] == expected for item in result.json()
        )
    response = doctor_client.get(
        BASE,
        params={
            "q": "Synthetic Product",
            "status": "draft",
            "relationship_type": "conditional",
            "page_size": 1,
        },
    )
    assert response.status_code == 200 and response.json()["total"] == 1
    assert response.json()["items"][0]["relationship_type"] == "conditional"
    assert (
        doctor_client.get(
            PAGE, params={"status": "", "relationship_type": ""}
        ).status_code
        == 200
    )


def test_authentication_and_csrf(doctor_client, relationship_payload):
    assert (
        doctor_client.post(
            BASE, json=relationship_payload, headers={"X-CSRF-Token": "invalid"}
        ).status_code
        == 403
    )
    item = create_link(doctor_client, relationship_payload)
    path = f"{BASE}/{item['id']}"
    update = {
        k: v
        for k, v in relationship_payload.items()
        if k not in ("health_issue_id", "product_id")
    }
    headers = {"X-CSRF-Token": "invalid"}
    assert (
        doctor_client.put(
            path, json={**update, "version": 1}, headers=headers
        ).status_code
        == 403
    )
    assert (
        doctor_client.post(
            f"{path}/submit", json={"version": 1}, headers=headers
        ).status_code
        == 403
    )
    assert (
        doctor_client.delete(path, params={"version": 1}, headers=headers).status_code
        == 403
    )
    doctor_client.cookies.clear()
    assert doctor_client.get(BASE).status_code == 401
    assert doctor_client.get(PAGE).status_code == 401


def test_invalid_and_unapproved_endpoints(doctor_client, relationship_payload):
    assert doctor_client.get(f"{BASE}/{uuid.uuid4()}").status_code == 404
    assert (
        doctor_client.post(
            BASE, json={**relationship_payload, "product_id": str(uuid.uuid4())}
        ).status_code
        == 404
    )
    assert (
        doctor_client.post(
            BASE,
            json={
                **relationship_payload,
                "product_id": relationship_payload["health_issue_id"],
            },
        ).status_code
        == 422
    )
    product_id = create_concept(
        doctor_client, kind="product", name="Unapproved product"
    )
    result = doctor_client.post(
        "/api/admin/products",
        json={
            "concept_id": product_id,
            "description": "Draft product",
            "source_reference": "Label",
        },
    )
    assert result.status_code == 201
    item = create_link(
        doctor_client, {**relationship_payload, "product_id": product_id}
    )
    path = f"{BASE}/{item['id']}"
    assert doctor_client.post(f"{path}/submit", json={"version": 1}).status_code == 200
    assert (
        doctor_client.post(
            f"{path}/approve", json={"version": 2, "notes": "Reviewed"}
        ).status_code
        == 409
    )


def test_audit_failure_rolls_back_relationship(
    doctor_client, relationship_payload, test_engine, monkeypatch
):
    def fail_audit(*args, **kwargs):
        raise RuntimeError("audit failure")

    monkeypatch.setattr(
        "app.services.admin.relationships.health_issue_products.record_audit_event",
        fail_audit,
    )
    with pytest.raises(RuntimeError, match="audit failure"):
        doctor_client.post(BASE, json=relationship_payload)
    with Session(test_engine) as db:
        assert list_approved_product_relationships(db) == []
        from app.models.admin.relationships import HealthIssueProduct

        assert db.scalars(select(HealthIssueProduct)).all() == []


def test_approved_conditional_relationship_is_a_safety_constraint(
    doctor_client, relationship_payload, test_engine
):
    item = create_link(
        doctor_client,
        {
            **relationship_payload,
            "relationship_type": "conditional",
            "limitations": "Only in the stated context",
        },
    )
    item = approve_link(doctor_client, item)
    with Session(test_engine) as db:
        restrictions = list_product_negative_constraints(
            db, health_issue_id=uuid.UUID(relationship_payload["health_issue_id"])
        )
        assert [str(record.id) for record in restrictions] == [item["id"]]


def test_edit_to_existing_scope_is_rejected_without_changing_record(
    doctor_client, relationship_payload
):
    create_link(doctor_client, relationship_payload)
    other = create_link(
        doctor_client, {**relationship_payload, "region": "United States"}
    )
    update = {
        key: value
        for key, value in relationship_payload.items()
        if key not in ("health_issue_id", "product_id")
    }
    response = doctor_client.put(f"{BASE}/{other['id']}", json={**update, "version": 1})
    assert response.status_code == 409
    unchanged = doctor_client.get(f"{BASE}/{other['id']}").json()
    assert unchanged["region"] == "united states" and unchanged["version"] == 1
