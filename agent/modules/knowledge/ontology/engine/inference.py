"""OWL-RL inference, irreducible premises, and closure consistency."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping, Sequence

from rdflib import Graph, Namespace, URIRef
from rdflib.namespace import OWL, RDF, RDFS

SH = Namespace("http://www.w3.org/ns/shacl#")

try:  # Keep import failures diagnosable by the pipeline's dependency gate.
    from owlrl import DeductiveClosure, OWLRL_Semantics
except ImportError:  # pragma: no cover - exercised through pipeline dependency gate
    DeductiveClosure = None  # type: ignore[assignment]
    OWLRL_Semantics = None  # type: ignore[assignment]

from modules.knowledge.ontology.model.terms import Source, unique_sources
from .provenance import InferenceRecord, union_sources
from modules.knowledge.ontology.model.status import ValidationReport, ValidationStatus, aggregate_status

Triple = tuple


class InferenceError(RuntimeError):
    """Raised when an inferred edge has no usable asserted premise set."""


@dataclass(frozen=True)
class InferredResult:
    status: ValidationStatus
    graph: Graph
    provenance: tuple[InferenceRecord, ...] = ()
    messages: tuple[str, ...] = ()

    @property
    def inferred(self) -> Graph:
        return self.graph


def _closure(graph: Graph) -> Graph:
    if DeductiveClosure is None or OWLRL_Semantics is None:
        raise InferenceError("owlrl 未安装")
    target = Graph()
    for triple in graph:
        target.add(triple)
    DeductiveClosure(OWLRL_Semantics, rdfs_closure=False).expand(target)
    return target


def _key(triple: Triple) -> str:
    return triple[0].n3() + " " + triple[1].n3() + " " + triple[2].n3()


def _asserted_entity_nodes(asserted: Graph, ontology: Graph) -> set:
    classes = {subject for subject, predicate, obj in ontology if predicate == RDF.type and obj in {RDFS.Class, OWL.Class}}
    return {subject for subject, predicate, obj in asserted if predicate == RDF.type and subject not in classes}


def _relevant_ontology(ontology: Graph, asserted: Graph) -> set[Triple]:
    """Preserve the complete property/class support neighbourhood for OWL-RL.

    A property occurrence is a seed, not just a predicate.  This is important
    for inverse/domain/range/sub-property axioms: those triples have the
    property in subject position, so pruning by asserted predicates alone
    silently loses them.
    """
    terms = set()
    properties = set()
    for subject, predicate, obj in asserted:
        if subject is not None:
            terms.add(subject)
        if obj is not None:
            terms.add(obj)
        if predicate not in {RDF.type, RDFS.subClassOf, RDFS.subPropertyOf, RDFS.domain, RDFS.range}:
            properties.add(predicate)
    relevant: set[Triple] = set()
    property_links = {
        OWL.inverseOf,
        OWL.equivalentProperty,
        RDFS.subPropertyOf,
        RDFS.domain,
        RDFS.range,
    }
    changed = True
    while changed:
        changed = False
        for triple in ontology:
            subject, predicate, obj = triple
            if triple in relevant:
                continue
            # SHACL constraints are shapes, not OWL-RL TBox axioms.  Feeding them
            # into the closure both pollutes inference and makes the full-repo
            # closure pathologically slow, so they are excluded at the boundary.
            if str(predicate).startswith(str(SH)):
                continue
            if subject in terms or obj in terms or subject in properties or obj in properties:
                relevant.add(triple)
                terms.add(subject)
                terms.add(obj)
                if predicate in property_links:
                    properties.add(subject)
                    properties.add(obj)
                changed = True
    return relevant


def _abox_inferred(ontology: Graph, asserted: Graph) -> set[Triple]:
    relevant_ontology = _relevant_ontology(ontology, asserted)
    base = set(relevant_ontology) | set(asserted)
    closure = set(_closure(_graph_union(_graph_from_set(relevant_ontology), asserted)))
    terms = _asserted_entity_nodes(asserted, ontology)
    result = set()
    for triple in closure - base:
        subject, predicate, obj = triple
        if predicate == OWL.sameAs and subject == obj:
            continue
        if subject in terms or obj in terms:
            # Avoid schema-only axioms and blank-node bookkeeping in the ABox view.
            result.add(triple)
    return result

def _graph_from_set(triples: Iterable[Triple]) -> Graph:
    graph = Graph()
    for triple in triples:
        graph.add(triple)
    return graph


def _graph_union(ontology: Graph, asserted: Graph) -> Graph:
    graph = Graph()
    for triple in ontology:
        graph.add(triple)
    for triple in asserted:
        graph.add(triple)
    return graph


def _support_scope(target: Triple, asserted: Graph, ontology: Graph) -> set[Triple]:
    universe = set(asserted) | set(ontology)
    terms = set(target)
    relevant = set()
    changed = True
    # Retain the connected support neighbourhood, then let deterministic deletion
    # remove labels and unrelated axioms.  This is deliberately not a path guess.
    while changed:
        changed = False
        for triple in sorted(universe, key=_key):
            subject, _predicate, obj = triple
            if subject in terms or obj in relevant or subject in relevant or obj in terms:
                if triple not in relevant:
                    relevant.add(triple)
                    terms.add(subject)
                    terms.add(obj)
                    changed = True
    return relevant


def _reachable(start: set, goal: object, link: object, triples: set) -> bool:
    """Bounded reachability over a single predicate link (no cycle blowup)."""
    frontier = set(start)
    seen: set = set()
    while frontier:
        current = frontier.pop()
        if current == goal:
            return True
        if current in seen:
            continue
        seen.add(current)
        for source, relation, candidate in triples:
            if relation == link and source == current and candidate not in seen:
                frontier.add(candidate)
    return False


def _entails_rules(premises: Iterable[Triple], target: Triple) -> bool:
    """Fallback bounded rule checker used only when closure is unavailable."""
    triples = set(premises)
    if target in triples:
        return True
    subject, predicate, obj = target

    if predicate == RDF.type:
        classes = {candidate for source, relation, candidate in triples if source == subject and relation == RDF.type}
        if _reachable(classes, obj, RDFS.subClassOf, triples):
            return True

    if predicate == RDFS.subClassOf:
        if _reachable({subject}, obj, RDFS.subClassOf, triples):
            return True

    for source, relation, candidate in triples:
        if relation == RDFS.domain and candidate == obj:
            if any(s == subject and p == source for s, p, _o in triples):
                return True
        if relation == RDFS.range and candidate == obj:
            if any(o == subject and p == source for _s, p, o in triples):
                return True
        if relation == RDFS.subPropertyOf and candidate == predicate:
            if (subject, source, obj) in triples:
                return True
        if relation == OWL.inverseOf:
            if source == predicate and (obj, candidate, subject) in triples:
                return True
            if candidate == predicate and (obj, source, subject) in triples:
                return True

    return False


def _entails(premises: Iterable[Triple], target: Triple) -> bool:
    """Check the rule family first, then use real OWL-RL for the remainder."""
    materialized = set(premises)
    # The provenance pruner calls this once per candidate deletion.  Avoid
    # recomputing the full OWL closure for the common subclass/property rules.
    if _entails_rules(materialized, target):
        return True
    if DeductiveClosure is None or OWLRL_Semantics is None:
        return False
    return target in _closure(_graph_from_set(materialized))

def minimize_premises(target: Triple, asserted: Graph, ontology: Graph) -> frozenset[Triple]:
    """Find an irreducible, deterministic premise set for ``target``.

    Support-scope pruning is followed by one-pass premise deletion.  A target
    without an asserted support chain is an error, never an empty provenance
    record.
    """
    support_ontology = _graph_from_set(_relevant_ontology(ontology, asserted))
    candidates = _support_scope(target, asserted, support_ontology)
    if not candidates or not _entails(candidates, target):
        raise InferenceError("推理目标没有可验证的 asserted premise")
    current = set(candidates)
    for triple in sorted(tuple(current), key=_key):
        trial = set(current)
        trial.remove(triple)
        if _entails(trial, target):
            current = trial
    if not current or not _entails(current, target):
        raise InferenceError("无法得到不可约推理前提")
    return frozenset(current)


def _rule_id(target: Triple, premises: Iterable[Triple] | None = None) -> str:
    values = set(premises or ())
    if target[1] == RDF.type:
        if any(predicate == RDFS.domain for _subject, predicate, _obj in values):
            return "rdfs:domain"
        if any(predicate == RDFS.range for _subject, predicate, _obj in values):
            return "rdfs:range"
        return "rdfs:subClassOf"
    if target[1] == RDFS.subClassOf:
        return "owl:TransitiveProperty"
    if any(predicate == OWL.inverseOf for _subject, predicate, _obj in values):
        return "owl:inverseOf"
    if any(predicate == RDFS.subPropertyOf for _subject, predicate, _obj in values):
        return "rdfs:subPropertyOf"
    return "OWL-RL"


def _source_union(premises: Iterable[Triple], source_map: Mapping[Triple, Iterable[Source]]) -> tuple[Source, ...]:
    return union_sources(premises, source_map)


def run_owlrl(
    ontology: Graph,
    asserted: Graph,
    *,
    source_map: Mapping[Triple, Iterable[Source]] | None = None,
    build_id: str = "build-pending",
) -> InferredResult:
    """Run OWL-RL after SHACL and attach irreducible provenance to every edge."""
    source_map = source_map or {}
    if DeductiveClosure is None or OWLRL_Semantics is None:
        return InferredResult(ValidationStatus.NOT_RUN, Graph(), (), ("DEPENDENCY_MISSING: owlrl",))
    if len(asserted) == 0:
        return InferredResult(ValidationStatus.FAIL, Graph(), (), ("没有 asserted premise",))
    inferred_graph = Graph()
    records: list[InferenceRecord] = []
    messages: list[str] = []
    try:
        inferred = _abox_inferred(ontology, asserted)
        for triple in sorted(inferred, key=_key):
            premises = minimize_premises(triple, asserted, ontology)
            sources = _source_union(premises, source_map)
            if not sources:
                raise InferenceError(f"推理边缺少 source: {_key(triple)}")
            inferred_graph.add(triple)
            records.append(
                InferenceRecord(
                    triple=triple,
                    rule_id=_rule_id(triple, premises),
                    build_id=build_id,
                    premises=premises,
                    sources=sources,
                )
            )
        messages.append(f"inferred: {len(records)}")
        return InferredResult(ValidationStatus.PASS, inferred_graph, tuple(records), tuple(messages))
    except (InferenceError, ValueError) as exc:
        messages.append(str(exc))
        return InferredResult(ValidationStatus.FAIL, inferred_graph, tuple(records), tuple(messages))


def check_closure_consistency(ontology: Graph, asserted: Graph, inferred: Graph) -> ValidationReport:
    """Recompute the closure from the asserted graph and compare to ``inferred``."""
    if DeductiveClosure is None or OWLRL_Semantics is None:
        return ValidationReport(ValidationStatus.NOT_RUN, ("DEPENDENCY_MISSING: owlrl",))
    expected = _abox_inferred(ontology, asserted)
    actual = set(inferred)
    missing = sorted(expected - actual, key=_key)
    extra = sorted(actual - expected, key=_key)
    messages: list[str] = []
    for triple in missing:
        messages.append("closure.missing: " + _key(triple))
    for triple in extra:
        messages.append("closure.extra: " + _key(triple))
    if messages:
        return ValidationReport(ValidationStatus.FAIL, tuple(messages))
    return ValidationReport(ValidationStatus.PASS, ("closure.consistent",))


# Compatibility aliases used by callers that prefer a noun-form name.
closure_consistency = check_closure_consistency
