"""Ticket #07 acceptance: product behavior, client interaction and authorization."""
from __future__ import annotations
import json, unittest, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
AGENT=ROOT/"agent"
SCHEMA=AGENT/"modules/knowledge/ontology/model/schemas/schema.json"
if str(AGENT) not in sys.path: sys.path.insert(0,str(AGENT))
from modules.knowledge.ontology.model import edge_rules

class ProductBehavior07Tests(unittest.TestCase):
    def setUp(self): self.schema=json.loads(SCHEMA.read_text())
    def test_schema_declares_product_behavior_contract(self):
        cfg=self.schema["constraints"]["product_behavior"]
        self.assertEqual(cfg["entry_types"],["HTTP","RPC","EVENT","JOB"])
        self.assertIn("PAGE",cfg["forbid_entry_types"])
        self.assertTrue(cfg["uc_parent_fr"]); self.assertTrue(cfg["sr_parent_fr"])
        for key in ("permissions","authorization_scope","entry_type","client_only","side_effects"):
            self.assertIn(key,self.schema["properties"]["meta"])
    def test_uc_and_sr_ownership_and_pure_client_uc(self):
        ok=edge_rules.product_behavior_findings({"meta":{"hierarchy":"UC","type":"Use Case","id":"UC-A","client_only":True},"edges":[("parent","FR-A")]},self.schema)
        self.assertFalse([x for x in ok if x[0]=="FAIL"],ok)
        bad=edge_rules.product_behavior_findings({"meta":{"hierarchy":"SR","type":"System Rule","id":"SR-A"},"edges":[("parent","SC-A")]},self.schema)
        self.assertTrue(any(x[0]=="FAIL" and "FR" in x[2] for x in bad),bad)
    def test_page_entry_is_rejected_and_http_is_accepted(self):
        page=edge_rules.product_behavior_findings({"meta":{"hierarchy":"API","type":"API Endpoint","id":"API-A","entry_type":"PAGE"},"edges":[]},self.schema)
        self.assertTrue(any(x[0]=="FAIL" and "PAGE" in x[2] for x in page))
        http=edge_rules.product_behavior_findings({"meta":{"hierarchy":"API","type":"API Endpoint","id":"API-B","entry_type":"HTTP"},"edges":[]},self.schema)
        self.assertFalse([x for x in http if x[0]=="FAIL"],http)
    def test_role_permission_matrix_requires_operation_scope(self):
        ok=edge_rules.product_behavior_findings({"meta":{"hierarchy":"RR","type":"Responsibility Role","id":"RR-A","permissions":["query:order"]},"edges":[]},self.schema)
        self.assertTrue(any(x[0]=="PASS" and "权限" in x[2] for x in ok))
        bad=edge_rules.product_behavior_findings({"meta":{"hierarchy":"RR","type":"Responsibility Role","id":"RR-B","permissions":[""]},"edges":[]},self.schema)
        self.assertTrue(any(x[0]=="FAIL" for x in bad))
