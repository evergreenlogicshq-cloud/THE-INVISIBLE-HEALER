"""Phase 14 remedy relationship API and repository tests."""

import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.admin.audit import AuditEvent
from app.models.admin.medical_concepts.catalog_entities import Remedy
from app.models.admin.relationships import HealthIssueRemedy
from app.repositories.relationships import list_approved_remedy_relationships
from tests.api.medical_concepts.test_health_issues import create_concept, create_record
from tests.api.test_health_issue_symptoms import approve_entity

BASE = "/api/admin/relationships/health-issue-remedies"
PAGE = "/admin/relationships/health-issue-remedies"


@pytest.fixture
def relationship_payload(doctor_client):
    client = doctor_client
    health_id = create_concept(client, kind="health_issue", name="Synthetic condition")
    remedy_id = create_concept(client, kind="remedy", name="Synthetic remedy")
    create_record(client, "health-issues", health_id)
    response = client.post(
        "/api/admin/remedies",
        json={
            "concept_id": remedy_id,
            "description": "Synthetic remedy",
            "source_reference": "Synthetic source",
        },
    )
    assert response.status_code == 201, response.text
    approve_entity(client, "health-issues", health_id)
    approve_entity(client, "remedies", remedy_id)
    return {
        "health_issue_id": health_id,
        "remedy_id": remedy_id,
        "relationship_type": "helps",
        "applicability": "Synthetic applicability",
        "source_reference": "Synthetic source",
        "evidence_notes": "Synthetic evidence",
    }


def create_link(client, data):
    response = client.post(BASE, json=data)
    assert response.status_code == 201, response.text
    return response.json()


def submit(client, record):
    response = client.post(
        f"{BASE}/{record['id']}/submit", json={"version": record["version"]}
    )
    assert response.status_code == 200, response.text
    return response.json()


