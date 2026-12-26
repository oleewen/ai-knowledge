"""Ticket #09 acceptance: UC/AC/API entrypoints, events and external evidence."""
from __future__ import annotations
import json, sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]; AGENT=ROOT/"agent"; SCHEMA=AGENT/"modules/knowledge/ontology/model/schemas/schema.json"
if str(AGENT) not in sys.path: sys.path.insert(0,str(AGENT))
from modules.knowledge.ontology.model import edge_rules

class Entrypoints09Tests(unittest.TestCase):
    def setUp(self): self.s=json.loads(SCHEMA.read_text())
    def test_schema_declares_entrypoint_contract(self):
        cfg=self.s["constraints"]["entrypoints"]
        for k in ("ft_requires_local_sc","uc_to_api","entry_unique_as","entry_unique_ms","event_contract_many_to_many","external_dependency_evidence"):
            self.assertTrue(cfg[k],k)
        self.assertEqual(cfg["protocols"],["HTTP","RPC","EVENT","JOB"])
    def test_ft_local_sc_and_uc_entry_trace(self):
        ft=edge_rules.entrypoint_findings({"meta":{"hierarchy":"FT","type":"Feature","id":"FT-A"},"edges":[]},self.s)
        self.assertTrue(any(x[0]=="UNVERIFIED" and "SC" in x[2] for x in ft))
        uc=edge_rules.entrypoint_findings({"meta":{"hierarchy":"UC","type":"Use Case","id":"UC-A"},"edges":[("uses_to","AC-A")]},self.s)
        self.assertTrue(any(x[0]=="PASS" and "AC" in x[2] for x in uc))
        self.assertFalse(any(x[0]=="PASS" and "API" in x[2] for x in uc))
    def test_protocols_and_cross_ms_page_rejection(self):
        bad=edge_rules.entrypoint_findings({"meta":{"hierarchy":"API","type":"API Endpoint","id":"API-A","protocol":"PAGE"},"edges":[]},self.s)
        self.assertTrue(any(x[0]=="FAIL" for x in bad))
        multi=edge_rules.entrypoint_findings({"meta":{"hierarchy":"API","type":"API Endpoint","id":"API-B","protocol":"HTTP"},"edges":[("implements_to","AC-A"),("implements_to","AC-B"),("implements_to","MS-A"),("implements_to","MS-B")]},self.s)
        self.assertTrue(any(x[0]=="FAIL" for x in multi))
        self.assertTrue(any(x[0]=="PASS" and "HTTP" in x[2] for x in edge_rules.entrypoint_findings({"meta":{"hierarchy":"API","type":"API Endpoint","id":"API-C","protocol":"HTTP"},"edges":[]},self.s)))
    def test_event_contract_and_external_evidence(self):
        api=edge_rules.entrypoint_findings({"meta":{"hierarchy":"API","type":"API Endpoint","id":"API-E","protocol":"EVENT","event_contract":["EVT-A","EVT-B"],"external_dependency":["X"]},"edges":[]},self.s)
        self.assertTrue(any(x[0]=="PASS" and "事件" in x[2] for x in api))
        self.assertTrue(any(x[0]=="UNVERIFIED" and "外部依赖" in x[2] for x in api))
