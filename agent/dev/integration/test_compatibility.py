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

from modules.core.development.packaging import matches  # noqa: E402
from units import COMPAT_LIB, iter_release_units, load_manifest, package_root  # noqa: E402


def _catalog(repo: Path) -> dict[str, dict]:
    found = {}
    for unit in list(iter_release_units(repo)) + [COMPAT_LIB]:
        data = load_manifest(repo, unit)
        found[str(data["name"])] = data
    return found


def _below_min(version: str) -> str | None:
    year, month, day, serial = version.split(".")
    serial_n = int(serial)
    if serial_n > 1:
        return f"{year}.{month}.{day}.{serial_n - 1}"
    day_n = int(day)
    if day_n > 1:
        return f"{year}.{month}.{day_n - 1:02d}.1"
    return None


class CompatibilityMatrixTests(unittest.TestCase):
    def test_current_versions_satisfy_declared_ranges(self):
        catalog = _catalog(REPO)
        mismatches = []
        for name, data in catalog.items():
            deps = data.get("dependencies") or {}
            self.assertIsInstance(deps, dict)
            for dep, spec in deps.items():
                provider = catalog.get(dep)
                if provider is None:
                    mismatches.append(f"{name} 缺少提供方 {dep}")
                    continue
                if not matches(str(provider["version"]), str(spec)):
                    mismatches.append(f"{name} -> {dep} {provider['version']} 不满足 {spec}")
        self.assertEqual(mismatches, [])

    def test_versions_outside_declared_ranges_are_incompatible(self):
        catalog = _catalog(REPO)
        checked = 0
        failures = []
        for name, data in catalog.items():
            deps = data.get("dependencies") or {}
            for dep, spec in deps.items():
                spec = str(spec)
                provider = catalog[dep]
                current = str(provider["version"])
                self.assertTrue(matches(current, spec), f"{name}->{dep} 当前版本应兼容")
                minimum = None
                for clause in spec.split(","):
                    clause = clause.strip()
                    if clause.startswith(">="):
                        minimum = clause[2:].strip()
                        break
                lower = _below_min(minimum) if minimum else None
                if minimum and lower and not matches(lower, spec):
                    checked += 1
                elif minimum and lower and matches(lower, spec):
                    failures.append(f"{name}->{dep} 低于下限的 {lower} 仍满足 {spec}")
                if "<2027.01.01.1" in spec.replace(" ", ""):
                    if matches("2027.01.01.1", spec):
                        failures.append(f"{name}->{dep} 上界版本仍被接受: {spec}")
                    else:
                        checked += 1
        self.assertEqual(failures, [])
        self.assertGreater(checked, 0)

    def test_scripts_lib_is_compatibility_provider_not_release_unit(self):
        self.assertTrue((package_root(REPO, COMPAT_LIB) / "manifest.yaml").is_file())
        self.assertNotIn(COMPAT_LIB, iter_release_units(REPO))
        data = yaml.safe_load((package_root(REPO, COMPAT_LIB) / "manifest.yaml").read_text(encoding="utf-8"))
        self.assertEqual(data["name"], "core/foundation/scripts/lib")
