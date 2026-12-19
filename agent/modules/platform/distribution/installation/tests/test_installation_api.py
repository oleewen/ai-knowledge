"""Installation tests: plan immutability, shared deps, hand edits, rollback, idempotency."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[5]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.platform.distribution import installation as i  # noqa: E402


def _manifest(name: str, version: str = "2026.12.19.1", deps: dict[str, str] | None = None) -> str:
    lines = ["kind: module", f"name: {name}", f'version: "{version}"']
    if deps:
        lines.append("dependencies:")
        for key, value in deps.items():
            lines.append(f'  {key}: "{value}"')
    lines += ["distribution:", "  include: [src/, manifest.yaml]"]
    return "\n".join(lines) + "\n"


class InstallationApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="installation-")
        self.addCleanup(self.temp.cleanup)
        self.catalog = Path(self.temp.name) / "catalog"
        self.store = Path(self.temp.name) / "store"
        self.write("a", _manifest("a", deps={"b": ">=2026.12.01.1,<2027.01.01.1"}))
        self.write("b", _manifest("b"))

    def write(self, directory: str, body: str) -> Path:
        path = self.catalog / directory / "manifest.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8", newline="\n")
        (self.catalog / directory / "src").mkdir(parents=True, exist_ok=True)
        (self.catalog / directory / "src" / "mod.py").write_text("VALUE = 1\n", encoding="utf-8")
        return path

    def test_plan_is_deterministic_and_orders_dependencies_first(self):
        plan = i.build_install_plan(self.catalog, ["a"])
        self.assertEqual(plan["order"], ["b", "a"])
        self.assertEqual(i.build_install_plan(self.catalog, ["a"]), plan)

    def test_preview_writes_nothing(self):
        before = sorted(p.name for p in self.catalog.rglob("*"))
        i.build_install_plan(self.catalog, ["a"])
        self.assertEqual(sorted(p.name for p in self.catalog.rglob("*")), before)
        self.assertFalse(self.store.exists())

    def test_apply_installs_shared_dependency_once_and_is_idempotent(self):
        plan = i.build_install_plan(self.catalog, ["a"])
        first = i.apply_plan(self.store, plan, source_root=self.catalog)
        self.assertEqual(sorted(first["installed"]), ["a", "b"])
        self.assertTrue((self.store / "b" / "src" / "mod.py").is_file())
        lock = (self.store / "manifest.lock").read_text(encoding="utf-8")
        second = i.apply_plan(self.store, plan, source_root=self.catalog)
        self.assertEqual(sorted(second["installed"]), ["a", "b"])
        self.assertEqual((self.store / "manifest.lock").read_text(encoding="utf-8"), lock)

    def test_hand_modified_file_stops_the_run_and_is_preserved(self):
        plan = i.build_install_plan(self.catalog, ["a"])
        i.apply_plan(self.store, plan, source_root=self.catalog)
        target = self.store / "a" / "src" / "mod.py"
        target.write_text("VALUE = 'hand edited'\n", encoding="utf-8")
        with self.assertRaises(i.InstallPlanError) as caught:
            i.apply_plan(self.store, plan, source_root=self.catalog)
        self.assertIn("手改", str(caught.exception))
        self.assertEqual(target.read_text(encoding="utf-8"), "VALUE = 'hand edited'\n")

    def test_partial_failure_rolls_the_whole_batch_back(self):
        plan = i.build_install_plan(self.catalog, ["a"])
        i.apply_plan(self.store, plan, source_root=self.catalog)
        before = {p.relative_to(self.store).as_posix(): p.read_bytes()
                  for p in sorted(self.store.rglob("*")) if p.is_file()}
        broken = dict(plan)
        broken["packages"] = [dict(item) for item in plan["packages"]]
        broken["packages"][0]["source"] = str(self.catalog / "missing")
        with self.assertRaises(Exception):
            i.apply_plan(self.store, broken, source_root=self.catalog)
        after = {p.relative_to(self.store).as_posix(): p.read_bytes()
                 for p in sorted(self.store.rglob("*")) if p.is_file()}
        self.assertEqual(before, after)

    def test_interrupted_transaction_keeps_backup_for_manual_recovery(self):
        backup = Path(self.temp.name) / "txn"
        paths = [self.store / "manifest.lock"]
        i.begin_transaction(backup, paths)
        self.assertTrue((backup / "manifest.json").is_file())
        # a killed run leaves the backup in place; rollback restores absence
        i.rollback_transaction(backup)
        self.assertFalse((self.store / "manifest.lock").exists())


if __name__ == "__main__":
    unittest.main()
