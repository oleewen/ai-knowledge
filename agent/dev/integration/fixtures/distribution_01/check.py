"""仅验证 c548dc7f 的可重放证据，不约束当前产品。"""
import json
import unittest

import yaml

from replay import replay


class DistributionBaseline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = replay()

    def test_missing(self):
        case = self.report["cases"]["missing"]
        self.assertEqual(case["code"], 1)
        self.assertEqual(case["before"], case["after"])
        self.assertNotIn(".agents/skills/sdd/SKILL.md", case["after"]["files"])

        self.assertIn("包已安装", case["stderr"])
        retry = self.report["cases"]["shell_retry"]
        self.assertEqual(retry["code"], 0)
        self.assertIn(".agents/skills/sdd/SKILL.md", retry["after"]["files"])

    def test_published_lock(self):
        case = self.report["cases"]["lock_only"]
        self.assertIn("缺少包选择", case["stderr"])
        self.assertEqual(case["code"], 1)
        self.assertEqual(case["before"], case["after"])
        retry = self.report["cases"]["named_lock"]
        self.assertEqual(retry["code"], 0)
        locked = yaml.safe_load(case["before"]["locks"]["release/manifest.lock"])
        active = yaml.safe_load(retry["after"]["locks"][".agents/manifest.lock"])
        for expected, installed in zip(locked["packages"], active["packages"], strict=True):
            self.assertLessEqual(expected.items(), installed.items())

    def test_resolution_lock(self):
        case = self.report["cases"]["resolution_lock"]
        self.assertEqual(case["code"], 1)
        self.assertIn("锁摘要失配", case["stderr"])
        self.assertEqual(case["before"], case["after"])

    def test_dangling(self):
        case = self.report["cases"]["dangling"]
        self.assertEqual(case["code"], 0)
        link = ".codex/skills/sdd"
        self.assertTrue(case["before"]["links"][link]["live"])
        self.assertFalse(case["after"]["links"][link]["live"])
        self.assertNotIn("sdd", case["after"]["roots"])

    def test_root(self):
        case = self.report["cases"]["root"]
        self.assertEqual(case["code"], 0)
        self.assertEqual(case["inputs"]["preview"]["roots"], ["sdd"])
        self.assertIn("core/foundation/common/markdown", case["after"]["roots"])
        self.assertEqual(case["before"], case["after"])

    def test_both(self):
        case = self.report["cases"]["both"]
        self.assertEqual(case["code"], 0)
        output = case["stdout"] + case["stderr"]
        self.assertIn("sdd", output)
        self.assertNotIn("docs-probe", output)
        self.assertEqual(case["before"], case["after"])

    def test_shared(self):
        case = self.report["cases"]["shared"]
        self.assertEqual(case["code"], 1)
        self.assertIn("依赖未解决: a/shared", case["stderr"])
        self.assertEqual(case["before"], case["after"])
        self.assertEqual(case["before"]["roots"], ["a", "b"])
        joint = self.report["cases"]["joint"]
        self.assertEqual(joint["code"], 0)
        self.assertCountEqual(json.loads(joint["stdout"])["changes"], ["a", "shared"])

    def test_inventory(self):
        inv = self.report["inventory"]
        self.assertEqual(inv["counts"], {"module": 70, "skill": 36})
        self.assertEqual(len(inv["units"]), 105)
        self.assertEqual(inv["platform_dirs"]["codex"], ".codex")
        self.assertEqual(inv["agent_selectors"]["a"], inv["agent_selectors"]["all"])
        self.assertEqual(inv["other_edges"], {"optional_dependencies": 7, "dev_dependencies": 0,
                                              "capabilities": 0})
        for name in ("sdd", "knowledge/ontology/model"):
            self.assertFalse(inv["public"][name]["missing_exports"])
            self.assertIsNone(inv["public"][name]["contract_version"])
        self.assertEqual(len(inv["default"]["requested"]), 34)
        self.assertEqual(inv["contracts"], {"1.0": 103, "3.0": 1, "missing": 2})
        self.assertEqual(len(inv["edges"]), 188)
        self.assertTrue(all(e["constraint"].endswith("<2027.01.01.1") for e in inv["edges"]))
        self.assertEqual(len(inv["model_consumers"]), 18)
        self.assertEqual(len(inv["default"]["order"]), 82)
        manifests = inv["manifests"]
        self.assertEqual(manifests["agent/skills/grilling/manifest.yaml"]["contract_version"], "3.0")
        model = manifests["agent/modules/knowledge/ontology/model/manifest.yaml"]
        self.assertNotIn("schema_version", model)
        self.assertIn("schema", model["exports"])
        self.assertIn("entry", manifests["agent/skills/sdd/manifest.yaml"]["exports"])
        self.assertTrue(any("engine.schema import default_schema_data" in row["statement"]
                            and row["file"].endswith("federation/platform_supply.py")
                            for row in inv["imports"]))


if __name__ == "__main__":
    unittest.main()
