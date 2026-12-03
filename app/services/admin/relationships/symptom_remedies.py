"""Symptom remedy relationship service."""

from functools import partial

from app.services import relationship_service

create_relationship = partial(relationship_service.create_relationship, kind="remedy")
update_relationship = partial(relationship_service.update_relationship, kind="remedy")
require_relationship = partial(relationship_service.require_relationship, kind="remedy")
serialize_relationship = partial(
    relationship_service.serialize_relationship, kind="remedy"
)
transition_relationship = partial(
    relationship_service.transition_relationship, kind="remedy"
)
search_entity_options = relationship_service.search_entity_options
