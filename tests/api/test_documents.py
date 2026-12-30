"""Phase 17 - Protected document registry acceptance tests."""

import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.admin.audit import AuditEvent
from app.models.admin.documents import Document, DocumentVersion
from tests.api.conftest import extract_csrf_token

BASE = "/api/admin/documents"

PAYLOAD = {
    "title": "Synthetic clinical guideline",
    "author": "Synthetic author",
    "publisher": "Synthetic publisher",
    "edition": "First",
    "jurisdiction": "Canada",
    "effective_date": "2026-01-01",
    "review_date": "2027-01-01",
    "source_reference": "Synthetic source",
}


def create_document(client):

    response = client.post(
        BASE,
        json=PAYLOAD,
    )

    assert response.status_code == 201, response.text

    return response.json()


# ============================================
# TEST 01 - CREATE AND READ DOCUMENT
# ============================================


def test_create_and_read_document(doctor_client):

    doc = create_document(doctor_client)

    assert doc["status"] == "active"
    assert len(doc["versions"]) == 1

    first = doc["versions"][0]

    assert first["version"] == 1
    assert first["status"] == "draft"
    assert first["supersedes_id"] is None
    assert first["author"] == PAYLOAD["author"]

    response = doctor_client.get(
        BASE,
        params={"q": "Synthetic"},
    )

    assert response.status_code == 200

    assert any(item["id"] == doc["id"] for item in response.json())

    response = doctor_client.get(f"{BASE}/{doc['id']}")

    assert response.json() == doc


# ============================================
# TEST 02 - VERSION IMMUTABILITY AND HISTORY
# ============================================


def test_new_version_preserves_original(
    doctor_client,
):

    doc = create_document(doctor_client)

    first = doc["versions"][0]

    payload = {
        **PAYLOAD,
        "edition": "Second",
        "supersedes_id": first["id"],
    }

    response = doctor_client.post(
        f"{BASE}/{doc['id']}/versions",
        json=payload,
    )

    assert response.status_code == 201, response.text

    second, old = response.json()["versions"]

    assert second["version"] == 2
    assert second["supersedes_id"] == first["id"]
    assert second["status"] == "draft"

    assert old["status"] == "superseded"
    assert old["edition"] == "First"

    assert second["edition"] == "Second"

    exact = doctor_client.get(f"{BASE}/{doc['id']}/versions/{first['id']}")

    assert exact.status_code == 200

    assert exact.json() == old

    # Old/stale version cannot be replaced again.

    response = doctor_client.put(
        f"{BASE}/{doc['id']}",
        json=payload,
    )

    assert response.status_code == 409


# ============================================
# TEST 03 - CROSS-DOCUMENT VERSION GUARD
# ============================================


def test_cross_document_version_rejected(
    doctor_client,
):

    one = create_document(doctor_client)

    two = create_document(doctor_client)

    foreign = one["versions"][0]["id"]

    response = doctor_client.put(
        f"{BASE}/{two['id']}",
        json={
            **PAYLOAD,
            "supersedes_id": foreign,
        },
    )

    assert response.status_code == 409

    response = doctor_client.get(f"{BASE}/{two['id']}/versions/{foreign}")

    assert response.status_code == 404


# ============================================
# TEST 04 - ARCHIVAL PRESERVES HISTORY
# ============================================


def test_archive_preserves_history(doctor_client):

    doc = create_document(doctor_client)

    first = doc["versions"][0]

    response = doctor_client.delete(
        f"{BASE}/{doc['id']}",
        params={"expected_version_id": first["id"]},
    )

    assert response.status_code == 204

    archived = doctor_client.get(f"{BASE}/{doc['id']}").json()

    assert archived["status"] == "archived"

    assert archived["archived_at"] is not None

    assert archived["versions"] == doc["versions"]

    response = doctor_client.put(
        f"{BASE}/{doc['id']}",
        json={
            **PAYLOAD,
            "supersedes_id": first["id"],
        },
    )

    assert response.status_code == 409


# ============================================
# TEST 05 - VALIDATION AND CSRF
# ============================================


