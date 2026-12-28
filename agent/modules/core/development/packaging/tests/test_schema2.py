"""Schema 2 公开入口、历史转换与开发定版。"""
from datetime import date
from pathlib import Path
import shutil
import unittest

import yaml

from modules.core.development import packaging as pkg


class FormatTests(unittest.TestCase):
    def test_release_and_contract_order(self):
        self.assertLess(pkg.release("2024.0229.9"), pkg.release("2024.0229.10"))
        self.assertLess(pkg.release("2026.1231.99"), pkg.release("2027.0101.1"))
        for bad in ("2026.0229.1", "2024.0431.1", "2024.0101.0", "2026.12.19.1", None):
            with self.assertRaises(ValueError):
                pkg.release(bad)
        for value, ok in (("1.2.2", False), ("1.2.3", True), ("1.10.0", True), ("2.0.0", False)):
            self.assertEqual(pkg.satisfies(value, "[1.2.3, 2.0.0)"), ok)
        for bad in ("[1.0, 2.0.0)", "[2.0.0,1.0.0)", "[1.0.0,1.0.0)", "[,2.0.0)", "*"):
            with self.assertRaises(ValueError):
                pkg.interval(bad)

    def test_independent_schema_gates(self):
        for kind, legacy in (("manifest", {"schema_version": 1}), ("lock", {"format": 1}),
                             ("lock", {}), ("environment", {"version": 1})):
            pkg.require_schema(kind, {"schema": 2, "packages": [{"version": "external"}]})
            for bad in (legacy, {}, {"schema": "2"}, {"schema": 2.0}, {"schema": 3}):
                original = bad.copy()
                with self.assertRaises(ValueError):
                    pkg.require_schema(kind, bad)
                self.assertEqual(original, bad)

    def test_manifest_checks_all_edges_and_exports(self):
        manifest = dict(schema=2, kind="module", name="a", version="2026.1228.1",
                        contract="1.0.0", dependencies={}, exports={"api": "src"},
                        distribution={"include": ["manifest.yaml", "src"]})
        self.assertEqual(pkg.validate_v2(manifest), ("module", "a"))
        for change in (dict(schema_version=1), dict(contract="1.0"), dict(exports={"api": "hidden"}),
                       dict(dev_dependencies={"b": "*"}), dict(dependencies={"c": ""}),
                       dict(capabilities={"run": {"d": "[1,2)"}})):
            with self.assertRaises(ValueError):
                pkg.validate_v2({**manifest, **change})


class ConversionTests(unittest.TestCase):
    def test_active_inventory_in_isolation(self):
        from tempfile import TemporaryDirectory
        from dev.tooling.convert_manifests import convert

        agent = Path(__file__).resolve().parents[5]
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for top in ("modules", "skills"):
                shutil.copytree(agent / top, root / top, symlinks=True,
                                ignore=shutil.ignore_patterns("__pycache__"))
            files = list(root.rglob("manifest.yaml"))
            self.assertEqual(len(files), 106)
            evidence = convert(root)
            self.assertEqual(len(evidence), 195)
            self.assertEqual(sum(e["group"].startswith("capabilities.") for e in evidence), 7)
            for edge in evidence:
                self.assertTrue((root / edge["usage"]["file"]).is_file())
                self.assertTrue(pkg.satisfies(edge["baseline"]["contract"], edge["interval"]))
                self.assertTrue(pkg.matches(edge["baseline"]["release"], edge["legacy"]))
            conflicts = [e["consumer"][1] for e in evidence if e["usage"]["kind"] == "conflict"]
            self.assertIn("knowledge/authoring/maintenance/tag", conflicts)
            with self.assertRaises(ValueError):
                convert(root)

    def test_snapshot_calls_override_an_understated_date(self):
        from tempfile import TemporaryDirectory
        from dev.tooling.convert_manifests import convert

        agent = Path(__file__).resolve().parents[5]
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for top in ("modules", "skills"):
                shutil.copytree(agent / top, root / top, symlinks=True,
                                ignore=shutil.ignore_patterns("__pycache__"))
            files = list(root.rglob("manifest.yaml"))
            fs = "core/foundation/common/filesystem"
            config = root / "modules/core/foundation/agent/config/manifest.yaml"
            config.write_text(config.read_text().replace(">=2026.12.19.2", ">=2026.12.19.1"))
            dev = root / "modules/core/foundation/agent/resources/manifest.yaml"
            dev.write_text(dev.read_text() + f'\ndev_dependencies:\n  {fs}: ">=2026.12.19.2,<2027.01.01.1"\n')
            evidence = convert(root)
            self.assertEqual(len(evidence), 188 + 7 + 1)
            calls = {edge["consumer"][1]: edge["usage"] for edge in evidence
                     if edge["provider"] == fs and edge["group"] == "dependencies"}
            self.assertEqual(len(calls), 4)
            for owner, usage in calls.items():
                self.assertEqual(usage["symbol"], "snapshot" if owner.endswith(("resources", "workspace"))
                                 else "read_snapshot")
                self.assertIn(usage["symbol"], (root / usage["file"]).read_text().splitlines()[usage["line"] - 1])
            packages = {m["name"]: m for m in (pkg.load_v2(p.parent) for p in files)}
            self.assertEqual(packages[fs]["contract"], "1.1.0")
            for owner in ("core/foundation/agent/config", "knowledge/instance/document"):
                self.assertEqual(packages[owner]["dependencies"][fs], "[1.1.0, 2.0.0)")
            resources = packages["core/foundation/agent/resources"]
            self.assertEqual(resources["dependencies"][fs], "[1.0.0, 2.0.0)")
            self.assertEqual(resources["dev_dependencies"][fs], "[1.1.0, 2.0.0)")
            self.assertEqual(packages["grilling"]["contract"], "3.0.0")
            self.assertEqual(set(packages["knowledge/ontology/cli"]["capabilities"]),
                             {"generate", "validate", "build"})
            with self.assertRaises(ValueError):
                convert(root)


