"""Bounded read-only SPARQL evaluation over RDFLib Datasets.

Parse-time rejection lives in :mod:`ontology.sparql_parse`; this module owns the
bounded, deterministic evaluator and the stable result envelope.  No partial
rows or triples are returned when a resource limit is exceeded.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Optional

from rdflib import BNode, Dataset, Literal, URIRef, Variable
from rdflib.namespace import XSD
from rdflib.paths import (
    AlternativePath,
    InvPath,
    MulPath,
    NegatedPath,
    SequencePath,
)
from rdflib.plugins.sparql.evaluate import _ebv as _rdflib_ebv
from rdflib.plugins.sparql.evaluate import _eval as _rdflib_eval
from rdflib.plugins.sparql.parserutils import CompValue
from rdflib.plugins.sparql.sparql import FrozenBindings, QueryContext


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
    """Deterministic result from one bounded read-only evaluation."""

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
    message = f"SPARQL 不支持: {label}"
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
    """Bounded deterministic evaluator for the supported SPARQL subset."""

    def __init__(self, dataset: Dataset, *, max_rows: int, max_scan: int, timeout_seconds: float):
        self.dataset = dataset
        self.max_rows = max_rows
        self.max_scan = max_scan
        self.deadline = time.monotonic() + timeout_seconds
        self.scan_count = 0
        self._query: Optional[SparqlQuery] = None
        self._ctx: Optional[QueryContext] = None

    # --- resource bounds -------------------------------------------------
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
        if self._query is not None and self._query.from_named:
            allowed = set(self._query.from_named)
            identifiers = [identifier for identifier in identifiers if identifier in allowed]
        identifiers.sort(key=lambda identifier: (self._check_timeout(), str(identifier))[1])
        self._check_timeout()
        return tuple(identifiers)

    def _scope_graphs(self, active_graph: Any) -> tuple[Any, ...]:
        """Graphs consulted for a default-graph pattern."""
        if active_graph is not None:
            return (self.dataset.graph(active_graph),)
        if self._query is not None and self._query.from_default:
            return tuple(self.dataset.graph(identifier) for identifier in self._query.from_default)
        if getattr(self.dataset, "default_union", False):
            return (self.dataset.default_graph, *(self.dataset.graph(identifier) for identifier in self._named_graphs()))
        return (self.dataset.default_graph,)

    def _iter_triples(self, active_graph: Any) -> Iterable[tuple[Any, Any, Any]]:
        for graph in self._scope_graphs(active_graph):
            for triple in graph.triples((None, None, None)):
                self._scan()
                yield triple

    def _triples(self, active_graph: Any) -> Iterable[tuple[Any, Any, Any]]:
        triples = []
        for triple in self._iter_triples(active_graph):
            triples.append(triple)
        yield from self._sort_triples(triples)

    # --- expression evaluation ------------------------------------------
    def _context(self) -> QueryContext:
        if self._ctx is None:
            self._ctx = QueryContext(self.dataset, initBindings={})
        return self._ctx

    def _frozen(self, row: Mapping[Any, Any]) -> FrozenBindings:
        bindings = {}
        for key, value in row.items():
            if isinstance(key, Variable):
                bindings[key] = value
        return FrozenBindings(self._context(), bindings)

    def _expr_value(self, expr: Any, row: Mapping[Any, Any]) -> Any:
        """Evaluate an expression against a row, returning None on error."""
        self._check_timeout()
        if expr is None:
            return None
        try:
            return _rdflib_eval(expr, self._frozen(row))
        except Exception:
            return None

    def _expr_true(self, expr: Any, row: Mapping[Any, Any]) -> bool:
        self._check_timeout()
        if expr is None:
            return True
        if isinstance(expr, CompValue) and _operator_name(expr) == "TrueFilter":
            return True
        try:
            return bool(_rdflib_ebv(expr, self._frozen(row)))
        except Exception:
            return False

    # --- triple patterns -------------------------------------------------
    @staticmethod
    def _bind(term: Any, value: Any, row: dict[Variable, Any]) -> Optional[dict[Variable, Any]]:
        if isinstance(term, (Variable, _InternalVar)):
            existing = row.get(term)
            if existing is not None and existing != value:
                return None
            updated = dict(row)
            updated[term] = value
            return updated
        if isinstance(term, BNode):
            # Blank node in a BGP acts as a variable scoped to the pattern.
            return dict(row)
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

    def _is_path(self, term: Any) -> bool:
        return isinstance(term, (SequencePath, AlternativePath, MulPath, InvPath, NegatedPath))

    def _path_from(self, path: Any, start: Any, active_graph: Any) -> set[Any]:
        """End terms reachable from ``start`` following ``path``."""
        self._check_timeout()
        ends: set[Any] = set()
        if isinstance(path, URIRef):
            for triple in self._iter_triples(active_graph):
                if triple[0] == start and triple[1] == path:
                    ends.add(triple[2])
            return ends
        if isinstance(path, InvPath):
            inner = path.arg
            for triple in self._iter_triples(active_graph):
                if triple[2] == start and triple[1] == inner:
                    ends.add(triple[0])
            return ends
        if isinstance(path, SequencePath):
            frontier = {start}
            for step in path.args:
                following: set[Any] = set()
                for term in frontier:
                    following |= self._path_from(step, term, active_graph)
                frontier = following
                if not frontier:
                    break
            return frontier
        if isinstance(path, AlternativePath):
            for branch in path.args:
                ends |= self._path_from(branch, start, active_graph)
            return ends
        if isinstance(path, MulPath):
            inner = path.path
            mod = path.mod
            if mod == "?":
                ends.add(start)
                ends |= self._path_from(inner, start, active_graph)
                return ends
            if mod in ("*", "+"):
                seen = set()
                frontier = {start}
                if mod == "*":
                    ends.add(start)
                while frontier:
                    nxt: set[Any] = set()
                    for term in frontier:
                        for reached in self._path_from(inner, term, active_graph):
                            if reached not in seen:
                                seen.add(reached)
                                nxt.add(reached)
                    if mod == "+":
                        ends |= nxt
                    else:
                        ends |= nxt
                    frontier = nxt
                return ends
            return self._path_from(inner, start, active_graph)
        if isinstance(path, NegatedPath):
            excluded = set()
            for arg in path.args:
                if isinstance(arg, (AlternativePath, SequencePath, MulPath, InvPath)):
                    for sub in getattr(arg, "args", ()):
                        excluded.add(sub)
                else:
                    excluded.add(arg)
            for triple in self._iter_triples(active_graph):
                if triple[0] == start and triple[1] not in excluded:
                    ends.add(triple[2])
            return ends
        return ends

    def _invert_path(self, path: Any) -> Any:
        if isinstance(path, URIRef):
            return InvPath(path)
        if isinstance(path, InvPath):
            return path.arg
        if isinstance(path, SequencePath):
            return SequencePath(*(self._invert_path(item) for item in reversed(path.args)))
        if isinstance(path, AlternativePath):
            return AlternativePath(*(self._invert_path(item) for item in path.args))
        if isinstance(path, MulPath):
            return MulPath(self._invert_path(path.path), path.mod)
        if isinstance(path, NegatedPath):
            return path
        return path

    def _join_pattern(
        self,
        row: dict[Variable, Any],
        triple: tuple[Any, Any, Any],
        active_graph: Any,
        subject_term: Any,
        predicate: Any,
        object_term: Any,
    ) -> list[dict[Variable, Any]]:
        """Join one triple (or property path) against the active graph."""
        if not self._is_path(predicate):
            results = []
            for actual in self._iter_triples(active_graph):
                candidate = self._bind(subject_term, actual[0], row)
                if candidate is None:
                    continue
                candidate = self._bind(predicate, actual[1], candidate)
                if candidate is None:
                    continue
                candidate = self._bind(object_term, actual[2], candidate)
                if candidate is not None:
                    results.append(candidate)
            return results

        results = []
        bound_start = None
        bound_end = None
        if isinstance(subject_term, (Variable, _InternalVar)) and subject_term in row:
            bound_start = row[subject_term]
        elif not isinstance(subject_term, (Variable, _InternalVar)):
            bound_start = subject_term
        if isinstance(object_term, (Variable, _InternalVar)) and object_term in row:
            bound_end = row[object_term]
        elif not isinstance(object_term, (Variable, _InternalVar)):
            bound_end = object_term

        pairs: set[tuple[Any, Any]] = set()
        if bound_start is not None:
            for reached in self._path_from(predicate, bound_start, active_graph):
                pairs.add((bound_start, reached))
        elif bound_end is not None:
            inverse = self._invert_path(predicate)
            for reached in self._path_from(inverse, bound_end, active_graph):
                pairs.add((reached, bound_end))
        else:
            starts = set()
            for triple in self._iter_triples(active_graph):
                starts.add(triple[0])
            for start_term in starts:
                for reached in self._path_from(predicate, start_term, active_graph):
                    pairs.add((start_term, reached))
        for (start_value, end_value) in sorted(pairs, key=lambda pair: (_term_key(pair[0]), _term_key(pair[1]))):
            self._check_timeout()
            candidate = self._bind(subject_term, start_value, row)
            if candidate is None:
                continue
            candidate = self._bind(object_term, end_value, candidate)
            if candidate is not None:
                results.append(candidate)
        return results

    # --- algebra evaluation ---------------------------------------------
    def _sort_rows(self, rows: list[dict[Variable, Any]], key_fn, *, reverse: bool = False) -> None:
        self._check_timeout()

        def checked_key(row: dict[Variable, Any]):
            self._check_timeout()
            return key_fn(row)

        rows.sort(key=checked_key, reverse=reverse)
        self._check_timeout()

    def _eval(self, node: Any, active_graph: Any = None, initial: Optional[Mapping[Variable, Any]] = None) -> list[dict[Variable, Any]]:
        self._check_timeout()
        if node is None:
            return [dict(initial or {})]
        if not isinstance(node, CompValue):
            raise _Unsupported("UNSUPPORTED OPERATOR")
        name = _operator_name(node)
        rows = [dict(initial or {})]
        if name == "BGP":
            # Blank nodes in a basic graph pattern act as pattern-scoped
            # variables; keep one mapping for the whole BGP.
            scope: dict[BNode, _InternalVar] = {}

            def scoped(term: Any) -> Any:
                if isinstance(term, BNode):
                    if term not in scope:
                        scope[term] = _InternalVar()
                    return scope[term]
                return term

            for triple in node.get("triples") or ():
                subject, predicate, obj = (scoped(item) for item in triple)
                next_rows: list[dict[Variable, Any]] = []
                for row in rows:
                    next_rows.extend(self._join_pattern(row, triple, active_graph, subject, predicate, obj))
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
            if len(graphs) == 1:
                return self._eval(graphs[0], active_graph, initial)
            output: list[dict[Variable, Any]] = []
            for branch in graphs:
                output.extend(self._eval(branch, active_graph, initial))
            return output
        if name == "Union":
            output = []
            for branch in (node.get("p1"), node.get("p2")):
                output.extend(self._eval(branch, active_graph, initial))
            return output
        if name == "Join":
            left = self._eval(node.get("p1"), active_graph, initial)
            output = []
            for row in left:
                output.extend(self._eval(node.get("p2"), active_graph, row))
            return output
        if name == "LeftJoin":
            left = self._eval(node.get("p1"), active_graph, initial)
            output = []
            condition = node.get("expr")
            for row in left:
                matched = []
                for candidate in self._eval(node.get("p2"), active_graph, row):
                    if self._expr_true(condition, candidate):
                        matched.append(candidate)
                if matched:
                    output.extend(matched)
                else:
                    output.append(row)
            return output
        if name == "Minus":
            left = self._eval(node.get("p1"), active_graph, initial)
            right = self._eval(node.get("p2"), active_graph, initial)
            right_vars = set()
            for row in right:
                right_vars.update(row.keys())
            output = []
            for row in left:
                shared = right_vars & set(row.keys())
                drop = False
                if shared:
                    for candidate in right:
                        if all(candidate.get(var) == row.get(var) for var in shared):
                            drop = True
                            break
                if not drop:
                    output.append(row)
            return output
        if name == "Filter":
            inner = self._eval(node.get("p"), active_graph, initial)
            expr = node.get("expr")
            return [row for row in inner if self._expr_true(expr, row)]
        if name == "Extend":
            inner = self._eval(node.get("p"), active_graph, initial)
            var = node.get("var")
            expr = node.get("expr")
            output = []
            for row in inner:
                value = self._expr_value(expr, row)
                updated = dict(row)
                if value is not None and not isinstance(value, Exception):
                    updated[var] = value
                output.append(updated)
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
                order = str(item.get("order") or "ASC").upper()
                conditions.append((expr, order))
            for expr, order in reversed(conditions):
                self._sort_rows(rows, lambda row, expr=expr: _term_key(self._expr_value(expr, row)), reverse=order == "DESC")
            return rows
        if name == "OrderCondition":
            return rows
        if name == "Slice":
            rows = self._eval(node.get("p"), active_graph, initial)
            start = int(node["start"]) if "start" in node else 0
            length = int(node["length"]) if "length" in node else None
            end = None if length is None else start + length
            return rows[start:end]
        if name == "Distinct":
            rows = self._eval(node.get("p"), active_graph, initial)
            seen = set()
            output = []
            for row in rows:
                key = tuple(sorted((str(k), _term_key(v)) for k, v in row.items()))
                if key in seen:
                    continue
                seen.add(key)
                output.append(row)
            return output
        if name == "Reduced":
            rows = self._eval(node.get("p"), active_graph, initial)
            seen = set()
            output = []
            for row in rows:
                key = tuple(sorted((str(k), _term_key(v)) for k, v in row.items()))
                if key in seen:
                    continue
                seen.add(key)
                output.append(row)
            return output
        if name == "values":
            output = []
            for binding in node.get("res") or ():
                output.append({var: value for var, value in binding.items() if str(value) != "UNDEF"})
            return output
        if name == "ToMultiSet":
            return self._eval(node.get("p"), active_graph, initial)
        if name == "Group":
            # Aggregation is handled by AggregateJoin; a bare Group returns rows.
            return self._eval(node.get("p"), active_graph, initial)
        if name == "AggregateJoin":
            return self._eval_aggregate(node, active_graph, initial)
        if name == "TrueFilter":
            return rows
        raise _Unsupported(_feature_for_operator(name))

    def _group_key(self, expressions: Any, row: Mapping[Any, Any]) -> tuple[Any, ...]:
        if not expressions:
            return (True,)
        return tuple(_term_key(self._expr_value(expr, row)) for expr in expressions)

    def _aggregate_value(self, aggregate: CompValue, rows: list[dict[Variable, Any]]) -> Any:
        name = _operator_name(aggregate)
        var = aggregate.get("vars")
        distinct = bool(aggregate.get("distinct"))
        values: list[Any] = []
        if var == "*" or var is None:
            values = [Literal(1)] * len(rows)
        elif isinstance(var, (list, tuple)):
            for row in rows:
                parts = [row.get(item) for item in var]
                if all(part is not None for part in parts):
                    values.append(tuple(parts))
        else:
            for row in rows:
                value = row.get(var)
                if value is not None:
                    values.append(value)
        if distinct:
            seen = set()
            unique = []
            for value in values:
                key = _term_key(value) if not isinstance(value, tuple) else tuple(_term_key(x) for x in value)
                if key in seen:
                    continue
                seen.add(key)
                unique.append(value)
            values = unique
        if name == "Aggregate_Count":
            return Literal(len(values), datatype=XSD.integer)
        if name == "Aggregate_Sum":
            total = 0
            for value in values:
                total += float(value)
            if all(isinstance(v, Literal) and isinstance(v.toPython(), int) for v in values):
                return Literal(int(total), datatype=XSD.integer)
            return Literal(total)
        if name == "Aggregate_Avg":
            if not values:
                return Literal(0)
            return Literal(sum(float(v) for v in values) / len(values))
        if name == "Aggregate_Min":
            return min(values, key=_term_key) if values else None
        if name == "Aggregate_Max":
            return max(values, key=_term_key) if values else None
        if name == "Aggregate_Sample":
            return values[0] if values else None
        if name == "Aggregate_GroupConcat":
            separator = aggregate.get("separator")
            sep = str(separator) if separator is not None else " "
            return Literal(sep.join(str(v) for v in values))
        return None

    def _eval_aggregate(self, node: CompValue, active_graph: Any, initial: Optional[Mapping[Variable, Any]]) -> list[dict[Variable, Any]]:
        group = node.get("p")
        aggregations = list(node.get("A") or ())
        inner = group.get("p") if isinstance(group, CompValue) else group
        expressions = group.get("expr") if isinstance(group, CompValue) else None
        rows = self._eval(inner, active_graph, initial)
        buckets: dict[tuple[Any, ...], list[dict[Variable, Any]]] = {}
        for row in rows:
            key = self._group_key(expressions, row)
            buckets.setdefault(key, []).append(row)
        if not buckets:
            # Aggregation without GROUP BY always yields one row.
            if not expressions:
                buckets[(True,)] = []
        output = []
        for members in buckets.values():
            self._check_timeout()
            row: dict[Variable, Any] = {}
            if members and expressions:
                for expr, member in zip(expressions or (), members[0].values()):
                    if isinstance(expr, Variable):
                        row[expr] = members[0].get(expr)
            for aggregate in aggregations:
                self._check_timeout()
                result = self._aggregate_value(aggregate, members)
                target = aggregate.get("res")
                if target is not None and result is not None:
                    row[target] = result
            output.append(row)
        return output

    # --- query entry points ---------------------------------------------
    def select(self, query: SparqlQuery) -> list[dict[Variable, Any]]:
        self._query = query
        rows = self._eval(query.algebra.get("p"))
        if not query.ordered:
            self._sort_rows(
                rows,
                lambda row: tuple(_term_key(row.get(Variable(name))) for name in query.variables),
            )
        self._check_timeout()
        return rows

    def ask(self, query: SparqlQuery) -> bool:
        self._query = query
        rows = self._eval(query.algebra.get("p"))
        self._check_timeout()
        return bool(rows)

    def construct(self, query: SparqlQuery) -> list[tuple[Any, Any, Any]]:
        self._query = query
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
    """Evaluate one parsed supported query under deterministic resource bounds."""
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
