"""Resolution tests: order, cycles, conflicts, lock reuse, deterministic locks."""
from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[5]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.platform.distribution import resolution as r  # noqa: E402

SPAN = ">=2026.12.01.1,<2027.01.01.1"


def _manifest(name: str, version: str, dependencies: dict[str, str] | None = None) -> str:
    lines = ["kind: module", f"name: {name}", f'version: "{version}"', "dependencies:"]
    for dep, constraint in (dependencies or {}).items():
        lines.append(f'  {dep}: "{constraint}"')
    return "\n".join(lines) + "\n"


class ResolutionApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="resolution-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, directory: str, body: str) -> Path:
        path = self.root / directory / "manifest.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8", newline="\n")
        return path

    def test_dependency_first_and_shared_once(self):
        self.write("A", _manifest("A", "2026.12.15.1", {"B": SPAN, "C": SPAN}))
        self.write("B", _manifest("B", "2026.12.15.1", {"D": SPAN}))
        self.write("C", _manifest("C", "2026.12.15.1", {"D": SPAN}))
        self.write("D", _manifest("D", "2026.12.15.1"))
        self.assertEqual(r.resolve_packages(["A"], self.root), ["D", "B", "C", "A"])

    def test_cycle_reports_chain_and_writes_nothing(self):
        self.write("A", _manifest("A", "2026.12.15.1", {"B": SPAN}))
        self.write("B", _manifest("B", "2026.12.15.1", {"A": SPAN}))
        before = sorted(p.name for p in self.root.rglob("*"))
        with self.assertRaises(r.PackageResolveError) as caught:
            r.resolve_packages(["A"], self.root)
        self.assertEqual(caught.exception.chain, "A/B/A")
        self.assertEqual(sorted(p.name for p in self.root.rglob("*")), before)

    def test_conflict_reports_package_chain(self):
        self.write("A", _manifest("A", "2026.12.15.1", {"B": SPAN, "C": SPAN}))
        self.write("B", _manifest("B", "2026.12.15.1", {"D": ">=2026.12.01.1,<2026.12.16.1"}))
        self.write("C", _manifest("C", "2026.12.15.1", {"D": ">=2026.12.20.1,<2026.12.21.1"}))
        self.write("D", _manifest("D", "2026.12.15.1"))
        with self.assertRaises(r.PackageResolveError) as caught:
            r.resolve_packages(["A"], self.root)
        parts = caught.exception.chain.split("/")
        self.assertIn("D", parts)
        self.assertEqual(len(parts), len(set(parts)))

    def test_version_order_is_numeric_not_lexical(self):
        self.write("A", _manifest("A", "2026.12.15.1", {"B": SPAN}))
        self.write("B-low", _manifest("B", "2026.12.15.2"))
        self.write("B-high", _manifest("B", "2026.12.15.10"))
        selected = r.resolved_packages(["A"], self.root)
        self.assertEqual([item["version"] for item in selected if item["name"] == "B"], ["2026.12.15.10"])

    def test_lock_is_deterministic_and_reusable(self):
        path = self.write("A", _manifest("A", "2026.12.15.1", {"B": SPAN}))
        self.write("B", _manifest("B", "2026.12.15.1"))
        first = r.build_lock(["A"], self.root)
        second = r.build_lock(["A"], self.root)
        self.assertEqual(first, second)
        self.assertEqual(first["fingerprint"], second["fingerprint"])
        self.assertNotIn("manifest", str(first))
        # a matching lock pins the exact version
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        (self.root / "manifest.lock").write_text(
            "packages:\n"
            "  - kind: module\n    name: A\n    version: \"2026.12.15.1\"\n"
            f"    digest: \"{digest}\"\n"
            "  - kind: module\n    name: B\n    version: \"2026.12.15.1\"\n"
            f"    digest: \"{hashlib.sha256((self.root / 'B' / 'manifest.yaml').read_bytes()).hexdigest()}\"\n",
            encoding="utf-8",
        )
        self.assertEqual(r.resolve_packages(["A"], self.root), ["B", "A"])

    def test_mismatched_lock_digest_is_not_reused(self):
        self.write("A", _manifest("A", "2026.12.15.1", {"B": SPAN}))
        self.write("B", _manifest("B", "2026.12.15.1"))
        (self.root / "manifest.lock").write_text(
            "packages:\n  - kind: module\n    name: A\n    version: \"2026.12.15.1\"\n"
            f"    digest: \"{'0' * 64}\"\n",
            encoding="utf-8",
        )
        # digest mismatch -> lock ignored, solver still resolves
        self.assertEqual(r.resolve_packages(["A"], self.root), ["B", "A"])


if __name__ == "__main__":
    unittest.main()
