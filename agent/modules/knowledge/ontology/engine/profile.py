"""Compatibility re-export; Profile parsing belongs to the Model contract."""
from modules.knowledge.ontology.model.profile import *  # noqa: F401,F403
from modules.knowledge.ontology.model.profile import (  # noqa: F401
    OntologyProfile,
    parse_ontology_profile,
    render_ontology_profile,
    _schema,
    _scoped_prefixes,
    _type_records,
)
