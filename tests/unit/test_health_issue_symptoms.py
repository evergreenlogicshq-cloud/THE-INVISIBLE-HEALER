"""Phase 12 - Relationship service and repository tests."""

import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.base import Base
from app.models.admin.audit import AuditEvent
from app.models.admin.medical_concepts.clinical_entities import (
    HealthIssue,
    Symptom,
)
from app.models.admin.medical_concepts.concept import MedicalConcept
from app.repositories.relationships import (
    list_approved_relationships,
    list_relationships,
)
from app.schemas.medical_concepts.clinical_entities.common import (
    LifecycleRequest,
)
from app.schemas.relationships.health_issue_symptom import (
    HealthIssueSymptomCreate,
    HealthIssueSymptomUpdate,
)
from app.services.admin.medical_concepts.clinical_entities.common import (
    ClinicalEntityConflict,
    ClinicalEntityNotFound,
    ClinicalEntityValidationError,
)
from app.services.admin.relationships.health_issue_symptoms import (
    create_relationship,
    transition_relationship,
    update_relationship,
)


@pytest.fixture
def relationship_db(test_engine):
    Base.metadata.create_all(test_engine)

    try:
        with Session(test_engine) as db:
            yield db

    finally:
        Base.metadata.drop_all(test_engine)


@pytest.fixture
def actor_id():
    return uuid.uuid4()


def trace_id():
    return str(uuid.uuid4())


def make_entity(
    db,
    actor_id,
    *,
    kind,
    name,
    status="approved",
    concept_status="approved",
):
    concept = MedicalConcept(
        kind=kind,
        namespace="local",
        canonical_name=name,
        normalized_name=name.lower(),
        status=concept_status,
        created_by=actor_id,
        updated_by=actor_id,
    )

    db.add(concept)
    db.flush()

    model = HealthIssue if kind == "health_issue" else Symptom

    entity = model(
        concept_id=concept.id,
        description="Synthetic clinical test entity.",
        status=status,
        version=1,
        created_by=actor_id,
        updated_by=actor_id,
    )

    db.add(entity)
    db.commit()

    return entity


@pytest.fixture
def linked_entities(relationship_db, actor_id):
    health_issue = make_entity(
        relationship_db,
        actor_id,
        kind="health_issue",
        name="Synthetic Condition A",
    )

    symptom = make_entity(
        relationship_db,
        actor_id,
        kind="symptom",
        name="Synthetic Symptom A",
    )

    return health_issue, symptom


def relationship_data(
    health_issue,
    symptom,
    **overrides,
):
    payload = {
        "health_issue_id": health_issue.concept_id,
        "symptom_id": symptom.concept_id,
        "relationship_type": "associated",
        "strength": "moderate",
        "applicability": "Synthetic test context.",
        "source_reference": "Synthetic test reference.",
    }

    payload.update(overrides)

    return HealthIssueSymptomCreate(**payload)


def create_link(
    db,
    actor_id,
    health_issue,
    symptom,
):
    return create_relationship(
        db,
        data=relationship_data(
            health_issue,
            symptom,
        ),
        actor_id=actor_id,
        trace_id=trace_id(),
    )


def transition(
    db,
    actor_id,
    relationship,
    action,
    notes=None,
):
    return transition_relationship(
        db,
        relationship_id=relationship.id,
        action=action,
        data=LifecycleRequest(
            version=relationship.version,
            notes=notes,
        ),
        actor_id=actor_id,
        trace_id=trace_id(),
    )


# ============================================
# TEST 01 - CREATE DRAFT
# ============================================


def test_create_relationship(
    relationship_db,
    actor_id,
    linked_entities,
):
    health_issue, symptom = linked_entities

    relationship = create_link(
        relationship_db,
        actor_id,
        health_issue,
        symptom,
    )

    assert relationship.id is not None
    assert relationship.status == "draft"
    assert relationship.version == 1

    assert relationship.health_issue_id == health_issue.concept_id

    assert relationship.symptom_id == symptom.concept_id


