"""I01 电商清单只走隔离预览，不写入四层知识库。"""
import json
from pathlib import Path
import subprocess
import sys
import unittest

import yaml

from modules.knowledge.authoring.production.build.sources import sections
from modules.knowledge.ontology.model.src.definitions import preview

ROOT = Path(__file__).resolve().parents[6]
EXAMPLE = ROOT / "examples/ecommerce"
CLI = ROOT / "agent/modules/knowledge/instance/cli/scripts/validate_knowledge.py"


def chapter(path):
    return [row for row, _ in sections(path, (ROOT / path).read_bytes())]


class EcommerceCandidates(unittest.TestCase):
    def setUp(self):
        self.inventory = yaml.safe_load((EXAMPLE / "candidates.yaml").read_text("utf-8"))

    def test_preserve_exact_identities_across_distinct_sources(self):
        mapping = self.inventory["mapping"]
        for key in ("EC-EXAMPLE", "BP-EXAMPLE", "PL-EXAMPLE"):
            source = (ROOT / mapping[key]["source"]).read_text("utf-8")
            self.assertEqual(key, yaml.safe_load(source.split("---", 2)[1])["ontology"]["id"])
            self.assertEqual(key, mapping[key]["target"])
        line = mapping["PL-ORDER"]
        self.assertIn("PL-ORDER", {row["local_id"] for row in chapter(line["source"])})
        product = next(row for row in chapter(line["inbound"]) if row["local_id"] == "PD-ORDER")
        self.assertEqual(["PL-ORDER"], product["relations"]["line"])
        self.assertEqual("PL-EXAMPLE", line["target"])
        self.assertEqual("UNVERIFIED", line["migration"])

    def snapshot(self):
        rows = [row for path in self.inventory["enterprise"] for row in chapter(path)]
        for kind, group in self.inventory["groups"].items():
            # 此版本强制 BE 已有承接方。不为通过校验而补写 handles。
            if kind == "BE":
                continue
            for item in group["items"]:
                rows.append(dict(type=kind, local_id=item["id"], host=group["host"],
                                 relations=item.get("relations", {})))
        return dict(model=self.inventory["model"], validation="full", definitions=rows)

    def test_consensus_input_coverage_and_business_ownership(self):
        # §6.1 的输入规模，不能用作最终实体数。
        expected = dict(DC=6, SCN=6, BP=7, ACT=24, RR=5, BO=3, BR=8, BE=4, PL=1)
        groups = self.inventory["groups"]
        self.assertEqual(expected, {k: len(g["items"]) for k, g in groups.items()})
        self.assertEqual("UNVERIFIED", self.inventory["consensus"]["final_count"])
        graph = preview(self.snapshot())
        identities = []
        for kind, group in groups.items():
            self.assertEqual("BS-EXAMPLE", group["host"])
            self.assertEqual(expected[kind], len({i["name"] for i in group["items"]}))
            for item in group["items"]:
                key = item["id"]
                identities.append(dict(type=kind, local_id=key))
                self.assertTrue(item.get("line", group.get("line")), key)
                if kind != "BE":
                    self.assertIn(("belongs_to", "BS-EXAMPLE"), graph[key]["edges"])
                for ref in item.get("refs", []):
                    self.assertIn(ref, graph, key)
        # 含无消费证据事件的全部身份也需独立通过模型查重。
        all_ids = preview(dict(model=self.inventory["model"], definitions=identities))
        self.assertEqual("PL", all_ids["PL-EXAMPLE"]["type"])
        self.assertEqual("BP", all_ids["BP-EXAMPLE"]["type"])
        self.assertIn(("primary", "EC-EXAMPLE"), graph["BS-EXAMPLE"]["edges"])
        self.assertIn(("scenario", "SCN-CANCEL"), graph["BP-EXAMPLE"]["edges"])
        self.assertIn(("primary_domain", "DC-REFUND"), graph["ACT-REVIEW-REFUND"]["edges"])

    def test_unverified_domains_and_extensions_do_not_allocate_identities(self):
        graph = preview(self.snapshot())
        for kind in ("BSD", "EP", "EI"):
            review = self.inventory["pending"][kind]
            self.assertEqual("UNVERIFIED", review["status"])
            self.assertTrue(review["missing"])
            self.assertFalse(any(row["type"] == kind for row in graph.values()))
        for point in self.inventory["pending"]["EP"]["positions"]:
            self.assertEqual("DC", graph[point["host"]]["type"])
            self.assertIn(graph[point["reference"]]["type"], ("BP", "ACT", "BR"))
        for domain in self.inventory["pending"]["BSD"]["review"]:
            self.assertEqual(self.inventory["responsibility"][domain["capability"]], domain["host"])

    def test_enterprise_owners_match_the_allocation_chapter(self):
        graph = preview(self.snapshot())
        for capability, owner in self.inventory["responsibility"].items():
            self.assertEqual([owner], [bs for verb, bs in graph[capability]["incoming"]
                                       if verb == "primary"])
        self.assertFalse(any(verb == "domain" for verb, _ in graph["DC-PROGRESS"]["edges"]))

    def assert_validation(self, snapshot, status, exit_code):
        result = subprocess.run(
            [sys.executable, "-B", str(CLI), "--definitions", "--json"],
            input=json.dumps(snapshot), capture_output=True, text=True)
        self.assertEqual(exit_code, result.returncode, result.stdout + result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(status, report["status"])
        self.assertEqual("definitions-2", report["context"]["model"])

    def test_delivery_query_does_not_transfer_ownership(self):
        case = self.inventory["verification"]["counterexample"]
        snapshot = self.snapshot()
        self.assertIn(("belongs_to", "BS-EXAMPLE"), preview(snapshot)["DC-PROGRESS"]["edges"])
        self.assert_validation(snapshot, "PASS", 0)

        capability = next(row for row in snapshot["definitions"] if row["local_id"] == case["capability"])
        capability["host"] = case["wrong_host"]
        with self.assertRaisesRegex(ValueError, "ACT-CHECK-PROGRESS primary_domain"):
            preview(snapshot)
        self.assert_validation(snapshot, "FAIL", 1)