def test_validation_and_csrf(doctor_client):

    response = doctor_client.post(
        BASE,
        json={
            **PAYLOAD,
            "title": "   ",
        },
    )

    assert response.status_code == 422

    # The caller cannot manually publish a source.

    response = doctor_client.post(
        BASE,
        json={
            **PAYLOAD,
            "status": "published",
        },
    )

    assert response.status_code == 422

    response = doctor_client.post(
        BASE,
        json={
            **PAYLOAD,
            "effective_date": "invalid",
        },
    )

    assert response.status_code == 422

    response = doctor_client.post(
        BASE,
        json=PAYLOAD,
        headers={
            "X-CSRF-Token": "invalid",
        },
    )

    assert response.status_code == 403

    response = doctor_client.get(f"{BASE}/{uuid.uuid4()}")

    assert response.status_code == 404


# ============================================
# TEST 06 - ADMIN PAGE
# ============================================


def test_documents_page(doctor_client):

    response = doctor_client.get("/admin/documents")

    assert response.status_code == 200

    assert "document-manager" in response.text

    assert extract_csrf_token(response.text)


# ============================================
# TEST 07 - AUTHENTICATION REQUIRED
# ============================================


def test_unauthenticated_documents(
    doctor_client,
):

    doctor_client.cookies.clear()

    response = doctor_client.get(BASE)

    assert response.status_code == 401
    assert doctor_client.get("/admin/documents").status_code == 401


def test_navigation_dashboard_and_cache_headers(doctor_client):
    page = doctor_client.get("/admin/documents")
    assert 'href="http://testserver/admin/documents"' in page.text
    assert 'aria-current="page"' in page.text
    assert "no-store" in page.headers["cache-control"]
    dashboard = doctor_client.get("/admin")
    assert dashboard.status_code == 200
    assert "Open registry" in dashboard.text
    assert (
        "Register source metadata and browse immutable document versions."
        in dashboard.text
    )
    doc = create_document(doctor_client)
    for path in (
        BASE,
        f"{BASE}/{doc['id']}",
        f"{BASE}/{doc['id']}/versions/{doc['versions'][0]['id']}",
    ):
        assert "no-store" in doctor_client.get(path).headers["cache-control"]


def test_three_versions_and_stale_archive(doctor_client):
    doc = create_document(doctor_client)
    first = doc["versions"][0]
    response = doctor_client.put(
        f"{BASE}/{doc['id']}",
        json={
            **PAYLOAD,
            "title": "Second title",
            "edition": "Second",
            "supersedes_id": first["id"],
        },
    )
    assert response.status_code == 200
    second = response.json()["versions"][0]
    assert (
        doctor_client.delete(
            f"{BASE}/{doc['id']}", params={"expected_version_id": first["id"]}
        ).status_code
        == 409
    )
    response = doctor_client.post(
        f"{BASE}/{doc['id']}/versions",
        json={
            **PAYLOAD,
            "title": "Third title",
            "edition": "Third",
            "supersedes_id": second["id"],
        },
    )
    assert response.status_code == 201
    result = response.json()
    assert result["title"] == "Third title"
    assert [v["version"] for v in result["versions"]] == [3, 2, 1]
    assert [v["status"] for v in result["versions"]] == [
        "draft",
        "superseded",
        "superseded",
    ]
    assert [v["edition"] for v in result["versions"]] == ["Third", "Second", "First"]
    assert result["versions"][0]["supersedes_id"] == second["id"]


def test_search_status_and_optional_metadata(doctor_client):
    response = doctor_client.post(
        BASE, json={"title": "  A% Source  ", "author": "   "}
    )
    assert response.status_code == 201
    doc = response.json()
    assert doc["title"] == "A% Source"
    assert doc["versions"][0]["author"] is None
    create_document(doctor_client)
    assert [
        item["id"] for item in doctor_client.get(BASE, params={"q": "%"}).json()
    ] == [doc["id"]]
    assert len(doctor_client.get(BASE, params={"limit": 1}).json()) == 1
    assert (
        doctor_client.delete(
            f"{BASE}/{doc['id']}",
            params={"expected_version_id": doc["versions"][0]["id"]},
        ).status_code
        == 204
    )
    assert [
        item["id"]
        for item in doctor_client.get(BASE, params={"status": "archived"}).json()
    ] == [doc["id"]]
    assert doctor_client.get(BASE, params={"status": "published"}).status_code == 422


