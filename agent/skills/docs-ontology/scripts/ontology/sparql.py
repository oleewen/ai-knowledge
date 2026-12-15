"""Strict SPARQL SP2 evaluation over RDFLib Datasets.

Parse-time rejection lives in :mod:`ontology.sparql_parse`; this module owns the
bounded, deterministic evaluator and the stable result envelope.  No partial
rows or triples are returned when a resource limit is exceeded.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Optional

from rdflib import BNode, Dataset, Literal, URIRef, Variable
from rdflib.plugins.sparql.parserutils import CompValue


from .formatting import make_envelope
from .sparql_parse import (  # noqa: F401
    SPARQL_LIMITS,
    SPARQL_SUPPORTED,
    SPARQL_UNSUPPORTED,
    SparqlQuery,
    _Unsupported,
    _feature_for_operator,
    _operator_name,
    _projection_names,
    parse_sparql,
)

PASS = "PASS"
UNSUPPORTED = "UNSUPPORTED"




@dataclass(frozen=True)
class SparqlResult:
    """Deterministic result from one bounded SP2 evaluation."""

    status: str
    query: Mapping[str, Any]
    kind: Optional[str] = None
    variables: tuple[str, ...] = ()
    rows: tuple[dict[str, Any], ...] = ()
    boolean: Optional[bool] = None
    triples: tuple[tuple[Any, Any, Any], ...] = ()
    limit: Optional[int] = None
    scan_count: int = 0
    coverage: Mapping[str, Any] = field(default_factory=dict)
    errors: tuple[dict[str, str], ...] = ()

    @property
    def command(self) -> str:
        return "sparql"

    @property
    def query_type(self) -> Optional[str]:
        return self.kind

    @property
    def results(self) -> list[Any]:
        if self.kind == "SELECT":
            return list(self.rows)
        if self.kind == "ASK":
            return [{"boolean": self.boolean}]
        if self.kind == "CONSTRUCT":
            return list(self.triples)
        return []

    def payload(self) -> dict[str, Any]:
        return self.to_payload()

    def to_payload(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "type": self.kind,
            "variables": list(self.variables),
            "limit": self.limit,
            "scan_count": self.scan_count,
        }
        if self.kind == "SELECT":
            result["rows"] = [
                {name: _term_to_json(row.get(name)) for name in self.variables}
                for row in self.rows
            ]
        elif self.kind == "ASK":
            result["boolean"] = bool(self.boolean)
        elif self.kind == "CONSTRUCT":
            result["triples"] = [
                {
                    "subject": _term_to_json(subject),
                    "predicate": _term_to_json(predicate),
                    "object": _term_to_json(obj),
                }
                for subject, predicate, obj in self.triples
            ]
        return make_envelope(
            status=self.status,
            command="sparql",
            query=self.query,
            results=[result] if self.status == PASS else [],
            coverage=self.coverage,
            errors=list(self.errors),
        )




class _LimitExceeded(_Unsupported):
    pass


def _term_to_json(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, BNode):
        return f"_:{value}"
    return str(value)


def _term_key(value: Any) -> tuple[Any, ...]:
    if value is None:
        return (0, "")
    if isinstance(value, URIRef):
        return (1, str(value))
    if isinstance(value, BNode):
        return (2, str(value))
    if isinstance(value, Literal):
        return (3, str(value), str(value.datatype or ""), value.language or "")
    return (4, str(value))


def _triple_key(triple: tuple[Any, Any, Any]) -> tuple[Any, ...]:
    return tuple(_term_key(value) for value in triple)



def _dataset_graphs(dataset: Optional[Dataset], check=None) -> list[str]:
    if dataset is None:
        return []
    if check is not None:
        check()
    default_id = getattr(getattr(dataset, "default_graph", None), "identifier", None)
    identifiers = []
    for graph in dataset.graphs():
        if check is not None:
            check()
        identifier = getattr(graph, "identifier", None)
        if identifier == default_id:
            continue
        if identifier is not None:
            identifiers.append(str(identifier))
    identifiers = list(dict.fromkeys(identifiers))
    identifiers.sort(key=lambda identifier: (check() if check is not None else None, identifier))
    if check is not None:
        check()
    return identifiers


def _coverage(
    dataset: Optional[Dataset],
    base: Optional[Mapping[str, Any]],
    scan_count: int,
    limits: Optional[Mapping[str, Any]] = None,
    check=None,
) -> dict[str, Any]:
    coverage = dict(base or {})
    graphs = coverage.get("graphs") or _dataset_graphs(dataset, check)
    if check is not None:
        check()
    coverage["graphs"] = list(graphs)
    coverage["limits"] = dict(limits or SPARQL_LIMITS)
    coverage["scan_count"] = scan_count
    return coverage


def _unsupported_result(
    query: SparqlQuery,
    *,
    feature: Optional[str] = None,
    coverage: Optional[Mapping[str, Any]] = None,
    scan_count: int = 0,
    limits: Optional[Mapping[str, Any]] = None,
) -> SparqlResult:
    label = feature or (query.unsupported[0] if query.unsupported else "SPARQL")
    message = f"SPARQL SP2 不支持: {label}"
    return SparqlResult(
        status=UNSUPPORTED,
        query=query.query_payload(),
        kind=query.kind,
        variables=query.variables,
        limit=query.limit,
        scan_count=scan_count,
        coverage=_coverage(None, coverage, scan_count, limits),
        errors=({"code": UNSUPPORTED, "message": message},),
    )


def preflight_sparql(
    query: SparqlQuery,
    *,
    max_rows: int = SPARQL_LIMITS["max_rows"],
    max_scan: int = SPARQL_LIMITS["max_scan"],
    timeout_seconds: float = SPARQL_LIMITS["timeout_seconds"],
    coverage: Optional[Mapping[str, Any]] = None,
) -> Optional[SparqlResult]:
    """Reject unsupported queries and static limit breaches before dataset load."""
    limits = {
        "max_rows": max_rows,
        "max_scan": max_scan,
        "timeout_seconds": timeout_seconds,
    }
    if not query.supported:
        return _unsupported_result(query, coverage=coverage, limits=limits)
    if max_rows <= 0 or max_scan <= 0 or timeout_seconds <= 0:
        return _unsupported_result(query, feature="LIMITS", coverage=coverage, limits=limits)
    if query.limit is not None and query.limit > max_rows:
        return _unsupported_result(query, feature="LIMIT", coverage=coverage, limits=limits)
    return None


class _InternalVar:
    """Identity-only key for query-scoped blank-node labels."""


class _Evaluator:
    def __init__(self, dataset: Dataset, *, max_rows: int, max_scan: int, timeout_seconds: float):
        self.dataset = dataset
        self.max_rows = max_rows
        self.max_scan = max_scan
        self.deadline = time.monotonic() + timeout_seconds
        self.scan_count = 0

    def _check_timeout(self) -> None:
        if time.monotonic() > self.deadline:
            raise _LimitExceeded("timeout_seconds", "SPARQL 查询超时")

    def _scan(self) -> None:
        self.scan_count += 1
        if self.scan_count > self.max_scan:
            raise _LimitExceeded("max_scan", "SPARQL 扫描上限已超过")
        self._check_timeout()

    def _sort_triples(self, triples: Iterable[tuple[Any, Any, Any]]) -> list[tuple[Any, Any, Any]]:
        self._check_timeout()
        values = list(triples)

        def checked_key(triple: tuple[Any, Any, Any]):
            self._check_timeout()
            return _triple_key(triple)

        values.sort(key=checked_key)
        self._check_timeout()
        return values

    def _known_bnodes(self) -> set[str]:
        known: set[str] = set()
        graphs = (self.dataset.default_graph, *(self.dataset.graph(identifier) for identifier in self._named_graphs()))
        for graph in graphs:
            if isinstance(graph.identifier, BNode):
                known.add(str(graph.identifier))
            for triple in graph.triples((None, None, None)):
                self._scan()
                for term in triple:
                    if isinstance(term, BNode):
                        known.add(str(term))
        return known

    def _named_graphs(self) -> tuple[Any, ...]:
        default_id = getattr(self.dataset.default_graph, "identifier", None)
        identifiers = []
        for graph in self.dataset.graphs():
            self._check_timeout()
            identifier = getattr(graph, "identifier", None)
            if identifier is not None and identifier != default_id:
                identifiers.append(identifier)
        identifiers.sort(key=lambda identifier: (self._check_timeout(), str(identifier))[1])
        self._check_timeout()
        return tuple(identifiers)

    def _triples(self, active_graph: Any) -> Iterable[tuple[Any, Any, Any]]:
        if active_graph is not None:
            graphs = (self.dataset.graph(active_graph),)
        elif getattr(self.dataset, "default_union", False):
            graphs = (self.dataset.default_graph, *(self.dataset.graph(identifier) for identifier in self._named_graphs()))
        else:
            graphs = (self.dataset.default_graph,)

        triples = []
        for graph in graphs:
            for triple in graph.triples((None, None, None)):
                self._scan()
                triples.append(triple)
        yield from self._sort_triples(triples)

    @staticmethod
    def _bind(term: Any, value: Any, row: dict[Variable, Any]) -> Optional[dict[Variable, Any]]:
        if isinstance(term, (Variable, _InternalVar)):
            existing = row.get(term)
            if existing is not None and existing != value:
                return None
            updated = dict(row)
            updated[term] = value
            return updated
        return dict(row) if term == value else None

    @staticmethod
    def _pattern_triples(triples: Iterable[tuple[Any, Any, Any]]) -> list[tuple[Any, Any, Any]]:
        scope: dict[BNode, Variable] = {}

        def as_term(term: Any) -> Any:
            if isinstance(term, BNode):
                if term not in scope:
                    scope[term] = _InternalVar()
                return scope[term]
            return term

        return [tuple(as_term(term) for term in triple) for triple in triples]

    def _join_triple(self, row: dict[Variable, Any], triple: tuple[Any, Any, Any], active_graph: Any):
        for actual in self._triples(active_graph):
            candidate = self._bind(triple[0], actual[0], row)
            if candidate is None:
                continue
            candidate = self._bind(triple[1], actual[1], candidate)
            if candidate is None:
                continue
            candidate = self._bind(triple[2], actual[2], candidate)
            if candidate is not None:
                yield candidate

    def _sort_rows(self, rows: list[dict[Variable, Any]], key_fn, *, reverse: bool = False) -> None:
        self._check_timeout()

        def checked_key(row: dict[Variable, Any]):
            self._check_timeout()
            return key_fn(row)

        rows.sort(key=checked_key, reverse=reverse)
        self._check_timeout()

    def _eval(self, node: Any, active_graph: Any = None, initial: Optional[Mapping[Variable, Any]] = None) -> list[dict[Variable, Any]]:
        self._check_timeout()
        if not isinstance(node, CompValue):
            raise _Unsupported("UNSUPPORTED OPERATOR")
        name = _operator_name(node)
        rows = [dict(initial or {})]
        if name == "BGP":
            for triple in self._pattern_triples(node.get("triples") or ()):
                next_rows: list[dict[Variable, Any]] = []
                for row in rows:
                    next_rows.extend(self._join_triple(row, triple, active_graph))
                rows = next_rows
                if not rows:
                    break
            return rows
        if name == "GroupGraphPatternSub":
            for part in node.get("part") or ():
                next_rows = []
                for row in rows:
                    next_rows.extend(self._eval(part, active_graph, row))
                rows = next_rows
                if not rows:
                    break
            return rows
        if name == "GroupOrUnionGraphPattern":
            graphs = node.get("graph") or ()
            if len(graphs) != 1:
                raise _Unsupported("UNION")
            return self._eval(graphs[0], active_graph, initial)
        if name == "Join":
            left = self._eval(node.get("p1"), active_graph, initial)
            output: list[dict[Variable, Any]] = []
            for row in left:
                output.extend(self._eval(node.get("p2"), active_graph, row))
            return output
        if name == "Graph":
            term = node.get("term")
            graph_terms: tuple[Any, ...]
            if isinstance(term, Variable) and term in (initial or {}):
                graph_terms = (initial[term],)
            elif isinstance(term, Variable):
                graph_terms = self._named_graphs()
            else:
                graph_terms = (term,)
            output = []
            for graph_term in graph_terms:
                bound = dict(initial or {})
                if isinstance(term, Variable):
                    bound[term] = graph_term
                output.extend(self._eval(node.get("p"), graph_term, bound))
            return output
        if name == "Project":
            rows = self._eval(node.get("p"), active_graph, initial)
            projection = [Variable(name) for name in _projection_names(node)]
            return [{variable: row[variable] for variable in projection if variable in row} for row in rows]
        if name == "OrderBy":
            rows = self._eval(node.get("p"), active_graph, initial)
            conditions = []
            for item in node.get("expr") or ():
                expr = item.get("expr")
                if not isinstance(expr, Variable):
                    raise _Unsupported("ORDER EXPRESSION")
                conditions.append((expr, str(item.get("order") or "ASC").upper()))
            for expr, order in reversed(conditions):
                self._sort_rows(rows, lambda row, expr=expr: _term_key(row.get(expr)), reverse=order == "DESC")
            return rows
        if name == "Slice":
            rows = self._eval(node.get("p"), active_graph, initial)
            start = int(node["start"]) if "start" in node else 0
            length = int(node["length"]) if "length" in node else None
            end = None if length is None else start + length
            return rows[start:end]
        if name == "OrderCondition":
            return rows
        raise _Unsupported(_feature_for_operator(name))

    def select(self, query: SparqlQuery) -> list[dict[Variable, Any]]:
        rows = self._eval(query.algebra.get("p"))
        if not query.ordered:
            self._sort_rows(
                rows,
                lambda row: tuple(_term_key(row.get(Variable(name))) for name in query.variables),
            )
        self._check_timeout()
        return rows

    def ask(self, query: SparqlQuery) -> bool:
        rows = self._eval(query.algebra.get("p"))
        self._check_timeout()
        return bool(rows)

    def construct(self, query: SparqlQuery) -> list[tuple[Any, Any, Any]]:
        template = query.algebra.get("template") or ()
        rows = self._eval(query.algebra.get("p"))
        output: set[tuple[Any, Any, Any]] = set()
        needs_blank_nodes = any(isinstance(term, BNode) for triple in template for term in triple)
        known_bnodes = self._known_bnodes() if needs_blank_nodes and rows else set()
        used_bnodes: set[str] = set(known_bnodes)
        for row_index, row in enumerate(rows):
            self._check_timeout()
            template_bnodes: dict[BNode, BNode] = {}
            for subject, predicate, obj in template:
                instantiated = []
                valid = True
                for term in (subject, predicate, obj):
                    self._check_timeout()
                    if isinstance(term, Variable):
                        value = row.get(term)
                        if value is None:
                            valid = False
                            break
                        instantiated.append(value)
                    elif isinstance(term, BNode):
                        if term not in template_bnodes:
                            base = f"construct-{row_index}-{len(template_bnodes)}"
                            candidate = base
                            suffix = 0
                            while candidate in used_bnodes:
                                suffix += 1
                                candidate = f"{base}-{suffix}"
                            template_bnodes[term] = BNode(candidate)
                            used_bnodes.add(candidate)
                        instantiated.append(template_bnodes[term])
                    else:
                        instantiated.append(term)
                if not valid:
                    continue
                triple = tuple(instantiated)
                if triple in output:
                    continue
                if len(output) >= self.max_rows:
                    raise _LimitExceeded("max_rows", "SPARQL 构造三元组数超过 max_rows")
                output.add(triple)
        return self._sort_triples(output)



def execute_sparql(
    dataset: Optional[Dataset],
    query: SparqlQuery,
    *,
    max_rows: int = SPARQL_LIMITS["max_rows"],
    max_scan: int = SPARQL_LIMITS["max_scan"],
    timeout_seconds: float = SPARQL_LIMITS["timeout_seconds"],
    coverage: Optional[Mapping[str, Any]] = None,
) -> SparqlResult:
    """Evaluate one parsed SP2 query under deterministic resource bounds."""
    limits = {
        "max_rows": max_rows,
        "max_scan": max_scan,
        "timeout_seconds": timeout_seconds,
    }
    rejected = preflight_sparql(
        query,
        max_rows=max_rows,
        max_scan=max_scan,
        timeout_seconds=timeout_seconds,
        coverage=coverage,
    )
    if rejected is not None:
        return rejected
    if dataset is None:
        return _unsupported_result(query, feature="DATASET", coverage=coverage, limits=limits)

    evaluator = _Evaluator(
        dataset,
        max_rows=max_rows,
        max_scan=max_scan,
        timeout_seconds=timeout_seconds,
    )
    try:
        if query.kind == "SELECT":
            rows = evaluator.select(query)
            if len(rows) > max_rows:
                raise _LimitExceeded("max_rows", "SPARQL 结果行数超过 max_rows")
            result = SparqlResult(
                status=PASS,
                query=query.query_payload(),
                kind=query.kind,
                variables=query.variables,
                rows=tuple({str(key): value for key, value in row.items()} for row in rows),
                limit=query.limit,
                scan_count=evaluator.scan_count,
                coverage=_coverage(dataset, coverage, evaluator.scan_count, limits, evaluator._check_timeout),
            )
        elif query.kind == "ASK":
            result = SparqlResult(
                status=PASS,
                query=query.query_payload(),
                kind=query.kind,
                variables=query.variables,
                boolean=evaluator.ask(query),
                limit=query.limit,
                scan_count=evaluator.scan_count,
                coverage=_coverage(dataset, coverage, evaluator.scan_count, limits, evaluator._check_timeout),
            )
        elif query.kind == "CONSTRUCT":
            triples = evaluator.construct(query)
            result = SparqlResult(
                status=PASS,
                query=query.query_payload(),
                kind=query.kind,
                variables=query.variables,
                triples=tuple(triples),
                limit=query.limit,
                scan_count=evaluator.scan_count,
                coverage=_coverage(dataset, coverage, evaluator.scan_count, limits, evaluator._check_timeout),
            )
        else:
            raise _Unsupported("UNSUPPORTED QUERY")
    except _LimitExceeded as exc:
        return _unsupported_result(
            query,
            feature=exc.feature,
            coverage=coverage,
            scan_count=evaluator.scan_count,
            limits=limits,
        )
    except _Unsupported as exc:
        return _unsupported_result(
            query,
            feature=exc.feature,
            coverage=coverage,
            scan_count=evaluator.scan_count,
            limits=limits,
        )
    return result


__all__ = [
    "PASS",
    "SPARQL_LIMITS",
    "SPARQL_SUPPORTED",
    "SPARQL_UNSUPPORTED",
    "SparqlQuery",
    "SparqlResult",
    "UNSUPPORTED",
    "execute_sparql",
    "parse_sparql",
    "preflight_sparql",
]