# ============================================
# TEST 02 - DUPLICATE PREVENTION
# ============================================


def test_duplicate_relationship(
    relationship_db,
    actor_id,
    linked_entities,
):
    health_issue, symptom = linked_entities

    create_link(
        relationship_db,
        actor_id,
        health_issue,
        symptom,
    )

    with pytest.raises(ClinicalEntityConflict):
        create_link(
            relationship_db,
            actor_id,
            health_issue,
            symptom,
        )


# ============================================
# TEST 03 - MISSING ENTITY
# ============================================


def test_missing_entity(
    relationship_db,
    actor_id,
    linked_entities,
):
    health_issue, symptom = linked_entities

    data = relationship_data(
        health_issue,
        symptom,
        symptom_id=uuid.uuid4(),
    )

    with pytest.raises(ClinicalEntityNotFound):
        create_relationship(
            relationship_db,
            data=data,
            actor_id=actor_id,
            trace_id=trace_id(),
        )


# ============================================
# TEST 04 - WRONG ENTITY KIND
# ============================================


def test_wrong_entity_kind(
    relationship_db,
    actor_id,
    linked_entities,
):
    health_issue, symptom = linked_entities

    data = relationship_data(
        health_issue,
        symptom,
        health_issue_id=symptom.concept_id,
        symptom_id=health_issue.concept_id,
    )

    with pytest.raises(ClinicalEntityValidationError):
        create_relationship(
            relationship_db,
            data=data,
            actor_id=actor_id,
            trace_id=trace_id(),
        )


# ============================================
# TEST 05 - APPROVED FILTER AND SQL JOIN
# ============================================


def test_approved_relationship_filter(
    relationship_db,
    actor_id,
    linked_entities,
):
    health_issue, symptom = linked_entities

    relationship = create_link(
        relationship_db,
        actor_id,
        health_issue,
        symptom,
    )

    assert list_approved_relationships(relationship_db) == []

    relationship = transition(
        relationship_db,
        actor_id,
        relationship,
        "submit",
    )

    assert relationship.status == "in_review"

    assert list_approved_relationships(relationship_db) == []

    relationship = transition(
        relationship_db,
        actor_id,
        relationship,
        "approve",
        notes="Synthetic reviewer approval.",
    )

    assert relationship.status == "approved"

    results = list_approved_relationships(
        relationship_db,
        health_issue_id=health_issue.concept_id,
    )

    assert len(results) == 1

    assert results[0].id == relationship.id

    assert results[0].symptom.concept.canonical_name == "Synthetic Symptom A"

    reverse_results = list_approved_relationships(
        relationship_db,
        symptom_id=symptom.concept_id,
    )

    assert len(reverse_results) == 1

    assert (
        reverse_results[0].health_issue.concept.canonical_name
        == "Synthetic Condition A"
    )


# ============================================
# TEST 06 - UNAPPROVED ENDPOINT
# ============================================


def test_unapproved_endpoint_blocks_approval(
    relationship_db,
    actor_id,
    linked_entities,
):
    health_issue, symptom = linked_entities

    symptom.status = "draft"
    relationship_db.commit()

    relationship = create_link(
        relationship_db,
        actor_id,
        health_issue,
        symptom,
    )

    relationship = transition(
        relationship_db,
        actor_id,
        relationship,
        "submit",
    )

    with pytest.raises(ClinicalEntityConflict):
        transition(
            relationship_db,
            actor_id,
            relationship,
            "approve",
            notes="Synthetic review.",
        )


# ============================================
# TEST 07 - RETIRED ENDPOINT EXCLUSION
# ============================================


