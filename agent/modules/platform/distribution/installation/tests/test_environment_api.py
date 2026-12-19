"""Environment operations: install, upgrade, repair and shared removal."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

_AGENT = Path(__file__).resolve().parents[5]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.platform.distribution import installation as i  # noqa: E402
from modules.platform.distribution.installation import environment as env  # noqa: E402


def _manifest(name: str, version: str = "2026.12.19.1", deps: dict[str, str] | None = None) -> str:
    lines = [
        "schema_version: 1",
        "kind: module",
        f"name: {name}",
        f'version: "{version}"',
        "dependencies:" if deps else "dependencies: {}",
    ]
    if deps:
        for key, value in deps.items():
            lines.append(f'  {key}: "{value}"')
    lines += [
        "exports:",
        "  api: src/mod.py",
        "distribution:",
        "  include: [manifest.yaml, src/mod.py]",
        "  dev: []",
    ]
    return "\n".join(lines) + "\n"


class EnvironmentApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="environment-")
        self.addCleanup(self.temp.cleanup)
        self.catalog = Path(self.temp.name) / "catalog"
        self.store = Path(self.temp.name) / "store"
        self.catalog.mkdir()
        self.store.mkdir()
        self.write("b")
        self.write("a", deps={"b": ">=2026.12.19.1,<2027.01.01.1"})
        self.write("c", deps={"b": ">=2026.12.19.1,<2027.01.01.1"})

    def write(self, name: str, version: str = "2026.12.19.1", deps=None, body: str = "VALUE = 1\n") -> None:
        root = self.catalog / name
        (root / "src").mkdir(parents=True, exist_ok=True)
        (root / "manifest.yaml").write_text(_manifest(name, version, deps), encoding="utf-8")
        (root / "src" / "mod.py").write_text(body, encoding="utf-8")

    def apply(self, operation: str, names: list[str]) -> dict:
        plan = i.preview(operation, self.catalog, self.store, names)
        return i.apply_environment(operation, self.catalog, self.store, names, i.approval_digest(plan))

    def test_public_api_exports_environment_operations(self):
        for name in ("preview", "apply_environment", "approval_digest"):
            self.assertTrue(callable(getattr(i, name, None)), name)

    def test_install_does_not_upgrade_existing_packages(self):
        self.apply("install", ["a"])
        self.write("a", version="2026.12.19.2", deps={"b": ">=2026.12.19.1,<2027.01.01.1"}, body="VALUE = 2\n")
        with self.assertRaises(i.InstallPlanError) as caught:
            i.preview("install", self.catalog, self.store, ["a"])
        self.assertIn("升级或修复", str(caught.exception))
        version = yaml.safe_load((self.store / "modules" / "a" / "manifest.yaml").read_text(encoding="utf-8"))["version"]
        self.assertEqual(version, "2026.12.19.1")

    def test_repair_restores_missing_files_without_changing_version(self):
        self.apply("install", ["a"])
        target = self.store / "modules" / "a" / "src" / "mod.py"
        target.unlink()
        self.apply("repair", ["a"])
        self.assertEqual(target.read_text(encoding="utf-8"), "VALUE = 1\n")
        version = yaml.safe_load((self.store / "modules" / "a" / "manifest.yaml").read_text(encoding="utf-8"))["version"]
        self.assertEqual(version, "2026.12.19.1")

    def test_repair_refuses_when_catalog_moved_and_does_not_upgrade(self):
        self.apply("install", ["a"])
        target = self.store / "modules" / "a" / "src" / "mod.py"
        target.unlink()
        self.write("a", version="2026.12.19.2", deps={"b": ">=2026.12.19.1,<2027.01.01.1"}, body="VALUE = 2\n")
        with self.assertRaises(i.InstallPlanError):
            i.preview("repair", self.catalog, self.store, ["a"])
        self.assertFalse(target.exists())
        version = yaml.safe_load((self.store / "modules" / "a" / "manifest.yaml").read_text(encoding="utf-8"))["version"]
        self.assertEqual(version, "2026.12.19.1")

    def test_remove_keeps_shared_dependency(self):
        self.apply("install", ["a", "c"])
        plan = i.preview("remove", self.catalog, self.store, ["a"])
        self.assertEqual(plan["removed"], ["a"])
        self.assertEqual(sorted(item["name"] for item in plan["packages"]), ["b", "c"])
        self.apply("remove", ["a"])
        self.assertFalse((self.store / "modules" / "a").exists())
        self.assertTrue((self.store / "modules" / "b" / "src" / "mod.py").is_file())
        self.assertTrue((self.store / "modules" / "c" / "src" / "mod.py").is_file())

    def _lock(self) -> Path:
        return self.store / ".agent-install" / "operation.lock"

    def test_begin_transaction_failure_releases_operation_lock(self):
        plan = i.preview("install", self.catalog, self.store, ["a"])
        with patch.object(env, "begin_transaction", side_effect=RuntimeError("begin failed")):
            with self.assertRaises(RuntimeError):
                i.apply_environment(
                    "install", self.catalog, self.store, ["a"], i.approval_digest(plan)
                )
        self.assertFalse(self._lock().exists())
        self.apply("install", ["a"])
        self.assertTrue((self.store / "modules" / "a" / "src" / "mod.py").is_file())

    def test_commit_transaction_failure_releases_operation_lock(self):
        self.apply("install", ["a"])
        self.write("c", deps={"b": ">=2026.12.19.1,<2027.01.01.1"})
        plan = i.preview("install", self.catalog, self.store, ["c"])
        with patch.object(env, "commit_transaction", side_effect=RuntimeError("commit failed")):
            with self.assertRaises(RuntimeError):
                i.apply_environment(
                    "install", self.catalog, self.store, ["c"], i.approval_digest(plan)
                )
        self.assertFalse(self._lock().exists())
        try:
            i.preview("install", self.catalog, self.store, ["c"])
        except i.InstallPlanError as exc:
            self.assertNotIn("环境正在修改或有中断事务", str(exc))

    def test_keyboard_interrupt_keeps_operation_lock(self):
        plan = i.preview("install", self.catalog, self.store, ["a"])
        real_begin = env.begin_transaction

        def interrupt_after_begin(backup, paths):
            real_begin(backup, paths)
            raise KeyboardInterrupt

        with patch.object(env, "begin_transaction", side_effect=interrupt_after_begin):
            with self.assertRaises(KeyboardInterrupt):
                i.apply_environment(
                    "install", self.catalog, self.store, ["a"], i.approval_digest(plan)
                )
        self.assertTrue(self._lock().exists())
        with self.assertRaises(i.InstallPlanError) as caught:
            i.apply_environment(
                "install", self.catalog, self.store, ["a"], i.approval_digest(plan)
            )
        self.assertIn("环境正在修改或有中断事务", str(caught.exception))
        self.assertTrue(self._lock().exists())

    def test_rollback_failure_keeps_operation_lock(self):
        plan = i.preview("install", self.catalog, self.store, ["a"])
        with patch.object(env, "write_lock", side_effect=RuntimeError("activate failed")):
            with patch.object(env, "rollback_transaction", side_effect=RuntimeError("rollback failed")):
                with self.assertRaises(RuntimeError):
                    i.apply_environment(
                        "install", self.catalog, self.store, ["a"], i.approval_digest(plan)
                    )
        self.assertTrue(self._lock().exists())
        with self.assertRaises(Exception):
            i.apply_environment(
                "install", self.catalog, self.store, ["a"], i.approval_digest(plan)
            )
        self.assertTrue(self._lock().exists())


if __name__ == "__main__":
    unittest.main()
