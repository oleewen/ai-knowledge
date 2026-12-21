"""常规集成只核对迁移登记和选集，不加载历史实现。"""
import subprocess
import unittest
from pathlib import Path

import yaml

DEV = Path(__file__).resolve().parents[1]


class MigrationRegistryTests(unittest.TestCase):
    def test_inactive_entries_are_reference_only(self):
        rows = yaml.safe_load((DEV / "migrations/registry.yaml").read_text())["migrations"]
        for name, status in (("skill-cutover", "disabled"), ("ontology-v1", "archived")):
            self.assertEqual([r["status"] for r in rows if r["id"] == name], [status])

    def test_integration_keeps_only_long_term_contracts(self):
        names = subprocess.check_output(
            ["bash", DEV / "testing/run.sh", "--suite", "integration", "--list"], text=True
        ).splitlines()
        self.assertNotIn("test_migration_skill_cutover", names)
        for name in ["test_migration_registry", *(f"test_cutover_{i:02}" for i in range(1, 12))]:
            self.assertEqual(names.count(name), 1, name)