def test_retired_endpoint_excluded(
    relationship_db,
    actor_id,
    linked_entities,
):
    health_issue, symptom = linked_entities

    relationship = create_link(
        relationship_db,
        actor_id,
        health_issue,
        symptom,
    )

    relationship = transition(
        relationship_db,
        actor_id,
        relationship,
        "submit",
    )

    transition(
        relationship_db,
        actor_id,
        relationship,
        "approve",
        notes="Synthetic approval.",
    )

    assert len(list_approved_relationships(relationship_db)) == 1

    symptom.status = "retired"
    relationship_db.commit()

    assert list_approved_relationships(relationship_db) == []


# ============================================
# TEST 08 - VERSION CONTROL
# ============================================


def test_stale_version_rejected(
    relationship_db,
    actor_id,
    linked_entities,
):
    health_issue, symptom = linked_entities

    relationship = create_link(
        relationship_db,
        actor_id,
        health_issue,
        symptom,
    )

    data = HealthIssueSymptomUpdate(
        version=99,
        relationship_type="associated",
        applicability="Updated synthetic context.",
        source_reference="Synthetic source.",
    )

    with pytest.raises(ClinicalEntityConflict):
        update_relationship(
            relationship_db,
            relationship_id=relationship.id,
            data=data,
            actor_id=actor_id,
            trace_id=trace_id(),
        )


# ============================================
# TEST 09 - APPROVED RECORD IMMUTABILITY
# ============================================


def test_approved_relationship_cannot_be_edited(
    relationship_db,
    actor_id,
    linked_entities,
):
    health_issue, symptom = linked_entities

    relationship = create_link(
        relationship_db,
        actor_id,
        health_issue,
        symptom,
    )

    relationship = transition(
        relationship_db,
        actor_id,
        relationship,
        "submit",
    )

    relationship = transition(
        relationship_db,
        actor_id,
        relationship,
        "approve",
        notes="Synthetic approval.",
    )

    with pytest.raises(ClinicalEntityConflict):
        update_relationship(
            relationship_db,
            relationship_id=relationship.id,
            data=HealthIssueSymptomUpdate(
                version=relationship.version,
                applicability="Changed context.",
                source_reference="Changed source.",
            ),
            actor_id=actor_id,
            trace_id=trace_id(),
        )


# ============================================
# TEST 10 - AUDIT AND RETIREMENT
# ============================================


def test_relationship_audit_and_retirement(
    relationship_db,
    actor_id,
    linked_entities,
):
    health_issue, symptom = linked_entities

    relationship = create_link(
        relationship_db,
        actor_id,
        health_issue,
        symptom,
    )

    relationship = transition(
        relationship_db,
        actor_id,
        relationship,
        "submit",
    )

    relationship = transition(
        relationship_db,
        actor_id,
        relationship,
        "approve",
        notes="Synthetic approval.",
    )

    relationship = transition(
        relationship_db,
        actor_id,
        relationship,
        "retire",
    )

    assert relationship.status == "retired"
    assert relationship.retired_at is not None

    assert list_approved_relationships(relationship_db) == []

    events = relationship_db.scalars(
        select(AuditEvent).where(
            AuditEvent.resource_type == "health_issue_symptom",
            AuditEvent.resource_id == str(relationship.id),
        )
    ).all()

    assert {event.action for event in events} == {
        "health_issue_symptom.create",
        "health_issue_symptom.submit",
        "health_issue_symptom.approve",
        "health_issue_symptom.retire",
    }

    assert all(event.actor_id == actor_id for event in events)


# ============================================
# TEST 11 - ADMIN FILTERING
# ============================================


def test_admin_relationship_filters(
    relationship_db,
    actor_id,
    linked_entities,
):
    health_issue, symptom = linked_entities

    create_link(
        relationship_db,
        actor_id,
        health_issue,
        symptom,
    )

    items, total = list_relationships(
        relationship_db,
        query="Synthetic Symptom",
        relationship_status="draft",
    )

    assert total == 1
    assert len(items) == 1

    items, total = list_relationships(
        relationship_db,
        relationship_status="approved",
    )

    assert total == 0
    assert items == []
