"""103 个独立发布单元（排除兼容库）的源码树与空安装树矩阵。"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from units import RELEASE_UNITS, iter_release_units, load_manifest, package_root  # noqa: E402


REPO = Path(__file__).resolve().parents[3]


class UnitMatrixTests(unittest.TestCase):
    def test_release_units_match_declared_manifest_set(self):
        units = iter_release_units(REPO)
        self.assertEqual(len(units), 103)
        self.assertEqual(sum(u.startswith("agent/modules/") for u in units), 68)
        self.assertEqual(sum(u.startswith("agent/skills/") for u in units), 35)
        self.assertEqual(tuple(units), RELEASE_UNITS)
        self.assertNotIn("agent/modules/core/foundation/scripts/lib", units)

    def test_each_unit_has_manifest_on_source_tree(self):
        missing = [
            unit for unit in iter_release_units(REPO)
            if not (package_root(REPO, unit) / "manifest.yaml").is_file()
        ]
        self.assertEqual(missing, [])

    def test_source_include_exists_and_excludes_dev_resources(self):
        problems = []
        for unit in iter_release_units(REPO):
            root = package_root(REPO, unit)
            data = load_manifest(REPO, unit)
            include = ((data.get("distribution") or {}).get("include")) or []
            for item in include:
                if not (root / str(item)).exists():
                    problems.append(f"{unit} missing {item}")
                if str(item).split("/", 1)[0] in {"tests", "evals"}:
                    problems.append(f"{unit} include leaks {item}")
        self.assertEqual(problems, [])
