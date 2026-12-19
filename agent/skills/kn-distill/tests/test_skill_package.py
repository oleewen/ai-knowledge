"""docs-distill package contract: Federation ownership scope, consumption excluded."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "distill.py"


class KnDistillPackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "kn-distill"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("消费登记不参与", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("attribution_scope", text)
        self.assertIn("distill.compare", text)
        self.assertIn("replace_table", text)
        self.assertNotIn("docs-distill", text)
        self.assertNotIn("run-docs-distill.sh", text)
        self.assertNotIn("def compare", text)

    def test_preview_replaces_only_owned_scope(self):
        with tempfile.TemporaryDirectory(prefix="kn-distill-") as tmp:
            doc = Path(tmp) / "docs"
            doc.mkdir()
            (doc / "knowledge-links.yaml").write_text(
                "links:\n"
                "  - type: child\n"
                '    repository: "https://example.invalid/app.git"\n'
                '    path: "app"\n    dir: "docs"\n    name: "app-a"\n    label: "app-a"\n'
                "  - type: dependency\n"
                '    repository: "https://example.invalid/other.git"\n'
                '    path: "other"\n    dir: "docs"\n    name: "other"\n    label: "other"\n'
                "    target_layer: system\n"
                '    entity_ids: ["SYS-X"]\n',
                encoding="utf-8",
            )
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--doc", str(doc),
                 "--target-layer", "system", "--source-layer", "application",
                 "--candidate", "k1|owned fact|application|app-a",
                 "--candidate", "k2|consumed fact|application|other"],
                check=True, capture_output=True, text=True,
            ).stdout)
            self.assertFalse(preview.get("writes", True))
            self.assertIn("k1", preview["replace_keys"])
            self.assertIn("k2", preview["preserved_keys"])
            self.assertNotIn("other", preview["scope"])

    def test_apply_replaces_owned_candidates_and_keeps_other_sources(self):
        with tempfile.TemporaryDirectory(prefix="kn-distill-apply-") as tmp:
            root = Path(tmp)
            doc = root / "docs"
            doc.mkdir()
            (doc / "knowledge-links.yaml").write_text(
                "links:\n"
                "  - type: child\n"
                '    repository: "https://example.invalid/app.git"\n'
                '    path: "app"\n    dir: "docs"\n    name: "app-a"\n    label: "app-a"\n'
                "  - type: dependency\n"
                '    repository: "https://example.invalid/other.git"\n'
                '    path: "other"\n    dir: "docs"\n    name: "other"\n    label: "other"\n'
                "    target_layer: system\n"
                '    entity_ids: ["SYS-X"]\n',
                encoding="utf-8",
            )
            overview = root / "overview.md"
            overview.write_text(
                "| 要点 | 说明 | 待归档 |\n| --- | --- | --- |\n"
                "| k1 | old owned | [A] |\n"
                "| k2 | consumed fact |  |\n"
                "| other-src | keep me |  |\n\n## 人工说明\n\nKEEP\n",
                encoding="utf-8",
            )
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--doc", str(doc),
                 "--overview", str(overview),
                 "--target-layer", "system", "--source-layer", "application",
                 "--candidate", "k1|owned fact|application|app-a",
                 "--candidate", "k2|consumed fact|application|other"],
                check=True, capture_output=True, text=True,
            ).stdout)
            applied = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--doc", str(doc),
                 "--overview", str(overview),
                 "--target-layer", "system", "--source-layer", "application",
                 "--candidate", "k1|owned fact|application|app-a",
                 "--candidate", "k2|consumed fact|application|other",
                 "--approve", preview["approval"]],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(applied.returncode, 0, applied.stderr)
            text = overview.read_text(encoding="utf-8")
            self.assertIn("owned fact", text)
            self.assertNotIn("old owned", text)
            self.assertIn("consumed fact", text)
            self.assertIn("keep me", text)
            self.assertIn("KEEP", text)
            self.assertIn("## 人工说明", text)

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "kn-distill" for item in samples["samples"]))
        self.assertTrue(any(item["expect"] == "kn-extract" for item in samples["samples"]))


if __name__ == "__main__":
    unittest.main()
