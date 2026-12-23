"""SPARQL 扩展能力回归：表达式、组合、聚合、路径与数据集子句。

覆盖 v1 剩余能力：FILTER、OPTIONAL、UNION、MINUS、FROM、FROM NAMED、
属性路径、聚合、OFFSET、BIND、DISTINCT、REDUCED、VALUES 与 ORDER EXPRESSION。
SERVICE / UPDATE / Graph Store Protocol / 子查询保持拒绝，资源上限不得返回部分结果。
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve()
_AGENT = _HERE.parents[5]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from rdflib import Dataset, Literal, URIRef  # noqa: E402

from modules.knowledge.ontology.query import sparql  # noqa: E402


EX = "http://example.org/"
A, B, C = URIRef(EX + "a"), URIRef(EX + "b"), URIRef(EX + "c")
P, Q, R = URIRef(EX + "p"), URIRef(EX + "q"), URIRef(EX + "r")
G1, G2 = URIRef(EX + "g1"), URIRef(EX + "g2")


def dataset() -> Dataset:
    ds = Dataset()
    g = ds.default_graph
    g.add((A, P, Literal(1)))
    g.add((A, Q, B))
    g.add((B, P, Literal(2)))
    g.add((B, R, Literal(3)))
    g.add((C, P, Literal(5)))
    g.add((C, R, Literal(7)))
    return ds


def run(query: str, ds: Dataset | None = None):
    parsed = sparql.parse_sparql(query)
    return parsed, sparql.execute_sparql(ds or dataset(), parsed)


def values(rows, var: str) -> list:
    return sorted(str(row[var]) for row in rows)


class SparqlFilterAndBindTests(unittest.TestCase):
    def test_filter_keeps_matching_rows(self):
        parsed, result = run("SELECT ?s ?o WHERE { ?s <http://example.org/p> ?o . FILTER(?o > 1) }")
        self.assertTrue(parsed.supported)
        self.assertEqual(result.status, "PASS")
        self.assertEqual(values(result.rows, "s"), [str(B), str(C)])

    def test_filter_comparison_and_logical_ops(self):
        parsed, result = run(
            "SELECT ?s WHERE { ?s <http://example.org/p> ?o . "
            "FILTER(?o >= 2 && (?o < 6 || ?o = 7)) }"
        )
        self.assertEqual(result.status, "PASS")
        self.assertEqual(values(result.rows, "s"), [str(B), str(C)])

    def test_filter_not_expression(self):
        _, result = run("SELECT ?s WHERE { ?s <http://example.org/p> ?o . FILTER(!(?o < 2)) }")
        self.assertEqual(result.status, "PASS")
        self.assertEqual(values(result.rows, "s"), [str(B), str(C)])

    def test_bind_extends_rows(self):
        parsed, result = run("SELECT ?s ?n WHERE { ?s <http://example.org/p> ?o . BIND(?o * 2 AS ?n) }")
        self.assertTrue(parsed.supported)
        self.assertEqual(result.status, "PASS")
        self.assertEqual(sorted(str(r["n"]) for r in result.rows), ["10", "2", "4"])

    def test_bind_with_string_function(self):
        _, result = run('SELECT ?s WHERE { ?s <http://example.org/p> ?o . BIND(STR(?o) AS ?t) FILTER(?t = "5") }')
        self.assertEqual(result.status, "PASS")
        self.assertEqual(values(result.rows, "s"), [str(C)])


class SparqlOptionalAndUnionTests(unittest.TestCase):
    def test_optional_keeps_left_rows(self):
        parsed, result = run(
            "SELECT ?s ?r WHERE { ?s <http://example.org/p> ?o . "
            "OPTIONAL { ?s <http://example.org/r> ?r } }"
        )
        self.assertTrue(parsed.supported)
        self.assertEqual(result.status, "PASS")
        by_s = {str(row["s"]): row for row in result.rows}
        self.assertEqual(sorted(by_s), [str(A), str(B), str(C)])
        self.assertNotIn("r", by_s[str(A)])
        self.assertEqual(str(by_s[str(B)]["r"]), str(Literal(3)))

    def test_optional_with_filter_expression(self):
        _, result = run(
            "SELECT ?s ?r WHERE { ?s <http://example.org/p> ?o . "
            "OPTIONAL { ?s <http://example.org/r> ?r FILTER(?r > 4) } }"
        )
        self.assertEqual(result.status, "PASS")
        by_s = {str(row["s"]): row for row in result.rows}
        self.assertIn(str(C), by_s)
        self.assertEqual(str(by_s[str(C)]["r"]), str(Literal(7)))
        self.assertNotIn("r", by_s[str(B)])

    def test_union_combines_branches(self):
        parsed, result = run(
            "SELECT ?s ?o WHERE { { ?s <http://example.org/q> ?o } "
            "UNION { ?s <http://example.org/r> ?o } }"
        )
        self.assertTrue(parsed.supported)
        self.assertEqual(result.status, "PASS")
        self.assertEqual(values(result.rows, "s"), [str(A), str(B), str(C)])


class SparqlMinusAndValuesTests(unittest.TestCase):
    def test_minus_removes_shared_businesss(self):
        parsed, result = run(
            "SELECT ?s WHERE { ?s <http://example.org/p> ?o . "
            "MINUS { ?s <http://example.org/r> ?x } }"
        )
        self.assertTrue(parsed.supported)
        self.assertEqual(result.status, "PASS")
        self.assertEqual(values(result.rows, "s"), [str(A)])

    def test_values_binds_inline_rows(self):
        parsed, result = run(
            "SELECT ?s ?o WHERE { VALUES ?s { <http://example.org/a> <http://example.org/c> } "
            "?s <http://example.org/p> ?o }"
        )
        self.assertTrue(parsed.supported)
        self.assertEqual(result.status, "PASS")
        self.assertEqual(values(result.rows, "s"), [str(A), str(C)])

    def test_values_does_not_mutate_dataset(self):
        ds = dataset()
        before = len(list(ds.default_graph))
        _, result = run("SELECT * WHERE { VALUES ?s { <http://example.org/a> } ?s <http://example.org/p> ?o }", ds)
        self.assertEqual(result.status, "PASS")
        self.assertEqual(len(list(ds.default_graph)), before)


class SparqlModifierTests(unittest.TestCase):
    def test_distinct_removes_duplicates(self):
        parsed, result = run("SELECT DISTINCT ?p WHERE { ?s ?p ?o }")
        self.assertTrue(parsed.supported)
        self.assertEqual(result.status, "PASS")
        self.assertEqual(sorted(str(r["p"]) for r in result.rows), sorted(str(p) for p in (P, Q, R)))

    def test_reduced_is_accepted(self):
        parsed, result = run("SELECT REDUCED ?s WHERE { ?s <http://example.org/p> ?o }")
        self.assertTrue(parsed.supported)
        self.assertEqual(result.status, "PASS")
        self.assertEqual(len(result.rows), 3)

    def test_offset_skips_rows(self):
        parsed, result = run(
            "SELECT ?s WHERE { ?s <http://example.org/p> ?o } ORDER BY ?s LIMIT 1 OFFSET 1"
        )
        self.assertTrue(parsed.supported)
        self.assertEqual(result.status, "PASS")
        self.assertEqual([str(row["s"]) for row in result.rows], [str(B)])

    def test_order_by_expression(self):
        parsed, result = run(
            "SELECT ?s WHERE { ?s <http://example.org/p> ?o } ORDER BY DESC(STR(?o))"
        )
        self.assertTrue(parsed.supported)
        self.assertEqual(result.status, "PASS")
        self.assertEqual([str(row["s"]) for row in result.rows], [str(C), str(B), str(A)])


class SparqlAggregateTests(unittest.TestCase):
    def test_count_with_group_by(self):
        parsed, result = run(
            "SELECT ?s (COUNT(?o) AS ?n) WHERE { ?s ?p ?o } GROUP BY ?s ORDER BY ?s"
        )
        self.assertTrue(parsed.supported)
        self.assertEqual(result.status, "PASS")
        counts = {str(row["s"]): str(row["n"]) for row in result.rows}
        self.assertEqual(counts[str(A)], "2")
        self.assertEqual(counts[str(B)], "2")
        self.assertEqual(counts[str(C)], "2")

    def test_aggregates_and_having(self):
        _, result = run(
            "SELECT (COUNT(?s) AS ?n) (SUM(?o) AS ?total) WHERE { ?s <http://example.org/p> ?o }"
        )
        self.assertEqual(result.status, "PASS")
        self.assertEqual(str(result.rows[0]["n"]), "3")
        self.assertEqual(str(result.rows[0]["total"]), "8")

    def test_aggregate_having_filters_groups(self):
        _, result = run(
            "SELECT ?s WHERE { ?s <http://example.org/p> ?o } GROUP BY ?s HAVING (COUNT(?o) > 1)"
        )
        self.assertEqual(result.status, "PASS")
        self.assertEqual(result.rows, ())


class SparqlPropertyPathTests(unittest.TestCase):
    def test_sequence_path(self):
        parsed, result = run("SELECT ?s ?o WHERE { ?s <http://example.org/q>/<http://example.org/p> ?o }")
        self.assertTrue(parsed.supported)
        self.assertEqual(result.status, "PASS")
        self.assertEqual(values(result.rows, "s"), [str(A)])
        self.assertEqual(str(result.rows[0]["o"]), str(Literal(2)))

    def test_inverse_and_alternative_paths(self):
        _, result = run("SELECT ?s WHERE { ?s ^<http://example.org/q> <http://example.org/a> }")
        self.assertEqual(result.status, "PASS")
        self.assertEqual(values(result.rows, "s"), [str(B)])
        _, alt = run("SELECT ?s ?o WHERE { ?s (<http://example.org/q>|<http://example.org/r>) ?o }")
        self.assertEqual(alt.status, "PASS")
        self.assertEqual(values(alt.rows, "s"), [str(A), str(B), str(C)])

    def test_optional_and_zero_or_more_paths(self):
        _, one = run("SELECT ?o WHERE { <http://example.org/a> <http://example.org/q>? ?o }")
        self.assertEqual(one.status, "PASS")
        self.assertEqual(values(one.rows, "o"), [str(A), str(B)])
        _, star = run("SELECT ?o WHERE { <http://example.org/a> <http://example.org/q>* ?o }")
        self.assertEqual(star.status, "PASS")
        self.assertEqual(values(star.rows, "o"), [str(A), str(B)])

    def test_one_or_more_path_finds_reachable(self):
        _, result = run("SELECT ?o WHERE { <http://example.org/a> <http://example.org/q>+ ?o }")
        self.assertEqual(result.status, "PASS")
        self.assertEqual(values(result.rows, "o"), [str(B)])


class SparqlDatasetClauseTests(unittest.TestCase):
    def _named(self) -> Dataset:
        ds = Dataset()
        ds.graph(G1).add((A, P, Literal(1)))
        ds.graph(G2).add((B, P, Literal(2)))
        return ds

    def test_from_named_and_graph(self):
        parsed, result = run(
            "SELECT ?g ?s WHERE { GRAPH ?g { ?s <http://example.org/p> ?o } }", self._named()
        )
        self.assertTrue(parsed.supported)
        self.assertEqual(result.status, "PASS")
        pairs = sorted((str(r["g"]), str(r["s"])) for r in result.rows)
        self.assertEqual(pairs, [(str(G1), str(A)), (str(G2), str(B))])

    def test_from_default_graph_selects_named_graph(self):
        parsed, result = run(
            "SELECT ?s FROM <http://example.org/g1> WHERE { ?s <http://example.org/p> ?o }", self._named()
        )
        self.assertTrue(parsed.supported)
        self.assertEqual(result.status, "PASS")
        self.assertEqual(values(result.rows, "s"), [str(A)])

    def test_from_named_limits_graph_variable(self):
        _, result = run(
            "SELECT ?g ?s FROM NAMED <http://example.org/g2> WHERE { GRAPH ?g { ?s <http://example.org/p> ?o } }",
            self._named(),
        )
        self.assertEqual(result.status, "PASS")
        pairs = [(str(r["g"]), str(r["s"])) for r in result.rows]
        self.assertEqual(pairs, [(str(G2), str(B))])


class SparqlStillRejectedTests(unittest.TestCase):
    def test_service_update_and_protocol_stay_unsupported(self):
        for query, label in (
            ("SELECT * WHERE { SERVICE <http://x> { ?s ?p ?o } }", "SERVICE"),
            ("INSERT DATA { <http://a> <http://b> <http://c> }", "UPDATE"),
            ("GET http://example.org/sparql HTTP/1.1", "GRAPH STORE PROTOCOL"),
        ):
            with self.subTest(label=label):
                parsed = sparql.parse_sparql(query)
                self.assertFalse(parsed.supported)
                self.assertIn(label, parsed.unsupported)

    def test_resource_limits_do_not_return_partial_rows(self):
        parsed = sparql.parse_sparql("SELECT ?s WHERE { ?s <http://example.org/p> ?o } LIMIT 10")
        result = sparql.execute_sparql(dataset(), parsed, max_rows=1)
        self.assertEqual(result.status, "UNSUPPORTED")
        self.assertEqual(result.rows, ())

    def test_scan_limit_returns_no_rows(self):
        parsed = sparql.parse_sparql("SELECT ?s WHERE { ?s <http://example.org/p> ?o }")
        result = sparql.execute_sparql(dataset(), parsed, max_scan=1)
        self.assertEqual(result.status, "UNSUPPORTED")
        self.assertEqual(result.rows, ())


if __name__ == "__main__":
    unittest.main()


class SparqlBlankNodePatternTests(unittest.TestCase):
    def test_blank_node_pattern_acts_as_scoped_variable(self):
        from rdflib import BNode, Dataset, URIRef

        ds = Dataset()
        g = ds.default_graph
        subject, predicate, other = URIRef(EX + "a"), URIRef(EX + "p"), URIRef(EX + "q")
        node = BNode("x")
        g.add((subject, predicate, node))
        g.add((node, other, Literal(1)))
        parsed = sparql.parse_sparql(
            "SELECT ?o WHERE { <http://example.org/a> <http://example.org/p> [ <http://example.org/q> ?o ] }"
        )
        result = sparql.execute_sparql(ds, parsed)
        self.assertEqual(result.status, "PASS")
        self.assertEqual([str(row["o"]) for row in result.rows], ["1"])


class SparqlCapabilityMatrixTests(unittest.TestCase):
    """声明清单、schema、生成产物与实现必须一致。"""

    def _repo(self) -> Path:
        return _HERE.parents[6]

    def test_declared_supported_and_unsupported_are_disjoint(self):
        self.assertEqual(set(sparql.SPARQL_SUPPORTED) & set(sparql.SPARQL_UNSUPPORTED), set())

    def test_each_declared_supported_feature_has_positive_case(self):
        cases = {
            "BGP": "SELECT ?s WHERE { ?s <http://example.org/p> ?o }",
            "SELECT": "SELECT ?s WHERE { ?s <http://example.org/p> ?o }",
            "ASK": "ASK { ?s <http://example.org/p> ?o }",
            "CONSTRUCT": "CONSTRUCT { ?s <http://example.org/x> ?o } WHERE { ?s <http://example.org/p> ?o }",
            "GRAPH": "SELECT ?g WHERE { GRAPH ?g { ?s ?p ?o } }",
            "ORDER": "SELECT ?s WHERE { ?s <http://example.org/p> ?o } ORDER BY ?s",
            "LIMIT": "SELECT ?s WHERE { ?s <http://example.org/p> ?o } LIMIT 2",
            "FILTER": "SELECT ?s WHERE { ?s <http://example.org/p> ?o . FILTER(?o > 0) }",
            "OPTIONAL": "SELECT ?s ?r WHERE { ?s <http://example.org/p> ?o . OPTIONAL { ?s <http://example.org/r> ?r } }",
            "UNION": "SELECT ?s WHERE { { ?s <http://example.org/q> ?o } UNION { ?s <http://example.org/r> ?o } }",
            "MINUS": "SELECT ?s WHERE { ?s <http://example.org/p> ?o . MINUS { ?s <http://example.org/r> ?x } }",
            "FROM": "SELECT ?s FROM <http://example.org/g> WHERE { ?s ?p ?o }",
            "FROM NAMED": "SELECT ?g WHERE { GRAPH ?g { ?s ?p ?o } }",
            "PROPERTY PATH": "SELECT ?o WHERE { ?s <http://example.org/q>/<http://example.org/p> ?o }",
            "AGGREGATE": "SELECT (COUNT(?s) AS ?n) WHERE { ?s <http://example.org/p> ?o }",
            "OFFSET": "SELECT ?s WHERE { ?s <http://example.org/p> ?o } ORDER BY ?s OFFSET 1",
            "BIND": "SELECT ?s WHERE { ?s <http://example.org/p> ?o . BIND(?o + 1 AS ?n) }",
            "DISTINCT": "SELECT DISTINCT ?s WHERE { ?s <http://example.org/p> ?o }",
            "REDUCED": "SELECT REDUCED ?s WHERE { ?s <http://example.org/p> ?o }",
            "VALUES": "SELECT ?s WHERE { VALUES ?s { <http://example.org/a> } ?s <http://example.org/p> ?o }",
            "ORDER EXPRESSION": "SELECT ?s WHERE { ?s <http://example.org/p> ?o } ORDER BY DESC(STR(?o))",
        }
        self.assertEqual(set(cases), set(sparql.SPARQL_SUPPORTED))
        for feature, query in cases.items():
            with self.subTest(feature=feature):
                parsed = sparql.parse_sparql(query)
                self.assertTrue(parsed.supported, f"{feature}: {parsed.unsupported}")

    def test_model_schema_and_generated_capabilities_match_implementation(self):
        import json

        repo = self._repo()
        schema = json.loads((repo / "agent/modules/knowledge/ontology/model/schemas/schema.json").read_text(encoding="utf-8"))
        generated = json.loads((repo / "agent/modules/knowledge/ontology/model/generated/capabilities.json").read_text(encoding="utf-8"))
        for label, data in (("schema", schema), ("generated", generated)):
            with self.subTest(source=label):
                declared = data["capabilities"]["sparql"] if label == "schema" else data["sparql"]
                self.assertEqual(list(declared["supported"]), list(sparql.SPARQL_SUPPORTED))
                self.assertEqual(list(declared["unsupported"]), list(sparql.SPARQL_UNSUPPORTED))
                self.assertEqual(declared["limits"], dict(sparql.SPARQL_LIMITS))
