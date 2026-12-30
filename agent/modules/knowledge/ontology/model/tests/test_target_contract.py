"""四层分类按来源模型分别验收，保留正式 v2 和旧候选。"""
import json
from pathlib import Path
import subprocess
import sys
import unittest

from modules.knowledge.ontology.model.src.definitions import preview

MODEL = Path(__file__).resolve().parents[1]
SCHEMAS = MODEL / "schemas"


class TargetContract(unittest.TestCase):
    def test_first_definition_by_source_version(self):
        common = {
            "enterprise": "VC VS BD EC BU BS BI TC".split(),
            "business": "DC SCN BP ACT RR BO BR BE PL".split(),
            "system": "BC AGG AB EVT PD PM FT UC SR SYS SC APP MS AC DD ENT".split(),
            "application": "DE VO DMS AS API MW CMP".split(),
        }
        baseline = dict(common, business=["BSD", *common["business"]],
                        system=[*common["system"], "DB"], application=[*common["application"], "DS"])
        target = dict(baseline, business=[*baseline["business"], "EP", "EI"])
        expected = dict(common, enterprise=[*common["enterprise"], "BSD"],
                        system=[*common["system"], "DS"], application=[*common["application"], "TBL", "PDS"])
        for filename, version, layers in (("definitions.json", "definitions-1", baseline),
                                          ("definitions-2.json", "definitions-2", target)):
            schema = json.loads((SCHEMAS / filename).read_text())
            self.assertEqual(version, schema["version"])
            self.assertEqual(layers.keys(), schema["types"].keys())
            for layer, codes in layers.items():
                actual = schema["types"][layer]
                self.assertCountEqual(codes, [k for group in actual.values() for k in group])
            self.assertEqual(["PL"], schema["types"]["business"]["product"])
            self.assertCountEqual(set(layers["business"]) - {"PL"}, schema["types"]["business"]["business"])

        production = json.loads((SCHEMAS / "schema.json").read_text())
        self.assertCountEqual(
            [(code, layer) for layer, codes in expected.items() for code in codes],
            [(t["hierarchy"], t.get("layer") or t["levels"][0]["layer"])
             for t in production["classes"]["types"]],
        )

    def test_two_snapshots_can_alternate_without_changing_production(self):
        from modules.knowledge.instance.identity import Catalog

        old = dict(model="definitions-1", definitions=[dict(type="BP", local_id="BP-A")])
        self.assertEqual("definitions-1", preview(old)["BP-A"]["model_version"])
        rows = [dict(type=k, local_id=k + "-A") for k in ("EP", "EI")]
        target = preview(dict(model="definitions-2", definitions=rows))
        for key in ("EP-A", "EI-A"):
            self.assertEqual("definitions-2", target[key]["model_version"])
            self.assertEqual(f"business/knowledge/business/{key[:2]}/{key}.md", target[key]["path"])
            with self.assertRaises(ValueError):
                Catalog([target[key]])
        with self.assertRaisesRegex(ValueError, "未知类型"):
            preview(dict(old, definitions=rows))
        self.assertEqual("definitions-1", preview(old)["BP-A"]["model_version"])

    def test_target_reads_independent_extensions_and_direct_activity_positions(self):
        rows = [
            dict(type="BS", local_id="BS-A", attributes=dict(
                owner="团队", goal="交付", boundary="订单", enterprise_parent="集团")),
            dict(type="DC", local_id="DC-A", host="BS-A"),
            dict(type="EP", local_id="EP-A", host="DC-A"),
            dict(type="EI", local_id="EI-A", host="BS-A", relations={"implements": ["EP-A"]}),
            dict(type="ACT", local_id="ACT-A", host="BS-A"),
            dict(type="BP", local_id="BP-A", host="BS-A", attributes={
                "activities": [dict(local_id="POS-FIRST", activity="ACT-A")]}),
        ]
        snapshot = dict(model="definitions-2", validation="full", definitions=rows)
        graph = preview(snapshot)
        self.assertIn(("activity", "ACT-A"), graph["BP-A"]["edges"])
        self.assertIn(("implements", "EI-A"), graph["EP-A"]["incoming"])
        self.assertIn(("belongs_to", "DC-A"), graph["EP-A"]["edges"])
        for invalid in ("ST-OLD", "BP-A/ST-OLD", "BP-A#ST-OLD"):
            rows[-1]["attributes"]["activities"][0]["activity"] = invalid
            with self.assertRaisesRegex(ValueError, "activity"):
                preview(snapshot)

    def test_old_records_remain_readable_only_in_the_old_snapshot(self):
        bs = dict(type="BS", local_id="BS-A", attributes=dict(
            owner="团队", goal="交付", boundary="订单", enterprise_parent="集团"))
        bp = dict(type="BP", local_id="BP-A", host="BS-A")
        old = dict(model="definitions-1", definitions=[
            bs, dict(bp, attributes={"steps": [{"local_id": "ST-OLD"}]})])
        self.assertIn("BP-A", preview(old))
        target = dict(old, model="definitions-2")
        with self.assertRaisesRegex(ValueError, "属性"):
            preview(target)
        with self.assertRaisesRegex(ValueError, "未知类型"):
            preview(dict(target, definitions=[dict(type="ST", local_id="ST-OLD")]))
        for kind in ("BP", "ACT", "BR"):
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, "属性"):
                preview(dict(target, definitions=[
                    bs, dict(type=kind, local_id=kind + "-A", host="BS-A",
                             attributes={"extensions": []})]))
        with self.assertRaisesRegex(ValueError, "属性"):
            preview(dict(target, definitions=[bs, bp], previous=old["definitions"]))
        self.assertIn("BP-A", preview(old))

    def test_unified_validation_is_explicit_and_read_only(self):
        cli = MODEL.parents[1] / "instance/cli/scripts/validate_knowledge.py"

        def validate(model, rows, *extra):
            return subprocess.run(
                [sys.executable, "-B", str(cli), "--definitions", "--json", *extra],
                input=json.dumps(dict(model=model, definitions=rows)), text=True, capture_output=True)

        for version, kind in (("definitions-1", "BP"), ("definitions-2", "EP")):
            result = validate(version, [dict(type=kind, local_id=kind + "-A")])
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual("PASS", report["status"])
            self.assertEqual(version, report["context"]["model"])
            self.assertEqual(["definitions"], report["required_checks"])
        for version, kind in (("definitions-2", "ST"), ("definitions-1", "EI"), ("v2", "EP")):
            result = validate(version, [dict(type=kind, local_id=kind + "-A")])
            self.assertEqual(1, result.returncode)
            report = json.loads(result.stdout)
            self.assertEqual("FAIL", report["status"])
            self.assertEqual(version, report["context"]["model"])
        for args in (("--write",), ("--repo", "."), ("--scenario", "federation")):
            self.assertEqual(1, validate("definitions-2", [], *args).returncode)

    def test_business_topics_are_optional_and_do_not_create_definitions(self):
        schema = json.loads((SCHEMAS / "definitions-2.json").read_text())
        topics = schema["optional_topics"]
        self.assertEqual({
            "business": "业务概述 运作模式 业务子域 业务能力 业务场景 业务流程 业务活动 职责角色 业务对象 业务规则 业务事件 业务身份 业务扩展 业务术语".split(),
            "product": ["产品概述", "产品线"],
            "application": ["应用概述", "业务数字化"],
            "data": ["数据概述", "公共数据标准", "数据权责与共享", "数据质量", "数据生命周期"],
            "technical": ["技术概述", "业务非功能性需求"],
        }, topics)
        self.assertEqual({}, preview(dict(model="definitions-2", validation="full", definitions=[])))
