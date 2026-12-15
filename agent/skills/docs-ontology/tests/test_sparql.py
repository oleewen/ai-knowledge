"""SPARQL SP2 parser, evaluator, resource-limit and CLI regressions."""
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = Path(__file__).resolve().parents[4]
SCRIPTS_DIR = REPO_ROOT / "agent/skills/docs-ontology/scripts"
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from rdflib import BNode, Dataset, Literal, URIRef  # noqa: E402

from ontology.cli import main  # noqa: E402
from ontology.sparql import (  # noqa: E402
    _Evaluator,
    _LimitExceeded,
    _dataset_graphs,
    execute_sparql,
    parse_sparql,
)
from test_query import create_query_database  # noqa: E402

ASSERTED = URIRef("urn:ai-knowledge:graph:asserted")
INFERRED = URIRef("urn:ai-knowledge:graph:inferred")
P = URIRef("urn:example:p")
Q = URIRef("urn:example:q")
B1 = URIRef("urn:example:b1")
B2 = URIRef("urn:example:b2")
B3 = URIRef("urn:example:b3")
O1 = URIRef("urn:example:o1")
O2 = URIRef("urn:example:o2")
S1 = URIRef("urn:example:s1")
S2 = URIRef("urn:example:s2")
S3 = URIRef("urn:example:s3")


def _dataset() -> Dataset:
    dataset = Dataset()
    default = dataset.default_graph
    default.add((S1, P, O1))
    default.add((S1, Q, O2))
    default.add((S2, P, O1))
    default.add((S3, P, O2))
    dataset.graph(ASSERTED).add((S1, P, O1))
    dataset.graph(ASSERTED).add((S1, P, Literal("asserted")))
    dataset.graph(INFERRED).add((S2, Q, Literal("inferred")))
    return dataset


