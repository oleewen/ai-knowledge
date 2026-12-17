"""SPARQL capability matrix must match the runtime allowlist exactly."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = Path(__file__).resolve().parents[4]
SCRIPTS_DIR = REPO_ROOT / "agent/skills/docs-ontology/scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from ontology.sparql import SPARQL_LIMITS, SPARQL_SUPPORTED, SPARQL_UNSUPPORTED, parse_sparql  # noqa: E402

CAPABILITIES = REPO_ROOT / "agent/modules/knowledge/ontology/model/generated/capabilities.json"
TODO_LIST = REPO_ROOT / "TODO-LIST.md"


class SparqlCapabilityTests(unittest.TestCase):
    def test_capabilities_json_matches_parser_whitelist(self):
        payload = json.loads(CAPABILITIES.read_text(encoding="utf-8"))
        matrix = payload["sparql"]
        expected = {
            "FILTER",
            "OPTIONAL",
            "UNION",
            "MINUS",
            "FROM",
            "FROM NAMED",
            "PROPERTY PATH",
            "AGGREGATE",
            "SERVICE",
            "UPDATE",
            "GRAPH STORE PROTOCOL",
            "OFFSET",
            "BIND",
            "DISTINCT",
            "REDUCED",
            "VALUES",
            "ORDER EXPRESSION",
            "SUBQUERY",
        }
        self.assertEqual(set(matrix["supported"]), set(SPARQL_SUPPORTED))
        self.assertEqual(set(matrix["unsupported"]), expected)
        self.assertEqual(set(SPARQL_UNSUPPORTED), expected)
        self.assertEqual(matrix["limits"], dict(SPARQL_LIMITS))
        self.assertEqual(matrix["limits"], {
            "max_rows": 1000,
            "max_scan": 100000,
            "timeout_seconds": 5,
        })

    def test_real_parser_outcomes_are_closed_world(self):
        probes = {
            "FILTER": "SELECT ?s WHERE { ?s ?p ?o FILTER(false) }",
            "OPTIONAL": "SELECT ?s WHERE { ?s ?p ?o OPTIONAL { ?s ?q ?x } }",
            "UNION": "SELECT ?s WHERE { { ?s ?p ?o } UNION { ?s ?q ?o } }",
            "MINUS": "SELECT ?s WHERE { ?s ?p ?o MINUS { ?s ?q ?o } }",
            "FROM": "SELECT ?s FROM <urn:g> WHERE { ?s ?p ?o }",
            "FROM NAMED": "SELECT ?s FROM NAMED <urn:g> WHERE { GRAPH ?g { ?s ?p ?o } }",
            "PROPERTY PATH": "SELECT ?s WHERE { ?s <urn:p>+ ?o }",
            "AGGREGATE": "SELECT (COUNT(?s) AS ?c) WHERE { ?s ?p ?o }",
            "SERVICE": "SELECT ?s WHERE { SERVICE <urn:s> { ?s ?p ?o } }",
            "UPDATE": "INSERT DATA { <urn:s> <urn:p> <urn:o> }",
            "GRAPH STORE PROTOCOL": "GRAPH STORE PROTOCOL",
            "OFFSET": "SELECT ?s WHERE { ?s ?p ?o } OFFSET 1",
            "BIND": "SELECT ?s WHERE { ?s ?p ?o BIND(?s AS ?copy) }",
            "DISTINCT": "SELECT DISTINCT ?s WHERE { ?s ?p ?o }",
            "REDUCED": "SELECT REDUCED ?s WHERE { ?s ?p ?o }",
            "VALUES": "SELECT ?s WHERE { VALUES ?s { <urn:s1> } }",
            "ORDER EXPRESSION": "SELECT ?s WHERE { ?s ?p ?o } ORDER BY STR(?s)",
            "SUBQUERY": "SELECT ?s WHERE { { SELECT ?s WHERE { ?s ?p ?o } } }",
        }
        for feature, text in probes.items():
            with self.subTest(feature=feature):
                query = parse_sparql(text)
                self.assertFalse(query.supported)
                self.assertTrue(set(query.unsupported).issubset(set(SPARQL_UNSUPPORTED)))
                self.assertIn(feature, query.unsupported)

    def test_unsupported_sparql_has_single_followup(self):
        entries = [
            line for line in TODO_LIST.read_text(encoding="utf-8").splitlines()
            if line.startswith("- [ ]") and "SPARQL" in line
        ]
        self.assertEqual(len(entries), 1)
        for feature in ("FILTER", "OPTIONAL", "UNION", "MINUS", "FROM", "属性路径", "聚合"):
            self.assertIn(feature, entries[0])


if __name__ == "__main__":
    unittest.main()
