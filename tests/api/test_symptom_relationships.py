"""Phase 15 symptom relationship API and repository tests."""

import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.admin.audit import AuditEvent
from app.models.admin.medical_concepts.catalog_entities import Product, Remedy
from app.models.admin.medical_concepts.clinical_entities import Symptom
from app.models.admin.medical_concepts.concept import MedicalConcept
from app.models.admin.relationships import SymptomProduct, SymptomRemedy
from app.repositories.relationships import (
    list_approved_symptom_products,
    list_approved_symptom_remedies,
    list_symptom_product_negative_constraints,
)
from tests.api.medical_concepts.test_health_issues import create_concept, create_record
from tests.api.test_health_issue_symptoms import approve_entity


@pytest.fixture(params=["product", "remedy"])
def setup_relationship(request, doctor_client):
    kind = request.param
    section = "products" if kind == "product" else "remedies"
    symptom_id = create_concept(doctor_client, kind="symptom", name="Synthetic symptom")
    target_id = create_concept(doctor_client, kind=kind, name=f"Synthetic {kind}")
    create_record(doctor_client, "symptoms", symptom_id)
    result = doctor_client.post(
        f"/api/admin/{section}",
        json={
            "concept_id": target_id,
            "description": "Synthetic catalog record",
            "source_reference": "Synthetic source",
        },
    )
    assert result.status_code == 201, result.text
    approve_entity(doctor_client, "symptoms", symptom_id)
    approve_entity(doctor_client, section, target_id)
    data = {
        "symptom_id": symptom_id,
        f"{kind}_id": target_id,
        "relationship_type": "intended_use" if kind == "product" else "helps",
        "qualifier": "Synthetic qualifier",
        "applicability": "Synthetic applicability",
        "source_reference": "Synthetic reference",
        "evidence_notes": "Synthetic evidence",
    }
    if kind == "product":
        data.update(
            {
                "intended_use": "Synthetic intended use",
                "region": "Canada",
                "formulation": "Capsule",
            }
        )
    return kind, section, f"/api/admin/relationships/symptom-{section}", data


def create_link(client, base, data):
    response = client.post(base, json=data)
    assert response.status_code == 201, response.text
    return response.json()


def submit(client, base, item):
    response = client.post(
        f"{base}/{item['id']}/submit", json={"version": item["version"]}
    )
    assert response.status_code == 200, response.text
    return response.json()


