"""Validate an asserted graph with SHACL independently of storage."""
from modules.knowledge.ontology.model.status import ValidationReport, ValidationStatus


def run_shacl(ontology, asserted, shapes) -> ValidationReport:
    """Validate only ``ontology + asserted``; inferred/federation stay out."""
    try:
        from pyshacl import validate
    except (ImportError, ModuleNotFoundError):
        return ValidationReport(ValidationStatus.NOT_RUN, ("DEPENDENCY_MISSING: pyshacl",))
    from rdflib import Graph
    data = Graph()
    for triple in ontology:
        data.add(triple)
    for triple in asserted:
        data.add(triple)
    conforms, _, report_text = validate(data, shacl_graph=shapes, inference="none", abort_on_first=False)
    lines = tuple(sorted(str(report_text).splitlines()))
    if not conforms:
        return ValidationReport(ValidationStatus.FAIL, lines or ("SHACL 未通过",))
    return ValidationReport(ValidationStatus.PASS, ("SHACL 通过",))
