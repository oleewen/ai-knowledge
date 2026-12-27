"""常规集成只核对迁移登记和选集，不加载历史实现。"""
import subprocess
import unittest
from pathlib import Path

import yaml

DEV = Path(__file__).resolve().parents[1]


class MigrationRegistryTests(unittest.TestCase):
    def test_inactive_entries_are_reference_only(self):
        rows = yaml.safe_load((DEV / "migrations/registry.yaml").read_text())["migrations"]
        entries = {row["entry"] for row in rows}
        self.assertEqual(len(entries), len(rows))
        self.assertEqual([r["status"] for r in rows if r["id"] == "ontology-v1"], ["archived"])
        actual = {
            path.relative_to(DEV.parents[1]).as_posix()
            for path in (DEV / "migrations").iterdir()
            if path.is_dir() and any(f.is_file() and f.suffix != ".pyc" for f in path.rglob("*"))
        }
        self.assertEqual(entries, actual)

    def test_integration_keeps_only_long_term_contracts(self):
        names = subprocess.check_output(
            ["bash", DEV / "testing/run.sh", "--suite", "integration", "--list"], text=True
        ).splitlines()
        for name in ["test_migration_registry", *(f"test_cutover_{i:02}" for i in range(1, 12))]:
            self.assertEqual(names.count(name), 1, name)
