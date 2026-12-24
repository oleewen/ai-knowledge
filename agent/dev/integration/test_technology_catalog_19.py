"""Ticket #19 acceptance: enterprise TC/TPL catalog, platform governance and consumption separation."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
AGENT = REPO / "agent"
if str(AGENT) not in sys.path:
    sys.path.insert(0, str(AGENT))

SCHEMA = AGENT / "modules/knowledge/ontology/model/schemas/schema.json"
from modules.knowledge.ontology.model import edge_rules  # noqa: E402


class TechnologyCatalog19Tests(unittest.TestCase):
    def setUp(self):
        self.schema = json.loads(SCHEMA.read_text(encoding="utf-8"))

    def test_tc_enterprise_only_and_cancelled_ts(self):
        types = {item["hierarchy"]: item for item in self.schema["classes"]["types"]}
        self.assertEqual(types["TC"]["layer"], "enterprise")
        self.assertNotIn("levels", types["TC"])
        self.assertEqual(types["TPL"]["layer"], "enterprise")
        self.assertNotIn("TS", types)
        self.assertTrue(self.schema["constraints"]["technology_catalog"]["tc_may_have_no_platform"])
        findings = edge_rules.technology_findings(
            {"hierarchy": "TC", "type": "Technical Capability", "perspective": "technical"},
            "", self.schema,
        )
        self.assertTrue(any(x[0] == "PASS" and "暂无平台" in x[2] for x in findings), findings)

    def test_tc_tpl_many_to_many_and_system_platform_separation(self):
        relations = self.schema["relations"]["allowed_edges"]
        self.assertIn("TC→TC", relations["parent"])
        self.assertIn("SYS→TPL", relations["uses_to"])
        self.assertIn("SYS→TPL", relations["implements_to"])
        findings = edge_rules.technology_findings(
            {"hierarchy": "SYS", "type": "System", "perspective": "technical",
             "implementation_systems": ["SYS-A", "SYS-B"],
             "consumer_systems": ["SYS-C"], "platform_selection_reason": "reliability"},
            "", self.schema,
        )
        self.assertTrue(any(x[0] == "PASS" and "实现与消费分列" in x[2] for x in findings), findings)

    def test_platform_governance_and_embedded_service_catalog(self):
        meta = {"hierarchy": "TPL", "type": "Technical Platform", "perspective": "technical",
                "platform_owner": "platform-team", "platform_scope": "internal",
                "platform_admission": "review", "platform_recommendation": "recommended",
                "platform_restrictions": "no secrets", "platform_retirement": "planned",
                "platform_exceptions": ["legacy"], "platform_lifecycle": "active",
                "service_catalog": ["MQ"], "service_level": "gold",
                "service_constraints": "tenant isolated", "service_access": "ref:runbook"}
        findings = edge_rules.technology_findings(meta, "", self.schema)
        self.assertTrue(any(x[0] == "PASS" and "平台责任与治理目录" in x[2] for x in findings), findings)
        tpl = self.schema["profiles"]["entity"]["hierarchy_fields"]["TPL"]
        for field in ("platform_owner", "platform_scope", "service_catalog", "service_access"):
            self.assertIn(field, tpl["optional"])

    def test_external_platform_without_internal_system_and_catalog_fields_are_known(self):
        meta = self.schema["properties"]["meta"]
        for field in ("platform_owner", "platform_scope", "platform_admission", "platform_recommendation",
                      "platform_restrictions", "platform_retirement", "platform_exceptions",
                      "platform_lifecycle", "service_catalog", "service_level",
                      "service_constraints", "service_access", "implementation_systems",
                      "consumer_systems", "platform_selection_reason"):
            self.assertIn(field, meta)


if __name__ == "__main__":
    unittest.main()
