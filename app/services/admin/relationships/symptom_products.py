"""Symptom product relationship service."""

from functools import partial

from app.services import relationship_service

create_relationship = partial(relationship_service.create_relationship, kind="product")
update_relationship = partial(relationship_service.update_relationship, kind="product")
require_relationship = partial(
    relationship_service.require_relationship, kind="product"
)
serialize_relationship = partial(
    relationship_service.serialize_relationship, kind="product"
)
transition_relationship = partial(
    relationship_service.transition_relationship, kind="product"
)
search_entity_options = relationship_service.search_entity_options
