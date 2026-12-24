"""Ticket #08 acceptance: APP/MS/BC, SC/AC/AB ownership and cross-context collaboration."""
from __future__ import annotations
import json, sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]; AGENT=ROOT/"agent"; SCHEMA=AGENT/"modules/knowledge/ontology/model/schemas/schema.json"
if str(AGENT) not in sys.path: sys.path.insert(0,str(AGENT))
from modules.knowledge.ontology.model import edge_rules

class ServiceCapabilities08Tests(unittest.TestCase):
    def setUp(self): self.s=json.loads(SCHEMA.read_text())
    def test_schema_declares_capability_contract(self):
        cfg=self.s["constraints"]["service_capabilities"]
        for k in ("app_requires_ms","ms_unique_bc","sc_requires_ac","ac_unique_ms","ac_unique_primary_sc","business_ac_requires_ab","technical_sc_tc"):
            self.assertTrue(cfg[k],k)
    def test_app_requires_ms_and_ms_unique_bc(self):
        app=edge_rules.service_capability_findings({"meta":{"hierarchy":"APP","type":"Application","id":"APP-A","single_app":False},"edges":[]},self.s)
        self.assertTrue(any(x[0]=="FAIL" and "MS" in x[2] for x in app))
        bad=edge_rules.service_capability_findings({"meta":{"hierarchy":"MS","type":"Microservice","id":"MS-A"},"edges":[("maps_to","BC-A"),("maps_to","BC-B")]},self.s)
        self.assertTrue(any(x[0]=="FAIL" and "BC" in x[2] for x in bad))
    def test_sc_needs_ac_and_business_ac_needs_ab(self):
        sc=edge_rules.service_capability_findings({"meta":{"hierarchy":"SC","type":"System Capability","id":"SC-A","technical_sc":True},"edges":[]},self.s)
        self.assertTrue(any(x[0]=="FAIL" and "AC" in x[2] for x in sc))
        ac=edge_rules.service_capability_findings({"meta":{"hierarchy":"AC","type":"Application Capability","id":"AC-A","behavior_type":"business"},"edges":[("implements_to","SC-A")]},self.s)
        self.assertTrue(any(x[0]=="FAIL" and "AB" in x[2] for x in ac))
    def test_technical_sc_tc_and_cross_context_collaboration(self):
        tech=edge_rules.service_capability_findings({"meta":{"hierarchy":"SC","type":"System Capability","id":"TC-A","technical_sc":True,"tc_ref":"TC-1","primary_ac":"AC-A"},"edges":[]},self.s)
        self.assertTrue(any(x[0]=="PASS" and "TC" in x[2] for x in tech))
        col=edge_rules.service_capability_findings({"meta":{"hierarchy":"AC","type":"Application Capability","id":"AC-A"},"edges":[("supports_to","AC-B")]},self.s)
        self.assertTrue(any(x[0]=="PASS" and "协作" in x[2] for x in col))