def test_all_mutations_require_csrf(doctor_client):
    doc = create_document(doctor_client)
    version = doc["versions"][0]["id"]
    payload = {**PAYLOAD, "supersedes_id": version}
    headers = {"X-CSRF-Token": "invalid"}
    assert (
        doctor_client.put(
            f"{BASE}/{doc['id']}", json=payload, headers=headers
        ).status_code
        == 403
    )
    assert (
        doctor_client.post(
            f"{BASE}/{doc['id']}/versions", json=payload, headers=headers
        ).status_code
        == 403
    )
    assert (
        doctor_client.delete(
            f"{BASE}/{doc['id']}",
            params={"expected_version_id": version},
            headers=headers,
        ).status_code
        == 403
    )
    assert doctor_client.get(f"{BASE}/{doc['id']}").json() == doc


def test_audit_events_for_create_version_and_archive(doctor_client, test_engine):
    doc = create_document(doctor_client)
    first = doc["versions"][0]["id"]
    updated = doctor_client.put(
        f"{BASE}/{doc['id']}", json={**PAYLOAD, "supersedes_id": first}
    ).json()
    second = updated["versions"][0]["id"]
    assert (
        doctor_client.delete(
            f"{BASE}/{doc['id']}", params={"expected_version_id": second}
        ).status_code
        == 204
    )
    with Session(test_engine) as db:
        events = db.scalars(
            select(AuditEvent)
            .where(AuditEvent.action.like("document.%"))
            .order_by(AuditEvent.occurred_at)
        ).all()
        assert [event.action for event in events] == [
            "document.create",
            "document.supersede",
            "document.create_version",
            "document.archive",
        ]
        assert [event.resource_id for event in events] == [
            first,
            first,
            second,
            doc["id"],
        ]


def test_database_rejects_invalid_version_lineage(doctor_client, test_engine):
    first = create_document(doctor_client)
    other = create_document(doctor_client)
    with test_engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA foreign_keys=ON")
    with Session(test_engine) as db:
        invalid = DocumentVersion(
            document_id=uuid.UUID(first["id"]),
            version=2,
            supersedes_id=uuid.UUID(other["versions"][0]["id"]),
            title="Synthetic title",
            created_by=uuid.uuid4(),
        )
        db.add(invalid)
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()
        duplicate = DocumentVersion(
            document_id=uuid.UUID(first["id"]),
            version=1,
            title="Duplicate version",
            created_by=uuid.uuid4(),
        )
        db.add(duplicate)
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()


@pytest.mark.parametrize("action", ["create", "version", "archive"])
def test_audit_failure_rolls_back_document_changes(
    doctor_client, test_engine, monkeypatch, action
):
    doc = None if action == "create" else create_document(doctor_client)

    def fail(*args, **kwargs):
        raise RuntimeError("audit failure")

    monkeypatch.setattr("app.services.admin.documents.record_audit_event", fail)
    with pytest.raises(RuntimeError, match="audit failure"):
        if action == "create":
            doctor_client.post(BASE, json=PAYLOAD)
        elif action == "version":
            doctor_client.put(
                f"{BASE}/{doc['id']}",
                json={**PAYLOAD, "supersedes_id": doc["versions"][0]["id"]},
            )
        else:
            doctor_client.delete(
                f"{BASE}/{doc['id']}",
                params={"expected_version_id": doc["versions"][0]["id"]},
            )
    with Session(test_engine) as db:
        documents = db.scalars(select(Document)).all()
        versions = db.scalars(select(DocumentVersion)).all()
        if action == "create":
            assert not documents and not versions
        else:
            assert len(documents) == len(versions) == 1
            assert documents[0].status == "active"
            assert versions[0].status == "draft"
