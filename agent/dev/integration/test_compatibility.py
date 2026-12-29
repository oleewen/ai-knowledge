"""当前清单依赖：最低支持范围必须匹配，越界版本必须判定不兼容。"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
AGENT = REPO / "agent"
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
if str(AGENT) not in sys.path:
    sys.path.insert(0, str(AGENT))

from modules.core.development.packaging import dependency_groups, interval, satisfies  # noqa: E402
from units import COMPAT_LIB, iter_release_units, load_manifest, package_root  # noqa: E402


def _catalog(repo: Path) -> dict[str, dict]:
    found = {}
    for unit in list(iter_release_units(repo)) + [COMPAT_LIB]:
        data = load_manifest(repo, unit)
        found[str(data["name"])] = data
    return found


def _edges(catalog):
    for name, data in catalog.items():
        for group, deps in dependency_groups(data):
            for dep, spec in deps.items():
                yield f"{name}.{group}->{dep}", dep, spec


class CompatibilityMatrixTests(unittest.TestCase):
    def test_current_versions_satisfy_declared_ranges(self):
        catalog = _catalog(REPO)
        for edge, dep, spec in _edges(catalog):
            with self.subTest(edge=edge):
                self.assertIn(dep, catalog)
                self.assertTrue(satisfies(catalog[dep]["contract"], spec), spec)

    def test_versions_outside_declared_ranges_are_incompatible(self):
        catalog = _catalog(REPO)
        edges = list(_edges(catalog))
        self.assertTrue(edges)
        for edge, dep, spec in edges:
            with self.subTest(edge=edge):
                low, high = interval(spec)
                self.assertTrue(satisfies(catalog[dep]["contract"], spec))
                self.assertTrue(satisfies(".".join(map(str, low)), spec))
                self.assertFalse(satisfies(".".join(map(str, high)), spec))
                major, minor, patch = low
                if patch:
                    below = (major, minor, patch - 1)
                elif minor:
                    below = (major, minor - 1, 999)
                elif major:
                    below = (major - 1, 999, 999)
                else:
                    continue
                self.assertFalse(satisfies(".".join(map(str, below)), spec))

    def test_scripts_lib_is_compatibility_provider_not_release_unit(self):
        self.assertTrue((package_root(REPO, COMPAT_LIB) / "manifest.yaml").is_file())
        self.assertNotIn(COMPAT_LIB, iter_release_units(REPO))
        data = yaml.safe_load((package_root(REPO, COMPAT_LIB) / "manifest.yaml").read_text(encoding="utf-8"))
        self.assertEqual(data["name"], "core/foundation/scripts/lib")