def approve(client, record):
    response = client.post(
        f"{BASE}/{record['id']}/approve",
        json={"version": record["version"], "notes": "Synthetic review"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_page_search_and_round_trip(doctor_client, relationship_payload):
    page = doctor_client.get(PAGE)
    assert page.status_code == 200
    assert (
        "Health Issue Remedies" in page.text and "health_issue_remedies.js" in page.text
    )
    assert "no-store" in page.headers["cache-control"]
    item = create_link(doctor_client, relationship_payload)
    assert item["health_issue_name"] == "Synthetic condition"
    assert item["remedy_name"] == "Synthetic remedy"
    assert item["direction"] == "health_issue_to_remedy"
    assert item["evidence_notes"] == "Synthetic evidence"
    assert doctor_client.get(f"{BASE}/{item['id']}").json() == item
    assert (
        doctor_client.get(
            BASE,
            params={
                "q": "Synthetic remedy",
                "status": "draft",
                "relationship_type": "helps",
                "page_size": 1,
            },
        ).json()["total"]
        == 1
    )
    for kind, expected in (
        ("health_issue", relationship_payload["health_issue_id"]),
        ("remedy", relationship_payload["remedy_id"]),
    ):
        options = doctor_client.get(
            f"{BASE}/entity-options", params={"kind": kind, "q": "Synthetic"}
        )
        assert options.status_code == 200 and any(
            item["id"] == expected for item in options.json()
        )


def test_duplicate_edit_version_and_lifecycle(
    doctor_client, relationship_payload, test_engine
):
    item = create_link(doctor_client, relationship_payload)
    assert doctor_client.post(BASE, json=relationship_payload).status_code == 409
    path = f"{BASE}/{item['id']}"
    data = {
        k: v
        for k, v in relationship_payload.items()
        if k not in ("health_issue_id", "remedy_id")
    }
    response = doctor_client.put(
        path, json={**data, "version": 1, "applicability": "Updated"}
    )
    assert response.status_code == 200 and response.json()["version"] == 2
    assert doctor_client.put(path, json={**data, "version": 1}).status_code == 409
    item = submit(doctor_client, response.json())
    assert doctor_client.post(f"{path}/approve", json={"version": 3}).status_code == 422
    rejected = doctor_client.post(
        f"{path}/reject", json={"version": 3, "notes": "Needs changes"}
    )
    assert rejected.status_code == 200 and rejected.json()["status"] == "draft"
    item = approve(doctor_client, submit(doctor_client, rejected.json()))
    assert item["status"] == "approved" and item["reviewed_by"] is not None
    assert (
        doctor_client.put(path, json={**data, "version": item["version"]}).status_code
        == 409
    )
    assert (
        doctor_client.delete(path, params={"version": item["version"] - 1}).status_code
        == 409
    )
    assert (
        doctor_client.delete(path, params={"version": item["version"]}).json()["status"]
        == "retired"
    )
    with Session(test_engine) as db:
        assert list_approved_remedy_relationships(db) == []
        events = db.scalars(
            select(AuditEvent)
            .where(
                AuditEvent.resource_type == "health_issue_remedy",
                AuditEvent.resource_id == item["id"],
            )
            .order_by(AuditEvent.occurred_at)
        ).all()
        assert [event.action for event in events] == [
            "health_issue_remedy.create",
            "health_issue_remedy.update",
            "health_issue_remedy.submit",
            "health_issue_remedy.reject",
            "health_issue_remedy.submit",
            "health_issue_remedy.approve",
            "health_issue_remedy.retire",
        ]


@pytest.mark.parametrize(
    ("first", "opposite"), [("helps", "avoid"), ("avoid", "helps")]
)
def test_conflicts_visible_and_approved_contradictions_blocked(
    doctor_client, relationship_payload, test_engine, first, opposite
):
    def values(kind):
        return {
            **relationship_payload,
            "relationship_type": kind,
            "limitations": "Synthetic restriction" if kind == "avoid" else None,
        }

    a = create_link(doctor_client, values(first))
    b = create_link(doctor_client, values(opposite))
    assert doctor_client.get(f"{BASE}/{a['id']}/conflicts").json()[0]["id"] == b["id"]
    a = approve(doctor_client, submit(doctor_client, a))
    b = submit(doctor_client, b)
    conflicts = doctor_client.get(f"{BASE}/{b['id']}/conflicts").json()
    assert any(x["id"] == a["id"] and x["status"] == "approved" for x in conflicts)
    response = doctor_client.post(
        f"{BASE}/{b['id']}/approve", json={"version": b["version"], "notes": "Reviewed"}
    )
    assert response.status_code == 409
    assert doctor_client.get(f"{BASE}/{b['id']}").json()["status"] == "in_review"
    with Session(test_engine) as db:
        assert [str(x.id) for x in list_approved_remedy_relationships(db)] == [a["id"]]


def test_draft_conflict_does_not_block_and_caution_allowed(
    doctor_client, relationship_payload
):
    helps = create_link(doctor_client, relationship_payload)
    avoid = create_link(
        doctor_client,
        {**relationship_payload, "relationship_type": "avoid", "limitations": "Avoid"},
    )
    caution = create_link(
        doctor_client,
        {
            **relationship_payload,
            "relationship_type": "caution",
            "limitations": "Caution",
        },
    )
    helps = approve(doctor_client, submit(doctor_client, helps))
    caution = approve(doctor_client, submit(doctor_client, caution))
    assert helps["status"] == caution["status"] == "approved"
    assert (
        doctor_client.get(f"{BASE}/{avoid['id']}/conflicts").json()[0]["id"]
        == helps["id"]
    )


def test_approved_retrieval_requires_current_parent_approval(
    doctor_client, relationship_payload, test_engine
):
    item = approve(
        doctor_client,
        submit(doctor_client, create_link(doctor_client, relationship_payload)),
    )
    with Session(test_engine) as db:
        assert [
            str(record.id)
            for record in list_approved_remedy_relationships(
                db, health_issue_id=uuid.UUID(relationship_payload["health_issue_id"])
            )
        ] == [item["id"]]
        remedy = db.get(Remedy, uuid.UUID(relationship_payload["remedy_id"]))
        remedy.status = "retired"
        db.commit()
        assert list_approved_remedy_relationships(db) == []


def test_unapproved_parent_cannot_approve_relationship(
    doctor_client, relationship_payload
):
    remedy_id = create_concept(doctor_client, kind="remedy", name="Unapproved remedy")
    response = doctor_client.post(
        "/api/admin/remedies",
        json={
            "concept_id": remedy_id,
            "description": "Draft",
            "source_reference": "Source",
        },
    )
    assert response.status_code == 201
    item = submit(
        doctor_client,
        create_link(doctor_client, {**relationship_payload, "remedy_id": remedy_id}),
    )
    assert (
        doctor_client.post(
            f"{BASE}/{item['id']}/approve",
            json={"version": item["version"], "notes": "Reviewed"},
        ).status_code
        == 409
    )


def test_authentication_and_csrf(doctor_client, relationship_payload):
    headers = {"X-CSRF-Token": "invalid"}
    assert (
        doctor_client.post(BASE, json=relationship_payload, headers=headers).status_code
        == 403
    )
    item = create_link(doctor_client, relationship_payload)
    path = f"{BASE}/{item['id']}"
    update = {
        k: v
        for k, v in relationship_payload.items()
        if k not in ("health_issue_id", "remedy_id")
    }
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
    assert (
        doctor_client.get(BASE).status_code == 401
        and doctor_client.get(PAGE).status_code == 401
    )


def test_audit_failure_rolls_back_create(
    doctor_client, relationship_payload, test_engine, monkeypatch
):
    def fail(*args, **kwargs):
        raise RuntimeError("audit failed")

    monkeypatch.setattr(
        "app.services.admin.relationships.health_issue_remedies.record_audit_event",
        fail,
    )
    with pytest.raises(RuntimeError, match="audit failed"):
        doctor_client.post(BASE, json=relationship_payload)
    with Session(test_engine) as db:
        assert db.scalars(select(HealthIssueRemedy)).all() == []


def test_draft_conflicts_are_visible_in_admin_page(doctor_client, relationship_payload):
    first = create_link(doctor_client, relationship_payload)
    other = create_link(
        doctor_client,
        {
            **relationship_payload,
            "relationship_type": "avoid",
            "limitations": "Synthetic restriction",
        },
    )
    page = doctor_client.get(PAGE)
    assert page.status_code == 200
    assert "Check Conflicts" in page.text
    assert (
        doctor_client.get(f"{BASE}/{first['id']}/conflicts").json()[0]["id"]
        == other["id"]
    )


def test_missing_wrong_kind_and_same_endpoint_are_rejected(
    doctor_client, relationship_payload
):
    assert doctor_client.get(f"{BASE}/{uuid.uuid4()}").status_code == 404
    assert doctor_client.get(f"{BASE}/{uuid.uuid4()}/conflicts").status_code == 404
    assert (
        doctor_client.post(
            BASE, json={**relationship_payload, "remedy_id": str(uuid.uuid4())}
        ).status_code
        == 404
    )
    assert (
        doctor_client.post(
            BASE,
            json={
                **relationship_payload,
                "remedy_id": relationship_payload["health_issue_id"],
            },
        ).status_code
        == 422
    )
    other = create_concept(doctor_client, kind="product", name="Wrong concept type")
    assert (
        doctor_client.post(
            BASE, json={**relationship_payload, "remedy_id": other}
        ).status_code
        == 422
    )


def test_retired_conflict_does_not_block_approval(doctor_client, relationship_payload):
    helps = approve(
        doctor_client,
        submit(doctor_client, create_link(doctor_client, relationship_payload)),
    )
    avoidance = create_link(
        doctor_client,
        {**relationship_payload, "relationship_type": "avoid", "limitations": "Avoid"},
    )
    response = doctor_client.delete(
        f"{BASE}/{helps['id']}", params={"version": helps["version"]}
    )
    assert response.status_code == 200
    assert doctor_client.get(f"{BASE}/{avoidance['id']}/conflicts").json() == []
    assert (
        approve(doctor_client, submit(doctor_client, avoidance))["status"] == "approved"
    )


@pytest.mark.parametrize(
    "fields",
    [
        {"status": "unknown"},
        {"version": 0},
        {"relationship_type": "avoid", "limitations": None},
        {"status": "approved", "reviewed_by": None, "reviewed_at": None},
        {"source_reference": " "},
    ],
)
def test_database_constraints_reject_invalid_records(
    doctor_client, relationship_payload, test_engine, fields
):
    item = create_link(doctor_client, relationship_payload)
    with Session(test_engine) as db:
        record = db.get(HealthIssueRemedy, uuid.UUID(item["id"]))
        for field, value in fields.items():
            setattr(record, field, value)
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()
        record = db.get(HealthIssueRemedy, uuid.UUID(item["id"]))
        assert record.status == "draft" and record.version == 1
