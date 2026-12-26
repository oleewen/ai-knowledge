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
        for k in ("ft_requires_local_sc","uc_to_api","default_unique_as","conditional_dispatch","entry_unique_ms","event_contract_many_to_many","external_dependency_evidence"):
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


class DispatchTests(unittest.TestCase):
    ms = "APP-FF/MS-PARCEL"
    api = ms + "/API-ETA"

    def setUp(self):
        import tempfile
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import test_four_layer_federation as federation
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.fx = federation.FourLayerFixture(temp.name, samples=[])
        kinds = {"APP", "MS", "AC", "AS", "API", "SC", "BC"}
        self.fx.place([r for r in federation.SAMPLES if r[0] in kinds], rels={
            "APP-FF": f"- implemented_by: {self.ms}\n",
            self.ms: "- implements_to: APP-FF\n- maps_to: BC-SHIPPING\n- implemented_by: AC-ETA\n",
            "BC-SHIPPING": f"- mapped_by: {self.ms}\n",
            "SC-ETA": "- implemented_by: AC-ETA\n",
            "AC-ETA": f"- implements_to: {self.ms}\n- implements_to: SC-ETA\n",
            self.ms + "/AS-ETA": f"- implements_to: {self.ms}\n- implements_to: AC-ETA\n- implemented_by: {self.api}\n",
            self.api: f"- implements_to: {self.ms}\n- implements_to: {self.ms}/AS-ETA\n",
        })
        root = self.fx.roots["application"]
        self.fx.run(["git", "init", "-q", str(root)]).check_returncode()
        self.cmd = [federation._bash5(), str(federation.UNIFIED_CLI), "--json", "--repo", str(root)]
        self.path = self.fx.paths[self.api]
        self.original = self.path.read_text()

    def check_entry(self, body):
        self.path.write_text(body)
        result = self.fx.run(self.cmd)
        self.assertEqual(body, self.path.read_text())
        return [c["status"] for c in json.loads(result.stdout)["checks"]
                if c["rule"] == "relations.entrypoint"]

    def test_dispatch(self):
        other = self.ms + "/AS-ALT"
        self.fx.place([("AS", other, "application", "application", self.ms)],
                      rels={other: f"- implements_to: {self.ms}\n- implemented_by: {self.api}\n"})
        multi = self.original.replace("## 关系", f"## 关系\n\n- implements_to: {other}")
        self.assertIn("FAIL", self.check_entry(multi))
        routes = multi + "\n| 路由依据 | 目标与结果 |\n| --- | --- |\n| case A | AS-ETA |\n| case B | AS-ALT |\n"
        self.assertIn("UNVERIFIED", self.check_entry(routes))
        partial = routes.replace("case B", "") + "| default | 隔离 |\n"
        self.assertIn("UNVERIFIED", self.check_entry(partial))
        complete = routes + "| default | 隔离并告警 |\n"
        self.assertEqual({"PASS"}, set(self.check_entry(complete)))
        for name, result in self.fx.three_paths("application").items():
            self.assertIn(result.returncode, (0, 2), (name, result.stdout[-500:]))
            self.assertIn("case B", result.stdout, name)
        self.assertIn("FAIL", self.check_entry(complete.replace("MS-PARCEL/AS-ALT", "MS-X/AS-ALT")))

    def test_simple_entry(self):
        simple = self.original.replace(f"- implements_to: {self.ms}/AS-ETA", "") + "\n简单入口\n"
        self.assertIn("UNVERIFIED", self.check_entry(simple))
        evidence = "\n实现定位：Health.get\n直接响应依据：返回常量 OK\n无独立操作的理由：无业务逻辑\n"
        self.assertEqual({"PASS"}, set(self.check_entry(simple + evidence)))
