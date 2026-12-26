"""Check external sources against the pinned upstream without network access."""
import hashlib
import json
import os
from pathlib import Path
import re
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
LOCK = json.loads((ROOT / "tests/upstream/sources.lock.json").read_text())
NAMES = {"grilling", "to-spec", "to-tickets", "implement-spec", "implement", "tdd", "code-review"}


class NativeStages(unittest.TestCase):
    def test_source_record_and_license(self):
        upstream = ROOT / "tests/upstream"
        self.assertEqual(set(LOCK["skills"]), NAMES)
        self.assertEqual(hashlib.sha256((upstream / "sources.lock.json").read_bytes()).hexdigest(),
                         "9418ae550e70e0739f6cce1eb829239a663a1aaf6c17bf8555de2cbc30beb505")
        for path in (upstream / "LICENSE", ROOT / "LICENSE"):
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), LOCK["license_sha256"])

    @unittest.skipUnless(os.environ.get("SDD_UPSTREAM_ROOT"), "set SDD_UPSTREAM_ROOT to the pinned checkout")
    def test_pinned_execution_files(self):
        source = Path(os.environ["SDD_UPSTREAM_ROOT"])
        license_file = source / LOCK["license_path"]
        self.assertEqual(hashlib.sha256(license_file.read_bytes()).hexdigest(), LOCK["license_sha256"])
        for name, entry in LOCK["skills"].items():
            for path, hashes in entry["sha256"].items():
                with self.subTest(name=name, path=path):
                    body = (source / entry["path"] / path).read_bytes()
                    self.assertEqual(hashlib.sha256(body).hexdigest(), hashes["upstream"])

    def test_native_invocation_and_routing(self):
        cases = json.loads((ROOT / "evals/routing.json").read_text())["samples"]
        for name in NAMES:
            self.assertTrue(any(row["kind"] == "adjacent" and row["expect"] == "no-match"
                                and "$" + name in row["prompt"].split() for row in cases), name)
        self.assertTrue(any("@sdd $grilling" in row["prompt"] and row["expect"] == "sdd"
                            for row in cases))

    def test_coordinator_links_resolve_in_runtime(self):
        manifest = yaml.safe_load((ROOT / "manifest.yaml").read_text())
        included = [ROOT / path for path in manifest["distribution"]["include"]]
        docs = [ROOT / "SKILL.md"]
        for folder in ("contracts", "references", "templates"):
            docs.extend((ROOT / folder).rglob("*.md"))
        for doc in docs:
            for href in re.findall(r"\]\(([^)#]+)", doc.read_text()):
                if href.startswith("https://"):
                    continue
                target = (doc.parent / href).resolve()
                self.assertTrue(target.is_file(), (doc.name, href))
                self.assertTrue(any(target.is_relative_to(p) for p in included), href)
        self.assertIn("shared_scheduling_contract", manifest["risk_capabilities"])
        for case in ("R04", "R10", "R11", "R14", "R15"):
            self.assertIn(case, (ROOT / "tests/ACCEPTANCE.md").read_text())

    def test_stage_presets(self):
        entry = (ROOT / "SKILL.md").read_text()
        presets = ROOT / "references/tospec"
        self.assertEqual({p.stem for p in presets.glob("*.md")}, NAMES)
        for name in NAMES:
            rel = f"references/tospec/{name}.md"
            self.assertIn(f"]({rel})", entry)
            self.assertTrue((ROOT / rel).read_text().strip(), rel)
            self.assertFalse((ROOT / "references" / name).exists(), name)
        for trigger in ("@sdd $grilling", "轻量", "简单", "复杂", "多套可用"):
            self.assertIn(trigger, entry)