def _run_cli(argv: list[str]) -> tuple[int, str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = main(argv)
    return code, stdout.getvalue(), stderr.getvalue()


class SparqlTests(unittest.TestCase):
    def setUp(self):
        self.dataset = _dataset()

    def test_multi_pattern_bgp_does_not_stop_after_first_pattern(self):
        join = Dataset()
        graph = join.default_graph
        dead1 = URIRef("urn:example:dead1")
        dead2 = URIRef("urn:example:dead2")
        good = URIRef("urn:example:good")
        graph.add((dead1, P, O1))
        graph.add((dead2, P, O1))
        graph.add((good, P, O1))
        graph.add((good, Q, O1))

        select = execute_sparql(
            join,
            parse_sparql(
                "SELECT ?s WHERE { ?s <urn:example:p> <urn:example:o1> . "
                "?s <urn:example:q> <urn:example:o1> } LIMIT 1"
            ),
            max_rows=1,
        )
        self.assertEqual(select.status, "PASS")
        self.assertEqual([str(row["s"]) for row in select.rows], [str(good)])

        ask = execute_sparql(
            join,
            parse_sparql(
                "ASK WHERE { <urn:example:dead1> <urn:example:p> <urn:example:o1> . "
                "<urn:example:dead1> <urn:example:q> <urn:example:o1> }"
            ),
            max_rows=1,
        )
        self.assertEqual(ask.status, "PASS")
        self.assertFalse(ask.boolean)

        ordered = execute_sparql(
            join,
            parse_sparql(
                "SELECT ?s WHERE { ?s <urn:example:p> <urn:example:o1> . "
                "?s <urn:example:q> <urn:example:o1> } ORDER BY ?s LIMIT 1"
            ),
            max_rows=1,
        )
        self.assertEqual(ordered.status, "PASS")
        self.assertEqual([str(row["s"]) for row in ordered.rows], [str(good)])

        constructed = execute_sparql(
            join,
            parse_sparql(
                "CONSTRUCT { ?s <urn:example:copy> <urn:example:o1> } "
                "WHERE { ?s <urn:example:p> <urn:example:o1> . "
                "?s <urn:example:q> <urn:example:o1> } LIMIT 1"
            ),
            max_rows=1,
        )
        self.assertEqual(constructed.status, "PASS")
        self.assertEqual([str(triple[0]) for triple in constructed.triples], [str(good)])

    def test_named_graph_sorting_checks_timeout(self):
        with mock.patch("ontology.sparql.time.monotonic", side_effect=[0.0, 0.0, 0.0, 2.0] + [2.0] * 50):
            result = execute_sparql(
                self.dataset,
                parse_sparql("SELECT ?g ?s WHERE { GRAPH ?g { ?s ?p ?o } }"),
                timeout_seconds=1,
            )
        self.assertEqual(result.status, "UNSUPPORTED")
        self.assertEqual(result.rows, ())

    def test_dataset_graphs_checks_timeout_while_sorting(self):
        dataset = Dataset()
        dataset.graph(URIRef("urn:example:z"))
        dataset.graph(URIRef("urn:example:a"))

        with mock.patch(
            "ontology.sparql.time.monotonic",
            side_effect=[0.0, 0.0, 0.0, 0.0, 0.0, 2.0] + [2.0] * 10,
        ):
            evaluator = _Evaluator(dataset, max_rows=1000, max_scan=100000, timeout_seconds=1)
            with self.assertRaisesRegex(_LimitExceeded, "SPARQL 查询超时"):
                _dataset_graphs(dataset, evaluator._check_timeout)

    def test_blank_template_construct_skips_bnode_scan_for_empty_rows(self):
        dataset = Dataset()
        for index in range(20):
            dataset.default_graph.add((URIRef(f"urn:example:s{index}"), P, O1))
        queries = {
            "no-match": (
                "CONSTRUCT { _:fresh <urn:example:copy> ?s } "
                "WHERE { ?s <urn:example:p> <urn:example:o2> }"
            ),
            "limit-0": (
                "CONSTRUCT { _:fresh <urn:example:copy> ?s } "
                "WHERE { ?s <urn:example:p> <urn:example:o1> } LIMIT 0"
            ),
        }
        for label, text in queries.items():
            with self.subTest(label=label):
                result = execute_sparql(dataset, parse_sparql(text), max_scan=20)
                self.assertEqual(result.status, "PASS")
                self.assertEqual(result.triples, ())
                self.assertEqual(result.scan_count, 20)

    def test_blank_template_construct_bnode_scan_counts_against_budget(self):
        dataset = Dataset()
        for index in range(20):
            dataset.default_graph.add((URIRef(f"urn:example:s{index}"), P, O1))
        query = parse_sparql(
            "CONSTRUCT { _:fresh <urn:example:copy> ?s } "
            "WHERE { ?s <urn:example:p> <urn:example:o1> }"
        )

        rejected = execute_sparql(dataset, query, max_scan=39)
        self.assertEqual(rejected.status, "UNSUPPORTED")
        self.assertEqual(rejected.triples, ())
        self.assertEqual(rejected.scan_count, 40)

        accepted = execute_sparql(dataset, query, max_scan=40)
        self.assertEqual(accepted.status, "PASS")
        self.assertEqual(len(accepted.triples), 20)
        self.assertEqual(accepted.scan_count, 40)

    def test_blank_free_construct_skips_known_bnode_scan(self):
        dataset = Dataset()
        for index in range(20):
            dataset.default_graph.add((URIRef(f"urn:example:s{index}"), P, O1))
        without_blank = parse_sparql(
            "CONSTRUCT { ?s <urn:example:copy> <urn:example:o1> } "
            "WHERE { ?s <urn:example:p> <urn:example:o1> }"
        )
        with mock.patch.object(
            _Evaluator,
            "_known_bnodes",
            side_effect=AssertionError("blank-node scan must not run"),
        ):
            okay = execute_sparql(dataset, without_blank, max_scan=20)
        self.assertEqual(okay.status, "PASS")

    def test_bgp_select(self):
        query = parse_sparql("SELECT ?s WHERE { ?s <urn:example:p> <urn:example:o1> } ORDER BY ?s")

        self.assertTrue(query.supported)
        self.assertEqual(query.kind, "SELECT")
        result = execute_sparql(self.dataset, query)

        self.assertEqual(result.status, "PASS")
        self.assertEqual(result.variables, ("s",))
        self.assertEqual([str(row["s"]) for row in result.rows], [str(S1), str(S2)])
        payload = result.to_payload()
        self.assertEqual(list(payload), ["status", "command", "query", "results", "coverage", "errors"])
        self.assertEqual(payload["results"][0]["rows"], [{"s": "urn:example:s1"}, {"s": "urn:example:s2"}])

    def test_ask(self):
        true_result = execute_sparql(
            self.dataset,
            parse_sparql("ASK WHERE { <urn:example:s1> <urn:example:p> <urn:example:o1> }"),
        )
        false_result = execute_sparql(
            self.dataset,
            parse_sparql("ASK WHERE { <urn:example:s3> <urn:example:p> <urn:example:o1> }"),
        )

        self.assertTrue(true_result.boolean)
        self.assertFalse(false_result.boolean)
        self.assertTrue(true_result.to_payload()["results"][0]["boolean"])

    def test_construct(self):
        query = parse_sparql(
            "CONSTRUCT { ?s <urn:example:copy> ?o } "
            "WHERE { ?s <urn:example:p> ?o } LIMIT 2"
        )
        result = execute_sparql(self.dataset, query)

        self.assertEqual(result.status, "PASS")
        triples = result.to_payload()["results"][0]["triples"]
        self.assertEqual(len(triples), 2)
        self.assertTrue(all(item["predicate"] == "urn:example:copy" for item in triples))

    def test_graph_clause(self):
        query = parse_sparql(
            "SELECT ?g ?s WHERE { GRAPH ?g { ?s <urn:example:p> <urn:example:o1> } } ORDER BY ?g"
        )
        result = execute_sparql(self.dataset, query)

        self.assertEqual(result.status, "PASS")
        self.assertEqual(
            [(str(row["g"]), str(row["s"])) for row in result.rows],
            [(str(ASSERTED), str(S1))],
        )

    def test_order_limit(self):
        query = parse_sparql(
            "SELECT ?s WHERE { ?s <urn:example:p> ?o } ORDER BY DESC(?s) LIMIT 1"
        )
        result = execute_sparql(self.dataset, query)

        self.assertEqual(result.status, "PASS")
        self.assertEqual(query.limit, 1)
        self.assertEqual([str(row["s"]) for row in result.rows], [str(S3)])


    def test_filter_false_variants_are_rejected_before_execution(self):
        variants = {
            "SELECT": "SELECT ?s WHERE { ?s <urn:example:p> <urn:example:o1> FILTER(false) }",
            "ASK": "ASK WHERE { ?s <urn:example:p> <urn:example:o1> FILTER(0) }",
            "CONSTRUCT": "CONSTRUCT { ?s <urn:example:copy> ?o } WHERE { ?s <urn:example:p> ?o FILTER(false) }",
            "GRAPH": "SELECT ?s WHERE { GRAPH <urn:example:g> { ?s <urn:example:p> <urn:example:o1> FILTER(0) } }",
        }
        for kind, text in variants.items():
            with self.subTest(kind=kind):
                query = parse_sparql(text)
                self.assertFalse(query.supported)
                self.assertEqual(query.unsupported, ("FILTER",))
                result = execute_sparql(None, query)
                self.assertEqual(result.status, "UNSUPPORTED")
                self.assertEqual(result.rows, ())
                self.assertEqual(result.triples, ())

    def test_oversized_limit_and_offset_preflight_without_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing.sqlite3"
            for text, feature in (
                ("SELECT ?s WHERE { ?s ?p ?o } LIMIT 1001", "LIMIT"),
                ("SELECT ?s WHERE { ?s ?p ?o } OFFSET 1", "OFFSET"),
            ):
                with self.subTest(feature=feature):
                    code, stdout, stderr = _run_cli([
                        "sparql",
                        "--query",
                        text,
                        "--db-path",
                        str(missing),
                        "--json",
                    ])
                    self.assertEqual(code, 3, stderr)
                    payload = json.loads(stdout)
                    self.assertEqual(payload["status"], "UNSUPPORTED")
                    self.assertEqual(payload["results"], [])
                    self.assertEqual(payload["errors"][0]["code"], "UNSUPPORTED")
                    if feature == "OFFSET":
                        self.assertEqual(payload["query"]["unsupported"], [feature])

    def test_blank_nodes_join_as_variables_and_construct_fresh_terms(self):
        node = BNode("where-node")
        self.dataset.default_graph.add((node, B1, Literal("x")))
        self.dataset.default_graph.add((node, B2, Literal("y")))

        query = parse_sparql(
            "SELECT ?s WHERE { _:x <urn:example:b1> \"x\" . "
            "_:x <urn:example:b2> \"y\" . "
            "?s <urn:example:p> <urn:example:o1> }"
        )
        result = execute_sparql(self.dataset, query)
        self.assertEqual(result.status, "PASS")
        self.assertEqual({str(row["s"]) for row in result.rows}, {str(S1), str(S2)})

        construct = execute_sparql(
            self.dataset,
            parse_sparql(
                "CONSTRUCT { _:fresh <urn:example:copy> ?s } "
                "WHERE { ?s <urn:example:p> <urn:example:o1> }"
            ),
        )
        self.assertEqual(construct.status, "PASS")
        subjects = [triple[0] for triple in construct.triples]
        self.assertEqual(len(subjects), 2)
        self.assertNotEqual(subjects[0], subjects[1])
        self.assertTrue(all(isinstance(subject, BNode) for subject in subjects))

    def test_limit_and_ask_do_not_cap_intermediate_matches(self):
        limited = execute_sparql(
            self.dataset,
            parse_sparql("SELECT ?s WHERE { ?s <urn:example:p> <urn:example:o1> } LIMIT 1"),
            max_rows=1,
        )
        self.assertEqual(limited.status, "PASS")
        self.assertEqual(len(limited.rows), 1)

        asked = execute_sparql(
            self.dataset,
            parse_sparql("ASK WHERE { ?s <urn:example:p> <urn:example:o1> }"),
            max_rows=1,
        )
        self.assertEqual(asked.status, "PASS")
        self.assertTrue(asked.boolean)

        constructed = execute_sparql(
            self.dataset,
            parse_sparql(
                "CONSTRUCT { ?s <urn:example:copy> <urn:example:o1> } "
                "WHERE { ?s <urn:example:p> <urn:example:o1> } LIMIT 1"
            ),
            max_rows=1,
        )
        self.assertEqual(constructed.status, "PASS")
        self.assertEqual(len(constructed.triples), 1)

    def test_user_variable_cannot_collide_with_internal_blank_node_key(self):
        result = execute_sparql(
            self.dataset,
            parse_sparql(
                "SELECT ?__bnode_0 WHERE { ?__bnode_0 <urn:example:p> <urn:example:o1> }"
            ),
        )
        self.assertEqual(result.status, "PASS")
        self.assertEqual({str(row["__bnode_0"]) for row in result.rows}, {str(S1), str(S2)})

    def test_construct_blank_nodes_are_fresh_and_do_not_reuse_dataset_ids(self):
        existing = BNode("construct-0-0")
        self.dataset.default_graph.add((S3, B3, existing))
        result = execute_sparql(
            self.dataset,
            parse_sparql(
                "CONSTRUCT { _:fresh <urn:example:copy> ?s } "
                "WHERE { ?s <urn:example:p> <urn:example:o1> }"
            ),
        )
        self.assertEqual(result.status, "PASS")
        subjects = [triple[0] for triple in result.triples]
        self.assertEqual(len(subjects), 2)
        self.assertNotIn(existing, subjects)
        self.assertEqual(len(set(subjects)), 2)

    def test_ask_timeout_is_checked_before_result(self):
        with mock.patch("ontology.sparql.time.monotonic", side_effect=[0.0, 0.0, 2.0] + [2.0] * 20):
            result = execute_sparql(
                self.dataset,
                parse_sparql("ASK WHERE { ?s <urn:example:p> <urn:example:o1> }"),
                timeout_seconds=1,
            )
        self.assertEqual(result.status, "UNSUPPORTED")
        self.assertIsNone(result.boolean)

    def test_unsupported_keywords_return_unsupported(self):
        queries = {
            "FILTER": "SELECT ?s WHERE { ?s ?p ?o FILTER(?s = ?o) }",
            "OPTIONAL": "SELECT ?s WHERE { ?s ?p ?o OPTIONAL { ?s ?q ?x } }",
            "UNION": "SELECT ?s WHERE { { ?s ?p ?o } UNION { ?s ?q ?o } }",
            "MINUS": "SELECT ?s WHERE { ?s ?p ?o MINUS { ?s ?q ?o } }",
            "FROM": "SELECT ?s FROM <urn:example:g> WHERE { ?s ?p ?o }",
            "FROM NAMED": "SELECT ?s FROM NAMED <urn:example:g> WHERE { GRAPH ?g { ?s ?p ?o } }",
            "PROPERTY PATH": "SELECT ?s WHERE { ?s <urn:example:p>+ ?o }",
            "AGGREGATE": "SELECT (COUNT(?s) AS ?c) WHERE { ?s ?p ?o }",
            "SERVICE": "SELECT ?s WHERE { SERVICE <urn:example:service> { ?s ?p ?o } }",
            "UPDATE": "INSERT DATA { <urn:example:s> <urn:example:p> <urn:example:o> }",
            "GRAPH STORE PROTOCOL": "GRAPH STORE PROTOCOL",
        }
        for feature, text in queries.items():
            with self.subTest(feature=feature):
                query = parse_sparql(text)
                self.assertFalse(query.supported)
                result = execute_sparql(None, query)
                self.assertEqual(result.status, "UNSUPPORTED")
                self.assertEqual(result.rows, ())
                self.assertEqual(result.triples, ())
                self.assertEqual(result.to_payload()["errors"][0]["code"], "UNSUPPORTED")
                self.assertEqual(result.to_payload()["query"]["unsupported"], [feature])

    def test_resource_limits_return_unsupported(self):
        row_query = parse_sparql("SELECT ?s WHERE { ?s ?p ?o }")
        row_result = execute_sparql(self.dataset, row_query, max_rows=1)
        self.assertEqual(row_result.status, "UNSUPPORTED")
        self.assertEqual(row_result.rows, ())

        scan_query = parse_sparql("SELECT ?s WHERE { ?s ?p ?o }")
        scan_result = execute_sparql(self.dataset, scan_query, max_scan=1)
        self.assertEqual(scan_result.status, "UNSUPPORTED")
        self.assertEqual(scan_result.rows, ())

        limit_query = parse_sparql("SELECT ?s WHERE { ?s ?p ?o } LIMIT 2")
        limit_result = execute_sparql(self.dataset, limit_query, max_rows=1)
        self.assertEqual(limit_result.status, "UNSUPPORTED")

        construct_query = parse_sparql(
            "CONSTRUCT { ?s <urn:example:copy1> <urn:example:o1> . "
            "?s <urn:example:copy2> <urn:example:o1> } "
            "WHERE { ?s <urn:example:p> <urn:example:o1> }"
        )
        construct_result = execute_sparql(self.dataset, construct_query, max_rows=2)
        self.assertEqual(construct_result.status, "UNSUPPORTED")
        self.assertEqual(construct_result.triples, ())

        no_dataset = execute_sparql(None, parse_sparql("SELECT ?s WHERE { ?s ?p ?o }"))
        self.assertEqual(no_dataset.status, "UNSUPPORTED")
        self.assertEqual(no_dataset.rows, ())

        with mock.patch("ontology.sparql.time.monotonic", side_effect=[0.0, 2.0] + [2.0] * 20):
            timeout_result = execute_sparql(
                self.dataset,
                parse_sparql("SELECT ?s WHERE { ?s ?p ?o }"),
                timeout_seconds=1,
            )
        self.assertEqual(timeout_result.status, "UNSUPPORTED")
        self.assertEqual(timeout_result.rows, ())

    def test_preflight_rejections_do_not_load_dataset(self):
        with mock.patch("ontology.query.load_dataset", side_effect=AssertionError("dataset load attempted")):
            for text in (
                "SELECT ?s WHERE { ?s ?p ?o FILTER(false) }",
                "SELECT ?s WHERE { ?s ?p ?o } LIMIT 1001",
                "SELECT ?s WHERE { ?s ?p ?o } OFFSET 1",
            ):
                with self.subTest(text=text):
                    code, stdout, stderr = _run_cli([
                        "sparql",
                        "--query",
                        text,
                        "--db-path",
                        "/definitely/missing.sqlite3",
                        "--json",
                    ])
                    self.assertEqual(code, 3, stderr)
                    payload = json.loads(stdout)
                    self.assertEqual(payload["status"], "UNSUPPORTED")
                    self.assertEqual(payload["results"], [])

    def test_cli_sparql_json_and_unsupported_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db_path = create_query_database(root)
            code, stdout, stderr = _run_cli([
                "sparql",
                "--query",
                "SELECT ?s WHERE { GRAPH ?g { ?s ?p ?o } } LIMIT 1",
                "--db-path",
                str(db_path),
                "--json",
            ])
            self.assertEqual(code, 0, stderr)
            payload = json.loads(stdout)
            self.assertEqual(list(payload), ["status", "command", "query", "results", "coverage", "errors"])
            self.assertEqual(payload["command"], "sparql")
            self.assertEqual(payload["query"]["query"], "SELECT ?s WHERE { GRAPH ?g { ?s ?p ?o } } LIMIT 1")

            code, stdout, stderr = _run_cli([
                "sparql",
                "--query",
                "SELECT ?s WHERE { ?s ?p ?o FILTER(false) }",
                "--db-path",
                str(root / "missing.sqlite3"),
                "--json",
            ])
            self.assertEqual(code, 3, stderr)
            payload = json.loads(stdout)
            self.assertEqual(payload["status"], "UNSUPPORTED")
            self.assertEqual(payload["results"], [])


    def test_cli_no_graph_select_reads_the_four_named_graphs(self):
        """A legal SP2 query without GRAPH must read the default union (spec 6.3)."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db_path = create_query_database(root)
            code, stdout, stderr = _run_cli([
                "sparql",
                "--query",
                "SELECT ?s WHERE { ?s ?p ?o } LIMIT 5",
                "--db-path",
                str(db_path),
                "--json",
            ])
        self.assertEqual(code, 0, stderr)
        payload = json.loads(stdout)
        self.assertEqual(payload["status"], "PASS")
        rows = payload["results"][0]["rows"]
        self.assertGreater(len(rows), 0)
        self.assertTrue(any(str(row["s"]).startswith("urn:ai-knowledge:entity:") for row in rows))
        self.assertEqual(len(payload["coverage"]["graphs"]), 5)

    def test_subquery_is_rejected_at_parse_time_with_a_closed_label(self):
        for text in (
            "SELECT ?s WHERE { { SELECT ?s WHERE { ?s ?p ?o } } }",
            "ASK WHERE { { SELECT ?s WHERE { ?s ?p ?o } } }",
            "SELECT ?s WHERE { { SELECT ?s WHERE { ?s ?p ?o } } . ?s <urn:example:p> <urn:example:o1> }",
        ):
            with self.subTest(text=text):
                query = parse_sparql(text)
                self.assertFalse(query.supported)
                self.assertEqual(query.unsupported, ("SUBQUERY",))
                result = execute_sparql(None, query)
                self.assertEqual(result.status, "UNSUPPORTED")
                self.assertEqual(result.rows, ())
                message = result.to_payload()["errors"][0]["message"]
                self.assertIn("SUBQUERY", message)
                for internal in ("TOMULTISET", "ToMultiSet", "SubSelect"):
                    self.assertNotIn(internal, message)

    def test_subquery_preflight_never_touches_the_database(self):
        with mock.patch("ontology.query.load_dataset", side_effect=AssertionError("dataset load attempted")):
            code, stdout, stderr = _run_cli([
                "sparql",
                "--query",
                "SELECT ?s WHERE { { SELECT ?s WHERE { ?s ?p ?o } } }",
                "--db-path",
                "/definitely/missing.sqlite3",
                "--json",
            ])
        self.assertEqual(code, 3, stderr)
        payload = json.loads(stdout)
        self.assertEqual(payload["status"], "UNSUPPORTED")
        self.assertEqual(payload["results"], [])
        self.assertEqual(payload["query"]["unsupported"], ["SUBQUERY"])
        self.assertNotIn("ToMultiSet", stdout)



if __name__ == "__main__":
    unittest.main()