def approve(client, base, item):
    response = client.post(
        f"{base}/{item['id']}/approve",
        json={"version": item["version"], "notes": "Synthetic review"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_pages_and_reciprocal_browsing(doctor_client, setup_relationship):
    kind, section, base, data = setup_relationship
    page = doctor_client.get(f"/admin/relationships/symptom-{section}")
    assert page.status_code == 200, page.text
    assert (
        "Symptom Products" if kind == "product" else "Symptom Remedies"
    ) in page.text
    assert f'data-api="{base}"' in page.text
    assert "no-store" in page.headers["cache-control"]
    item = create_link(doctor_client, base, data)
    assert (
        item["symptom_name"] == "Synthetic symptom"
        and item[f"{kind}_name"] == f"Synthetic {kind}"
    )
    assert (
        item["qualifier"] == "Synthetic qualifier"
        and item["direction"] == f"symptom_to_{kind}"
    )
    assert doctor_client.get(f"{base}/{item['id']}").json() == item
    for filter_ in (
        {"symptom_id": data["symptom_id"]},
        {f"{kind}_id": data[f"{kind}_id"]},
    ):
        result = doctor_client.get(base, params=filter_)
        assert result.status_code == 200 and [
            x["id"] for x in result.json()["items"]
        ] == [item["id"]]
        html = doctor_client.get(
            f"/admin/relationships/symptom-{section}", params=filter_
        )
        assert html.status_code == 200 and item["symptom_name"] in html.text
    for endpoint in ("symptom", kind):
        options = doctor_client.get(
            f"{base}/entity-options", params={"kind": endpoint, "q": "Synthetic"}
        )
        assert options.status_code == 200 and len(options.json()) == 1


def test_lifecycle_version_conflict_and_audit(
    doctor_client, setup_relationship, test_engine
):
    kind, _, base, data = setup_relationship
    item = create_link(doctor_client, base, data)
    assert doctor_client.post(base, json=data).status_code == 409
    path = f"{base}/{item['id']}"
    editable = {k: v for k, v in data.items() if k not in ("symptom_id", f"{kind}_id")}
    response = doctor_client.put(
        path, json={**editable, "version": 1, "applicability": "Updated"}
    )
    assert response.status_code == 200 and response.json()["version"] == 2
    assert doctor_client.put(path, json={**editable, "version": 1}).status_code == 409
    item = submit(doctor_client, base, response.json())
    assert (
        doctor_client.post(
            f"{path}/approve", json={"version": item["version"]}
        ).status_code
        == 422
    )
    rejected = doctor_client.post(
        f"{path}/reject", json={"version": item["version"], "notes": "Needs revision"}
    )
    assert rejected.status_code == 200 and rejected.json()["status"] == "draft"
    item = approve(doctor_client, base, submit(doctor_client, base, rejected.json()))
    assert item["status"] == "approved" and item["reviewed_by"]
    assert (
        doctor_client.put(
            path, json={**editable, "version": item["version"]}
        ).status_code
        == 409
    )
    assert (
        doctor_client.delete(path, params={"version": item["version"] - 1}).status_code
        == 409
    )
    retired = doctor_client.delete(path, params={"version": item["version"]})
    assert retired.status_code == 200 and retired.json()["status"] == "retired"
    assert (
        doctor_client.post(
            f"{path}/submit", json={"version": retired.json()["version"]}
        ).status_code
        == 409
    )
    with Session(test_engine) as db:
        events = db.scalars(
            select(AuditEvent)
            .where(
                AuditEvent.resource_type == f"symptom_{kind}",
                AuditEvent.resource_id == item["id"],
            )
            .order_by(AuditEvent.occurred_at)
        ).all()
        assert [event.action for event in events] == [
            f"symptom_{kind}.{action}"
            for action in (
                "create",
                "update",
                "submit",
                "reject",
                "submit",
                "approve",
                "retire",
            )
        ]


def test_published_filter_and_retired_endpoint(
    doctor_client, setup_relationship, test_engine
):
    kind, _, base, data = setup_relationship
    item = create_link(doctor_client, base, data)
    assert (
        doctor_client.get(base, params={"published_only": "true"}).json()["total"] == 0
    )
    item = submit(doctor_client, base, item)
    assert (
        doctor_client.get(base, params={"published_only": "true"}).json()["total"] == 0
    )
    item = approve(doctor_client, base, item)
    params = {"published_only": "true", f"{kind}_id": data[f"{kind}_id"]}
    assert [
        x["id"] for x in doctor_client.get(base, params=params).json()["items"]
    ] == [item["id"]]
    query = (
        list_approved_symptom_products
        if kind == "product"
        else list_approved_symptom_remedies
    )
    with Session(test_engine) as db:
        assert [
            str(x.id) for x in query(db, symptom_id=uuid.UUID(data["symptom_id"]))
        ] == [item["id"]]
        endpoint = db.get(
            Product if kind == "product" else Remedy, uuid.UUID(data[f"{kind}_id"])
        )
        endpoint.status = "retired"
        db.commit()
        assert query(db) == []
    assert doctor_client.get(base, params=params).json()["total"] == 0


def test_unapproved_and_retired_symptom_excluded(
    doctor_client, setup_relationship, test_engine
):
    kind, _, base, data = setup_relationship
    item = approve(
        doctor_client,
        base,
        submit(doctor_client, base, create_link(doctor_client, base, data)),
    )
    query = (
        list_approved_symptom_products
        if kind == "product"
        else list_approved_symptom_remedies
    )
    with Session(test_engine) as db:
        symptom = db.get(Symptom, uuid.UUID(data["symptom_id"]))
        symptom.status = "draft"
        db.commit()
        assert query(db) == []
        symptom.status = "retired"
        db.commit()
        assert query(db) == []
    assert (
        doctor_client.get(base, params={"published_only": "true"}).json()["total"] == 0
    )
    assert doctor_client.get(f"{base}/{item['id']}").json()["status"] == "approved"


@pytest.mark.parametrize("reverse", [False, True])
def test_approved_opposing_claims_blocked(doctor_client, setup_relationship, reverse):
    kind, _, base, data = setup_relationship
    negative = "not_recommended" if kind == "product" else "avoid"
    negative_data = {
        **data,
        "relationship_type": negative,
        "limitations": "Synthetic restriction",
    }
    if kind == "product":
        negative_data.update(
            region="Other jurisdiction", formulation="Other formulation"
        )
    first, second = (negative_data, data) if reverse else (data, negative_data)
    existing = approve(
        doctor_client,
        base,
        submit(doctor_client, base, create_link(doctor_client, base, first)),
    )
    candidate = submit(doctor_client, base, create_link(doctor_client, base, second))
    response = doctor_client.post(
        f"{base}/{candidate['id']}/approve",
        json={"version": candidate["version"], "notes": "Review"},
    )
    assert (
        response.status_code == 409
        and doctor_client.get(f"{base}/{candidate['id']}").json()["status"]
        == "in_review"
    )
    assert existing["status"] == "approved"


def test_access_csrf_and_invalid_endpoints(doctor_client, setup_relationship):
    kind, section, base, data = setup_relationship
    headers = {"X-CSRF-Token": "invalid"}
    assert doctor_client.post(base, json=data, headers=headers).status_code == 403
    assert (
        doctor_client.post(
            base, json={**data, f"{kind}_id": str(uuid.uuid4())}
        ).status_code
        == 404
    )
    assert (
        doctor_client.post(
            base, json={**data, f"{kind}_id": data["symptom_id"]}
        ).status_code
        == 422
    )
    item = create_link(doctor_client, base, data)
    path = f"{base}/{item['id']}"
    update = {k: v for k, v in data.items() if k not in ("symptom_id", f"{kind}_id")}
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
    assert doctor_client.get(base).status_code == 401
    assert (
        doctor_client.get(f"/admin/relationships/symptom-{section}").status_code == 401
    )


def test_audit_failure_rolls_back(
    doctor_client, setup_relationship, test_engine, monkeypatch
):
    kind, _, base, data = setup_relationship

    def fail(*args, **kwargs):
        raise RuntimeError("audit failed")

    monkeypatch.setattr("app.services.relationship_service.record_audit_event", fail)
    with pytest.raises(RuntimeError, match="audit failed"):
        doctor_client.post(base, json=data)
    with Session(test_engine) as db:
        model = SymptomProduct if kind == "product" else SymptomRemedy
        assert db.scalars(select(model)).all() == []


@pytest.mark.parametrize("concept_side", ["symptom", "target"])
def test_published_requires_approved_parent_concepts(
    doctor_client, setup_relationship, test_engine, concept_side
):
    kind, _, base, data = setup_relationship
    approve(
        doctor_client,
        base,
        submit(doctor_client, base, create_link(doctor_client, base, data)),
    )
    concept_id = data["symptom_id" if concept_side == "symptom" else f"{kind}_id"]
    query = (
        list_approved_symptom_products
        if kind == "product"
        else list_approved_symptom_remedies
    )
    with Session(test_engine) as db:
        db.get(MedicalConcept, uuid.UUID(concept_id)).status = "retired"
        db.commit()
        assert query(db) == []
    assert (
        doctor_client.get(base, params={"published_only": "true"}).json()["total"] == 0
    )


@pytest.mark.parametrize("endpoint_side", ["symptom", "target"])
def test_approval_requires_approved_linked_entities(
    doctor_client, setup_relationship, test_engine, endpoint_side
):
    kind, _, base, data = setup_relationship
    item = submit(doctor_client, base, create_link(doctor_client, base, data))
    model = (
        Symptom
        if endpoint_side == "symptom"
        else (Product if kind == "product" else Remedy)
    )
    endpoint_id = data["symptom_id" if endpoint_side == "symptom" else f"{kind}_id"]
    with Session(test_engine) as db:
        db.get(model, uuid.UUID(endpoint_id)).status = "draft"
        db.commit()
    response = doctor_client.post(
        f"{base}/{item['id']}/approve",
        json={"version": item["version"], "notes": "Synthetic review"},
    )
    assert response.status_code == 409
    assert doctor_client.get(f"{base}/{item['id']}").json()["status"] == "in_review"


@pytest.mark.parametrize(
    "changes",
    [
        {"status": "unknown"},
        {"version": 0},
        {"applicability": "  "},
        {"status": "approved"},
    ],
)
def test_database_rejects_invalid_relationship_state(
    doctor_client, setup_relationship, test_engine, changes
):
    kind, _, base, data = setup_relationship
    item = create_link(doctor_client, base, data)
    model = SymptomProduct if kind == "product" else SymptomRemedy
    with Session(test_engine) as db:
        relationship = db.get(model, uuid.UUID(item["id"]))
        for field, value in changes.items():
            setattr(relationship, field, value)
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()


def test_database_requires_restriction_limitations(
    doctor_client, setup_relationship, test_engine
):
    kind, _, base, data = setup_relationship
    item = create_link(doctor_client, base, data)
    model = SymptomProduct if kind == "product" else SymptomRemedy
    with Session(test_engine) as db:
        relationship = db.get(model, uuid.UUID(item["id"]))
        relationship.relationship_type = "conditional" if kind == "product" else "avoid"
        relationship.limitations = None
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()


def test_approved_product_negative_restriction_retained(
    doctor_client, setup_relationship, test_engine
):
    kind, _, base, data = setup_relationship
    if kind != "product":
        pytest.skip("Product-specific restriction query")
    item = create_link(
        doctor_client,
        base,
        {
            **data,
            "relationship_type": "conditional",
            "limitations": "Synthetic restriction",
        },
    )
    item = approve(doctor_client, base, submit(doctor_client, base, item))
    with Session(test_engine) as db:
        product_id = uuid.UUID(data["product_id"])
        db.get(Product, product_id).status = "retired"
        db.commit()
        assert list_approved_symptom_products(db) == []
        assert [
            str(x.id)
            for x in list_symptom_product_negative_constraints(
                db, symptom_id=uuid.UUID(data["symptom_id"]), product_id=product_id
            )
        ] == [item["id"]]
