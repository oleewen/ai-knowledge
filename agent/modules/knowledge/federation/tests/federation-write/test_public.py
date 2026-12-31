"""Installed federation closure exposes relation and migration modules only."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

import yaml

from entry_fixture import ROOT, EntrypointFixture


class PublicTools(EntrypointFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.home = self.base / "agents"
        package = Path("modules/knowledge/federation")
        self.domain = self.home / package
        source = ROOT / "agent" / package
        spec = yaml.safe_load((source / "manifest.yaml").read_text(encoding="utf-8"))
        self.exports = spec["exports"]
        self.include = spec["distribution"]["include"]
        for name in self.include:
            src, dst = source / name, self.domain / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            if src.is_dir():
                shutil.copytree(src, dst)
            else:
                shutil.copy2(src, dst)
        distribution = source.parent / "distribution"
        dist_spec = yaml.safe_load(
            (distribution / "manifest.yaml").read_text(encoding="utf-8"))
        for name in dist_spec["distribution"]["include"]:
            src = distribution / name
            dst = self.domain.parent / "distribution" / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            if src.is_dir():
                shutil.copytree(src, dst)
            else:
                shutil.copy2(src, dst)
        for name in ("instance", "ontology"):
            shutil.copytree(source.parent / name, self.domain.parent / name,
                            ignore=shutil.ignore_patterns("tests", "__pycache__"))
        shutil.copytree(ROOT / "agent/modules/core/foundation/common",
                        self.home / "modules/core/foundation/common",
                        ignore=shutil.ignore_patterns("tests", "__pycache__"))
        configs = self.base / ".agents" / "configs"
        configs.parent.mkdir(exist_ok=True)
        configs.write_text(f"WORK_SPACE={self.base}\n", encoding="utf-8")

    def installed(self, code, *args):
        env = {**os.environ, "PYTHONPATH": "", "HOME": str(self.base),
               "PYTHONDONTWRITEBYTECODE": "1", "GIT_CONFIG_NOSYSTEM": "1",
               "GIT_CONFIG_GLOBAL": os.devnull}
        return subprocess.run(
            [sys.executable, "-B", "-c", code, str(self.home), *map(str, args)],
            cwd=self.source.parent, env=env, capture_output=True, text=True)

    def modern_library(self, name, layer, identity):
        repo = self.base / name
        root = repo / "docs"
        root.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        subprocess.run(["git", "-C", str(repo), "remote", "add", "origin",
                        f"https://github.com/test/{name}.git"], check=True)
        (root / "knowledge.yaml").write_text(
            yaml.safe_dump(dict(schemaVersion="1.0.0", id=identity,
                                name=name, layer=layer),
                           allow_unicode=True, sort_keys=False),
            encoding="utf-8")
        return root

    def test_legacy_exports_and_entries_are_not_public(self):
        self.assertIn("relationships", self.exports)
        self.assertIn("migration", self.exports)
        for name in ("write", "link", "rewrite_http", "recovery"):
            self.assertNotIn(name, self.exports)
        for entry in ("federation-write.py", "docs-link.sh",
                      "link-config.sh", "link-maintenance.sh"):
            self.assertNotIn(entry, self.include)
            self.assertFalse((self.domain / entry).exists(), entry)
        self.assertTrue((self.domain / self.exports["relationships"]).is_file())
        self.assertTrue((self.domain / self.exports["migration"]).is_file())

    def test_installed_migration_preview_reads_legacy_without_writes(self):
        (self.source / "knowledge").mkdir()
        (self.source / "knowledge/example.md").write_text("# 示例\n", encoding="utf-8")
        before = {p.relative_to(self.source).as_posix(): p.read_bytes()
                  for p in self.source.rglob("*") if p.is_file()}
        result = self.installed("""
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from modules.knowledge.federation import migration
plan = migration.preview(Path(sys.argv[2]))
assert plan["operation"] == "kb-migrate", plan
assert plan["status"] == "ready", plan
assert plan["writes"], plan
assert not (Path(sys.argv[2]) / "knowledge.yaml").exists()
print(json.dumps(plan, ensure_ascii=False))
""", self.source)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["operation"], "kb-migrate")
        after = {p.relative_to(self.source).as_posix(): p.read_bytes()
                 for p in self.source.rglob("*") if p.is_file()}
        self.assertEqual(after, before)

    def test_installed_relationships_preview_apply_and_view(self):
        app = self.modern_library(
            "modern-app", "application",
            "KB-11111111-1111-4111-8111-111111111111")
        system = self.modern_library(
            "modern-sys", "system",
            "KB-22222222-2222-4222-8222-222222222222")
        result = self.installed("""
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from modules.knowledge.federation import relationships
app, system = map(Path, sys.argv[2:4])
plan = relationships.preview(app, system)
assert plan["writes"] == ["child", "parent"], plan
assert relationships.view(app)["writes"] is False
result = relationships.apply(app, system, plan["approval"])
assert result["changed"] is True, result
assert relationships.view(app)["parent_status"]["effective"] is True
assert relationships.view(system)["children_status"][0]["effective"] is True
print(json.dumps(result, ensure_ascii=False))
""", app, system)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(result.stdout)["changed"])


if __name__ == "__main__":
    unittest.main()