class FinalizeTests(unittest.TestCase):
    def setUp(self):
        from tempfile import TemporaryDirectory
        from dev.tooling import finalize_packages
        self.tool = finalize_packages
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name) / "before"
        self.work = Path(tmp.name) / "after"
        for name in ("a", "b"):
            root = self.base / "modules" / name
            root.mkdir(parents=True)
            (root / "api.py").write_text("def read(): pass\n")
            (root / "tests").mkdir()
            data = dict(schema=2, kind="module", name=name, version="2026.1228.9",
                        contract="1.2.3", exports={"api": "api.py"},
                        dependencies={"b": "[1.2.3, 2.0.0)"} if name == "a" else {},
                        distribution={"include": ["manifest.yaml", "api.py"], "dev": ["tests"]})
            (root / "manifest.yaml").write_text(yaml.safe_dump(data))
        shutil.copytree(self.base, self.work)
        self.root = self.work / "modules/b"

    def test_effective_content(self):
        digest = self.tool.digest
        initial = digest(self.root)
        path = self.root / "manifest.yaml"
        path.write_text("# comment\n" + path.read_text().replace("1228.9", "1228.10"))
        (self.root / "tests/example").touch()
        self.assertEqual(digest(self.root), initial)
        (self.root / "api.py").chmod(0o755)
        self.assertNotEqual(digest(self.root), initial)

    def test_duplicate_schema_is_not_a_valid_manifest(self):
        path = self.root / "manifest.yaml"
        path.write_text("schema: 1\n" + path.read_text())
        with self.assertRaises(ValueError):
            pkg.load_v2(self.root)

    def test_internal_and_patch(self):
        (self.root / "api.py").write_text("def read(): return 2\n")
        for level, expected in (("internal", "1.2.3"), ("patch", "1.2.4")):
            self.tool.finalize(self.base, self.work, date(2026, 12, 29),
                               {("module", "b"): [level]})
            self.assertEqual(pkg.load_v2(self.root)["version"], "2026.1229.1")
            self.assertEqual(pkg.load_v2(self.root)["contract"], expected)

    def test_complete_once_per_task(self):
        api = self.root / "api.py"
        api.write_text("def read(): return 1\n")
        api.write_text(api.read_text() + "def write(): pass\n")
        for _ in range(2):
            self.tool.finalize(self.base, self.work, date(2026, 12, 28),
                               {("module", "b"): ["patch", "minor"]})
            self.assertEqual(pkg.load_v2(self.root)["version"], "2026.1228.10")
            self.assertEqual(pkg.load_v2(self.root)["contract"], "1.3.0")
            self.assertEqual(pkg.load_v2(self.work / "modules/a")["version"], "2026.1228.9")

    def test_removed_public_symbol_requires_approval(self):
        (self.root / "api.py").write_text("def renamed(): pass\n")
        args = self.base, self.work, date(2027, 1, 1), {}
        with self.assertRaisesRegex(ValueError, "module.*a.*迁移.*回退"):
            self.tool.finalize(*args)
        self.assertEqual(pkg.load_v2(self.root)["version"], "2026.1228.9")
        self.tool.finalize(*args, approved={("module", "b")})
        self.assertEqual(pkg.load_v2(self.root)["version"], "2027.0101.1")
        self.assertEqual(pkg.load_v2(self.root)["contract"], "2.0.0")


class SnapshotProofTests(unittest.TestCase):
    def test_provider_without_required_symbol_is_rejected_before_any_write(self):
        from tempfile import TemporaryDirectory
        from dev.tooling.convert_manifests import convert

        agent = Path(__file__).resolve().parents[5]
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("core/foundation/common/filesystem", "core/foundation/agent/config"):
                shutil.copytree(agent / "modules" / name, root / "modules" / name)
            api = root / "modules/core/foundation/common/filesystem/__init__.py"
            api.write_text(api.read_text().replace("def read_snapshot(", "def removed("))
            before = {p: p.read_bytes() for p in root.rglob("manifest.yaml")}
            with self.assertRaisesRegex(ValueError, "read_snapshot"):
                convert(root)
            self.assertEqual(before, {p: p.read_bytes() for p in before})
