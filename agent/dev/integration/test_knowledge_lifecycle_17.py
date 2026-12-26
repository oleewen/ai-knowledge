"""AC15 在业务流程主定义上核验来源与授权。"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_identity_inheritance_05 as inheritance


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        inheritance.IdentityTests.setUp(self)
        self.docs = {key: root / "docs" for key, root in self.fx.roots.items()}
        self.fx.place([("BS", "BS-" + key, "business", "enterprise", None)
                       for key in ("SALE", "LOGISTICS")])
        self.fx.place([("BP", "BP-" + key, "business", "business", None)
                       for key in ("SALE", "LOGISTICS")],
                      extras={"BP-" + key: {"main_definition_bs": "BS-" + key}
                              for key in ("SALE", "LOGISTICS")})
        # The system evidence must resolve before a candidate can be archived.
        self.fx.place([r for r in inheritance.federation.SAMPLES if r[0] in ("PL", "PD", "SYS")],
                      rels={"PL-ORDER": "- parent: BS-LOGISTICS\n",
                            "PD-ORDER": "- parent: PL-ORDER\n",
                            "SYS-FF": "- implements_to: PD-ORDER\n"})
        self.source = self.fx.base / "sale.json"
        self.data = dict(solution="SOLUTION-7", bs="BS-SALE", process="BP-SALE",
                         requirement="人工复核", effective="2027-01-01", approved_by="业务主管",
                         evidence=[dict(kind=k, ref=r) for k, r in
                                   [("policy", "制度#3"), ("interview", "访谈#2"),
                                    ("system", "SYS-FF")]], conflicts=[])

    def preview(self, **changes):
        self.source.write_text(json.dumps(dict(self.data, **changes)))
        from modules.knowledge.federation.knowledge_lifecycle import inspect_solution
        return inspect_solution(self.docs, "SOLUTION-7", [self.source])["BS-SALE"][
            changes.get("process", "BP-SALE")]

    def test_candidates(self):
        row = self.preview(approved_by="")
        self.assertEqual("candidate", row["status"])
        self.assertEqual({"制度#3", "访谈#2", "SYS-FF"}, {e["ref"] for e in row["evidence"]})
        self.assertEqual("candidate", self.preview(evidence=[])["status"])
        self.assertEqual("candidate", self.preview(conflicts=[dict(status="OPEN")])["status"])
        self.assertEqual("candidate", self.preview(evidence_insufficient=True)["status"])
        self.assertEqual("confirmed", self.preview()["status"])

    def pair(self):
        self.preview(deployment="SYS-FF@v7/prod", operation="业务流水#8",
                     manual_difference="夜间仍走纸单")
        other = self.fx.base / "ship.json"
        other.write_text(json.dumps(dict(self.data, bs="BS-LOGISTICS", process="BP-LOGISTICS",
                                         requirement="发货核验", effective="2027-02-01")))
        return [self.source, other]

    def test_solution(self):
        from modules.knowledge.federation.knowledge_lifecycle import inspect_solution
        groups = inspect_solution(self.docs, "SOLUTION-7", self.pair())
        sale = groups["BS-SALE"]["BP-SALE"]
        ship = groups["BS-LOGISTICS"]["BP-LOGISTICS"]
        self.assertEqual(("人工复核", "2027-01-01", "SYS-FF@v7/prod", "业务流水#8", "夜间仍走纸单"),
                         tuple(sale[k] for k in ("requirement", "effective", "deployment",
                                                "operation", "manual_difference")))
        self.assertEqual(("发货核验", "2027-02-01", None, None),
                         tuple(ship[k] for k in ("requirement", "effective", "deployment", "operation")))
        self.assertIsNone(self.preview(approved_by="")["requirement"])

    def test_archive(self):
        from modules.knowledge.federation.knowledge_lifecycle import archive, inspect_solution
        sources = self.pair()

        def save(path, authorized=True):
            item = json.loads(path.read_text())
            return archive(self.docs, path, authorized=authorized, gate="PASS",
                           revision=rows[item["bs"]][item["process"]]["revision"])

        rows = inspect_solution(self.docs, "SOLUTION-7", sources)
        self.assertEqual("BLOCKED", save(self.source, False))
        for path in sources:
            self.assertEqual("ARCHIVED", save(path))
            self.assertEqual("DUPLICATE", save(path))
        facts = inspect_solution(self.docs, "SOLUTION-7", sources)
        self.assertEqual({"BS-SALE", "BS-LOGISTICS"}, set(facts))
        self.assertEqual(["BP-SALE"], list(facts["BS-SALE"]))
        sale = facts["BS-SALE"]["BP-SALE"]
        self.assertEqual("人工复核", sale["requirement"])
        self.assertEqual("夜间仍走纸单", sale["manual_difference"])
        self.assertEqual("BP-SALE · 人工复核 · 2027-01-01", sale["summary"])
        for cli, run in self.fx.three_paths("business").items():
            self.assertIn(run.returncode, (0, 2), cli + run.stderr + run.stdout[-1200:])
        self.preview(requirement="自动复核")
        self.assertEqual("RECHECK", save(self.source))
        after = inspect_solution(self.docs, "SOLUTION-7", sources)
        self.assertEqual("RECHECK", after["BS-SALE"]["BP-SALE"]["status"])
        self.assertEqual("人工复核", after["BS-SALE"]["BP-SALE"]["requirement"])
        self.assertEqual(facts["BS-LOGISTICS"], after["BS-LOGISTICS"])
        self.assertEqual("自动复核", after["BS-SALE"]["BP-SALE"]["pending"]["requirement"])
        rows["BS-SALE"]["BP-SALE"] = after["BS-SALE"]["BP-SALE"]["pending"]
        self.assertEqual("ARCHIVED", save(self.source))
        self.assertEqual("DUPLICATE", save(self.source))
        saved = inspect_solution(self.docs, "SOLUTION-7", [])["BS-SALE"]["BP-SALE"]
        self.assertEqual("自动复核", saved["requirement"])
        self.assertEqual("RECHECK", saved["status"])

    def test_missing_source_in_batch(self):
        from modules.knowledge.federation.knowledge_lifecycle import archive, inspect_solution
        sources = self.pair()
        revision = inspect_solution(self.docs, "SOLUTION-7", sources)["BS-SALE"]["BP-SALE"]["revision"]
        self.assertEqual("ARCHIVED", archive(self.docs, self.source, authorized=True,
                                             gate="PASS", revision=revision))
        self.source.unlink()
        facts = inspect_solution(self.docs, "SOLUTION-7", sources)
        sale = facts["BS-SALE"]["BP-SALE"]
        self.assertEqual(("RECHECK", "人工复核", revision),
                         (sale["status"], sale["requirement"], sale["revision"]))
        self.assertEqual("confirmed", facts["BS-LOGISTICS"]["BP-LOGISTICS"]["status"])

    def test_closed_gate(self):
        from modules.knowledge.federation.knowledge_lifecycle import archive, inspect_solution
        for gate, changes in [("FAIL", {}), ("PASS", {"conflicts": [{"status": "OPEN"}]}),
                              ("PASS", {"evidence": []})]:
            row = self.preview(**changes)
            self.assertEqual("BLOCKED", archive(self.docs, self.source, authorized=True, gate=gate,
                                                 revision=row["revision"]))
            self.assertEqual({}, inspect_solution(self.docs, "SOLUTION-7", []))

    def test_new_process(self):
        from modules.knowledge.federation.knowledge_lifecycle import archive, inspect_solution
        draft = dict(version=1, model_version="v2", id="BP-RETURN", type="Business Process",
                     hierarchy="BP", main_definition_bs="BS-SALE", title="退货复核",
                     description="退货凭证复核", tags=["business", "BP"],
                     timestamp="2026-12-25T12:00:00+08:00",
                     steps=json.dumps([dict(id="done", kind="terminate", outcome="已复核")]))
        candidate = self.preview(process="BP-RETURN", draft=draft, approved_by="")
        self.assertEqual("candidate", candidate["status"])
        self.assertEqual({}, inspect_solution(self.docs, "SOLUTION-7", []))
        reviewed = self.preview(process="BP-RETURN", draft=draft)
        for expected in ("ARCHIVED", "DUPLICATE"):
            self.assertEqual(expected, archive(self.docs, self.source, authorized=True,
                                               gate="PASS", revision=reviewed["revision"]))
        result = inspect_solution(self.docs, "SOLUTION-7", [self.source])
        self.assertEqual("archived", result["BS-SALE"]["BP-RETURN"]["status"])
        for cli, run in self.fx.three_paths("business").items():
            self.assertIn(run.returncode, (0, 2), cli + run.stderr + run.stdout[-1200:])

    def test_missing_downstream(self):
        from modules.knowledge.federation.knowledge_lifecycle import archive, inspect_solution
        reviewed = self.preview()
        self.assertEqual("ARCHIVED", archive(self.docs, self.source, authorized=True,
                                             gate="PASS", revision=reviewed["revision"]))
        partial = {k: v for k, v in self.docs.items() if k != "system"}
        facts = inspect_solution(partial, "SOLUTION-7", [self.source])
        self.assertEqual("RECHECK", facts["BS-SALE"]["BP-SALE"]["status"])
        self.assertEqual("BLOCKED", archive(partial, self.source, authorized=True,
                                            gate="PASS", revision=reviewed["revision"]))

    def test_system_revision(self):
        from modules.knowledge.federation.knowledge_lifecycle import archive, inspect_solution
        reviewed = self.preview()
        self.assertEqual("ARCHIVED", archive(self.docs, self.source, authorized=True,
                                             gate="PASS", revision=reviewed["revision"]))
        system = self.fx.paths["SYS-FF"]
        system.write_text(system.read_text().replace("已核实正文。", "新版本改为人工复核。"))
        facts = inspect_solution(self.docs, "SOLUTION-7", [self.source])
        self.assertEqual("RECHECK", facts["BS-SALE"]["BP-SALE"]["status"])
        self.assertEqual("RECHECK", archive(self.docs, self.source, authorized=True,
                                            gate="PASS", revision=reviewed["revision"]))

    def test_unconfirmed_archive_rejected(self):
        forged = {"SOLUTION-7": dict(id="BP-SALE", bs="BS-SALE", status="candidate",
                                     requirement="自动复核", evidence=[])}
        self.fx.place([("BP", "BP-SALE", "business", "business", None)],
                      extras={"BP-SALE": dict(main_definition_bs="BS-SALE",
                                              solution_facts=json.dumps(forged))})
        for cli, run in self.fx.three_paths("business").items():
            with self.subTest(cli=cli):
                self.assertEqual(1, run.returncode)
                self.assertIn("solution_facts", run.stdout)
