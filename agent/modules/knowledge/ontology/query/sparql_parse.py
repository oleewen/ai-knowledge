"""Parse-time SPARQL capability allowlist.

RDFLib parses the query and translates it to algebra; this module rejects every
operator, path, dataset clause, aggregate, update, service, subquery, or other
construct outside the declared capability set before any dataset is loaded.  It performs
no evaluation and never touches a dataset.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Iterable, Optional

from rdflib import Variable
from rdflib.plugins.sparql.algebra import translateQuery
from rdflib.plugins.sparql.parser import parseQuery, parseUpdate
from rdflib.plugins.sparql.parserutils import CompValue
from rdflib.paths import Path as RDFPath
from pyparsing import ParseResults

SPARQL_SUPPORTED = (
    "BGP",
    "SELECT",
    "ASK",
    "CONSTRUCT",
    "GRAPH",
    "ORDER",
    "LIMIT",
    "FILTER",
    "OPTIONAL",
    "UNION",
    "MINUS",
    "FROM",
    "FROM NAMED",
    "PROPERTY PATH",
    "AGGREGATE",
    "OFFSET",
    "BIND",
    "DISTINCT",
    "REDUCED",
    "VALUES",
    "ORDER EXPRESSION",
)
SPARQL_UNSUPPORTED = (
    "SERVICE",
    "UPDATE",
    "GRAPH STORE PROTOCOL",
    "SUBQUERY",
)

SPARQL_LIMITS = {
    "max_rows": 1000,
    "max_scan": 100000,
    "timeout_seconds": 5,
}

_SAFE_UNKNOWN_FEATURE = "UNSUPPORTED QUERY"
_KNOWN_FEATURES = frozenset(SPARQL_UNSUPPORTED) | {"EXPRESSION"} | frozenset(SPARQL_SUPPORTED)

_QUERY_NAMES = {
    "SelectQuery": "SELECT",
    "AskQuery": "ASK",
    "ConstructQuery": "CONSTRUCT",
}
_ALLOWED_OPERATORS = {
    "SelectQuery",
    "AskQuery",
    "ConstructQuery",
    "Project",
    "BGP",
    "Graph",
    "GroupGraphPatternSub",
    "GroupOrUnionGraphPattern",
    "Join",
    "OrderBy",
    "OrderCondition",
    "Slice",
    "Filter",
    "LeftJoin",
    "Union",
    "Minus",
    "Extend",
    "Distinct",
    "Reduced",
    "Group",
    "AggregateJoin",
    "Aggregate_Count",
    "Aggregate_Sum",
    "Aggregate_Avg",
    "Aggregate_Min",
    "Aggregate_Max",
    "Aggregate_Sample",
    "Aggregate_GroupConcat",
    "ToMultiSet",
    "values",
    "TrueFilter",
    "TriplesBlock",
}
_FEATURE_NAMES = {
    "Filter": "FILTER",
    "OptionalGraphPattern": "OPTIONAL",
    "GroupOrUnionGraphPattern": "UNION",
    "MinusGraphPattern": "MINUS",
    "DatasetClause": "FROM",
    "ServiceGraphPattern": "SERVICE",
    "LeftJoin": "OPTIONAL",
    "Bind": "BIND",
    "InlineData": "VALUES",
    "Distinct": "DISTINCT",
    "Reduced": "REDUCED",
}
_RAW_FEATURE_NAMES = {
    "Filter": "FILTER",
    "OptionalGraphPattern": "OPTIONAL",
    "MinusGraphPattern": "MINUS",
    "ServiceGraphPattern": "SERVICE",
    "Bind": "BIND",
    "InlineData": "VALUES",
    "SubSelect": "SUBQUERY",
}
# A subquery is parsed as ``SubSelect`` and translated to ``ToMultiSet``.
_SUBQUERY_OPERATORS = frozenset({"SubSelect", "ToMultiSet", "MultiSet"})

_EXPRESSION_OPERATORS = {
    "RELATIONALEXPRESSION",
    "CONDITIONALOREXPRESSION",
    "CONDITIONALANDEXPRESSION",
    "ADDITIVEEXPRESSION",
    "MULTIPLICATIVEEXPRESSION",
    "UNARYEXPRESSION",
    "UNARYNOT",
    "UNARYMINUS",
    "UNARYPLUS",
    "BUILTINCALL",
    "FUNCTION",
    "EXPRESSION",
    "TRIPLESBLOCK",
}

_UPDATE_NAMES = {
    "InsertData",
    "DeleteData",
    "Load",
    "Clear",
    "Drop",
    "Create",
    "Add",
    "Move",
    "Copy",
    "Delete",
    "Insert",
    "Modify",
}


@dataclass(frozen=True)
class SparqlQuery:
    """Parsed query plus the pre-execution capability decision."""

    text: str
    kind: Optional[str] = None
    supported: bool = False
    unsupported: tuple[str, ...] = ()
    algebra: Any = field(default=None, repr=False, compare=False)
    parsed: Any = field(default=None, repr=False, compare=False)
    limit: Optional[int] = None
    offset: int = 0
    variables: tuple[str, ...] = ()
    ordered: bool = False
    order: tuple[Any, ...] = ()
    from_default: tuple[Any, ...] = ()
    from_named: tuple[Any, ...] = ()

    @property
    def command(self) -> str:
        return self.kind or "SPARQL"

    @property
    def query_type(self) -> Optional[str]:
        return self.kind

    @property
    def is_supported(self) -> bool:
        return self.supported

    def query_payload(self) -> dict[str, Any]:
        """Return the stable query metadata embedded in a result envelope."""
        return {
            "query": self.text,
            "type": self.kind,
            "unsupported": list(self.unsupported),
        }


class _Unsupported(Exception):
    def __init__(self, feature: str, message: Optional[str] = None):
        super().__init__(message or feature)
        self.feature = feature
        self.message = message or feature

def _operator_name(value: Any) -> str:
    return str(getattr(value, "name", ""))


def _feature_for_operator(name: str) -> str:
    if name in _SUBQUERY_OPERATORS:
        return "SUBQUERY"
    if name.startswith("Aggregate") or name == "AggregateJoin":
        return "AGGREGATE"
    if name.startswith(("Builtin", "BuiltIn", "BUILTIN")):
        return "EXPRESSION"
    if "Path" in name:
        return "PROPERTY PATH"
    if name in _FEATURE_NAMES:
        return _FEATURE_NAMES[name]
    if name in _UPDATE_NAMES:
        return "UPDATE"
    feature = name.upper()
    # Never leak internal algebra node names to users; unknown operators fall
    # back to one closed label that is part of the published capability set.
    return feature if feature in _KNOWN_FEATURES else _SAFE_UNKNOWN_FEATURE



def _contains_aggregate(value: Any, seen: Optional[set[int]] = None) -> bool:
    if seen is None:
        seen = set()
    if isinstance(value, CompValue):
        identifier = id(value)
        if identifier in seen:
            return False
        seen.add(identifier)
        if _operator_name(value).startswith("Aggregate"):
            return True
        return any(_contains_aggregate(child, seen) for child in value.values())
    if isinstance(value, (list, tuple, set)):
        return any(_contains_aggregate(child, seen) for child in value)
    return False


def _walk_comp_values(value: Any, seen: Optional[set[int]] = None) -> Iterable[CompValue]:
    """Yield algebra nodes without walking parser metadata sets."""
    if seen is None:
        seen = set()
    if isinstance(value, CompValue):
        identifier = id(value)
        if identifier in seen:
            return
        seen.add(identifier)
        yield value
        for key, child in value.items():
            if key in {"_vars", "PV", "datasetClause"}:
                continue
            yield from _walk_comp_values(child, seen)
    elif isinstance(value, (list, tuple, set, ParseResults)):
        for child in value:
            yield from _walk_comp_values(child, seen)


def _slice_details(algebra: CompValue) -> tuple[Optional[int], int]:
    current: Any = algebra
    while isinstance(current, CompValue):
        if _operator_name(current) == "Slice":
            length = int(current["length"]) if "length" in current else None
            start = int(current["start"]) if "start" in current else 0
            return length, start
        current = current.get("p")
    return None, 0


def _order_conditions(algebra: CompValue) -> tuple[tuple[Any, str], ...]:
    """Return (expression, direction) pairs; expressions are evaluated later."""
    current: Any = algebra
    while isinstance(current, CompValue):
        if _operator_name(current) == "OrderBy":
            conditions = []
            for item in current.get("expr") or ():
                expr = item.get("expr")
                order = str(item.get("order") or "ASC").upper()
                conditions.append((expr, order))
            return tuple(conditions)
        current = current.get("p")
    return ()


def _projection_variables(algebra: CompValue, text: str) -> tuple[str, ...]:
    current: Any = algebra
    while isinstance(current, CompValue):
        if _operator_name(current) == "Project":
            values = tuple(str(item) for item in (current.get("PV") or ()))
            if re.search(r"\bSELECT\s+(?:\w+\s+)?\*", text, flags=re.IGNORECASE):
                return tuple(sorted(set(values)))
            return values
        current = current.get("p")
    return ()


def _dataset_features(algebra: CompValue) -> tuple[str, ...]:
    clauses = algebra.get("datasetClause") if isinstance(algebra, CompValue) else None
    features: list[str] = []
    for clause in clauses or ():
        if not isinstance(clause, CompValue):
            continue
        if "named" in clause:
            features.append("FROM NAMED")
        elif "default" in clause:
            features.append("FROM")
    return tuple(features)


def _dataset_iris(algebra: CompValue) -> tuple[tuple[Any, ...], tuple[Any, ...]]:
    """Return (FROM defaults, FROM NAMED graphs) as URIRef tuples."""
    default: list[Any] = []
    named: list[Any] = []
    clauses = algebra.get("datasetClause") if isinstance(algebra, CompValue) else None
    for clause in clauses or ():
        if not isinstance(clause, CompValue):
            continue
        if "named" in clause:
            named.append(clause["named"])
        elif "default" in clause:
            default.append(clause["default"])
    return tuple(default), tuple(named)


def _raw_features(parsed: Any) -> list[str]:
    features: list[str] = []
    for operator in _walk_comp_values(parsed):
        name = _operator_name(operator)
        if name in _RAW_FEATURE_NAMES:
            features.append(_RAW_FEATURE_NAMES[name])
        elif name.startswith("Aggregate") or name == "AggregateJoin":
            features.append("AGGREGATE")
        elif name == "GroupOrUnionGraphPattern":
            graphs = operator.get("graph") or ()
            if len(graphs) > 1:
                features.append("UNION")
        elif name == "DatasetClause":
            features.append("FROM NAMED" if "named" in operator else "FROM")
        elif name == "LimitOffsetClauses" and "offset" in operator:
            features.append("OFFSET")
        elif isinstance(operator, CompValue) and operator.get("modifier") in {"DISTINCT", "REDUCED"}:
            features.append(str(operator.get("modifier")))
    return features


def _normalized_text(text: str) -> str:
    return re.sub(r"[\s_-]+", " ", text.strip().upper())


def _looks_like_graph_store(text: str) -> bool:
    normalized = _normalized_text(text)
    if "GRAPH STORE PROTOCOL" in normalized:
        return True
    # Graph Store Protocol requests are HTTP operations, not SPARQL queries.
    # DELETE is also a legal SPARQL Update keyword, so only treat it as HTTP
    # when the text carries an HTTP version marker or names GRAPH.
    if re.match(r"^(GET|POST|PUT|PATCH)\b", normalized):
        return True
    return bool(re.match(r"^DELETE\b", normalized)) and (
        "GRAPH" in normalized or "HTTP/1" in normalized
    )


def _unsupported_query(text: str, feature: str, *, kind: Optional[str] = None) -> SparqlQuery:
    return SparqlQuery(
        text=text,
        kind=kind,
        supported=False,
        unsupported=(feature,),
    )


def _subquery_multiset(operator: CompValue) -> bool:
    """ToMultiSet holding a values table is VALUES, not a subquery."""
    child = operator.get("p")
    return not (isinstance(child, CompValue) and _operator_name(child) == "values")


def parse_sparql(query: str) -> SparqlQuery:
    """Parse and allowlist one SPARQL query without executing it.

    Supported features (SPARQL_SUPPORTED) are accepted; SERVICE, UPDATE,
    Graph Store Protocol and subqueries remain rejected before any dataset
    is touched.
    """
    text = str(query).strip() if query is not None else ""
    if not text:
        return _unsupported_query(text, "SYNTAX")
    if _looks_like_graph_store(text):
        return _unsupported_query(text, "GRAPH STORE PROTOCOL")

    try:
        parsed = parseQuery(text)
    except Exception:
        try:
            parseUpdate(text)
        except Exception:
            return _unsupported_query(text, "SYNTAX")
        return _unsupported_query(text, "UPDATE", kind="UPDATE")

    raw_features = _raw_features(parsed)
    try:
        algebra = translateQuery(parsed).algebra
    except Exception:
        return _unsupported_query(text, "SYNTAX")

    kind = _QUERY_NAMES.get(_operator_name(algebra))
    if kind is None:
        return _unsupported_query(text, "UNSUPPORTED QUERY")

    unsupported: list[str] = [feature for feature in raw_features if feature in SPARQL_UNSUPPORTED]
    for operator in _walk_comp_values(algebra):
        name = _operator_name(operator)
        if name == "GroupOrUnionGraphPattern":
            continue
        if name in {"ToMultiSet", "MultiSet"}:
            if _subquery_multiset(operator):
                unsupported.append("SUBQUERY")
            continue
        if name in _ALLOWED_OPERATORS:
            continue
        if name in {"ServiceGraphPattern"}:
            unsupported.append("SERVICE")
            continue
        if name.upper() in _EXPRESSION_OPERATORS or name.startswith(("Builtin", "BuiltIn", "BUILTIN")):
            continue
        if name.startswith("Aggregate"):
            unsupported.append("AGGREGATE")
            continue
        feature = _feature_for_operator(name)
        if feature in SPARQL_UNSUPPORTED or feature in SPARQL_SUPPORTED:
            unsupported.append(feature)
        elif feature not in _EXPRESSION_OPERATORS:
            unsupported.append(feature)

    unsupported_unique = tuple(dict.fromkeys(
        value for value in unsupported if value not in SPARQL_SUPPORTED
    ))
    if any(value in SPARQL_UNSUPPORTED for value in unsupported_unique):
        unsupported_unique = tuple(value for value in unsupported_unique if value != _SAFE_UNKNOWN_FEATURE)

    limit, offset = _slice_details(algebra)
    conditions = _order_conditions(algebra)
    variables = _projection_variables(algebra, text)
    from_default, from_named = _dataset_iris(algebra)
    return SparqlQuery(
        text=text,
        kind=kind,
        supported=not unsupported_unique,
        unsupported=unsupported_unique,
        algebra=algebra,
        parsed=parsed,
        limit=limit,
        offset=offset,
        variables=variables,
        ordered=bool(conditions),
        order=conditions,
        from_default=from_default,
        from_named=from_named,
    )


def _projection_names(node: CompValue) -> tuple[str, ...]:
    return tuple(str(item) for item in (node.get("PV") or ()))
