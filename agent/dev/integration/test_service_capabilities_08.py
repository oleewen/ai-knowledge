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
        for k in ("app_requires_ms","ms_unique_bc","sc_requires_ac","ac_unique_ms","as_unique_ms","business_ac_requires_ab","technical_sc_tc"):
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
        tech=edge_rules.service_capability_findings({"meta":{"hierarchy":"SC","type":"System Capability","id":"SC-A","technical_sc":True},"edges":[("implements_to","TC-1")]},self.s)
        self.assertTrue(any(x[0]=="PASS" and "TC" in x[2] for x in tech))
        col=edge_rules.service_capability_findings({"meta":{"hierarchy":"AC","type":"Application Capability","id":"AC-A","cross_bc_target":"BC-B"},"edges":[]},self.s)
        self.assertTrue(any(x[0]=="UNVERIFIED" and "协作" in x[2] for x in col))

    def check_graph(self, key, graph, **meta):
        rows = {k: {"id": k, "edges": v} for k, v in graph.items()}
        row = rows[key]
        row["meta"] = dict(meta, hierarchy=key.split("/")[-1].split("-")[0])
        check = edge_rules.entrypoint_findings if "API-" in key else edge_rules.service_capability_findings
        return [(s, msg) for s, _, msg in check(row, self.s, rows)]

    def test_hosts_execution_and_callers(self):
        ms = "APP-A/MS-A"
        svc, inner, api = [ms + "/" + k for k in ("AS-A", "AS-B", "API-A")]
        host = ("implements_to", ms)
        graph = {"APP-A": [], ms: [("implements_to", "APP-A")],
                 "AC-A": [host], "AC-B": [host],
                 svc: [host, ("implements_to", "AC-A"), ("implements_to", "AC-B"), ("uses_to", inner)],
                 inner: [host, ("implements_to", "AC-A")],
                 api: [host, ("implements_to", svc)]}
        for key in graph:
            result = self.check_graph(key, graph, behavior_type="technical")
            self.assertTrue(result, key)
            self.assertFalse([msg for s, msg in result if s == "FAIL"], key)
        self.assertTrue(any(s == "PASS" and svc in msg for s, msg in self.check_graph(inner, graph)))
        self.assertTrue(any(s == "FAIL" for s, _ in self.check_graph(ms, graph)))
        for key in graph:
            self.assertTrue(any(s == "FAIL" for s, _ in self.check_graph(key, {key: []})), key)
        graph[api].append(("implements_to", inner))
        self.assertTrue(any(s == "FAIL" for s, _ in self.check_graph(api, graph)))
        graph["AC-A"] = [("implements_to", "APP-B/MS-A")]
        self.assertTrue(any(s == "FAIL" for s, _ in self.check_graph(svc, graph)))

    def test_behavior_evidence_and_context_deviation(self):
        graph = {"AC-X": [("implements_to", "MS-X")],
                 "MS-X": [("maps_to", "BC-X")],
                 "AS-X": [("implements_to", "MS-X"), ("implements_to", "AC-X")]}
        for suffix in "XY":
            graph["AB-"+suffix] = [("implements_to", "AGG-"+suffix), ("supports_to", "AC-X")]
            graph["AGG-"+suffix] = [("implements_to", "BC-X")]
        result = self.check_graph("AC-X", graph, behavior_type="business")
        self.assertFalse([m for s, m in result if s == "FAIL"], result)
        self.assertTrue(any("AS-X" in m and s == "PASS" for s, m in result))
        graph["AGG-Y"] = [("implements_to", "BC-Y")]
        result = self.check_graph("AC-X", graph, behavior_type="business", implementation_deviation="已核越界")
        self.assertTrue(any(s == "FAIL" and "AB-Y" in m and "已核越界" in m for s, m in result))
        graph.pop("AS-X")
        self.assertTrue(any(s == "UNVERIFIED" and "AS" in m for s, m in self.check_graph("AC-X", graph, behavior_type="business")))
        self.assertFalse(any(s == "FAIL" for s, _ in self.check_graph("AC-X", {"AC-X": graph["AC-X"]}, behavior_type="query")))

    def test_local_support_and_mixed_contributions(self):
        graph = {"SC-X": [("implements_to", "TC-X"), ("implements_to", "DC-X")],
                 "AC-X": [("implements_to", "SC-X"), ("implements_to", "SC-Y")]}
        result = self.check_graph("SC-X", graph)
        for token in ["AC-X", "TC-X", "DC-X"]:
            self.assertTrue(any(s == "PASS" and token in m for s, m in result), result)
        self.assertTrue(any(s == "FAIL" for s, _ in self.check_graph("SC-X", {"SC-X": graph["SC-X"]})))
        graph["SC-X"] = [("uses_to", "SC-Y")]
        graph["SC-Y"] = []
        self.assertTrue(any(s == "FAIL" for s, _ in self.check_graph("SC-X", graph)))

    def test_cross_context_needs_public_service_or_event(self):
        graph = {"AS-X": [("implements_to", "MS-X"), ("uses_to", "AS-Y")],
                 "AS-Y": [("implements_to", "MS-Y")],
                 "MS-X": [("maps_to", "BC-X")], "MS-Y": [("maps_to", "BC-Y")]}
        def verdict(status, token):
            self.assertTrue(any(s == status and token in m for s, m in self.check_graph("AS-X", graph)))
        verdict("FAIL", "AS-Y")
        graph["API-Y"] = [("implements_to", "MS-Y"), ("implements_to", "AS-Y")]
        verdict("PASS", "API-Y")
        graph["AS-X"][-1] = ("uses_to", "EVT-Y")
        graph["EVT-Y"] = []
        verdict("PASS", "EVT-Y")
        graph["AS-X"][-1] = ("uses_to", "AB-Y")
        verdict("FAIL", "AB-Y")

    def test_foreign_ac_cannot_support_local_sc(self):
        row = {"id": "SC-X", "root": "home", "edges": []}
        foreign = {"id": "AC-X", "root": "away", "edges": [("implements_to", "SC-X")]}
        result = edge_rules.service_capability_findings(row, self.s, {"AC-X": foreign})
        self.assertTrue(any(s == "FAIL" and "本系统 AC" in msg for s, _, msg in result))
