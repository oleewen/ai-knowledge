"""Publishing tests: changed-only releases, digest gate, offline bundle, local double."""
from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[5]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.platform.distribution import publishing as p  # noqa: E402

SPAN = ">=2026.12.01.1,<2027.01.01.1"


def _manifest(name: str, version: str, deps: dict[str, str] | None = None, kind: str = "module") -> str:
    lines = [f"kind: {kind}", f"name: {name}", f'version: "{version}"', "dependencies:"]
    for dep, constraint in (deps or {}).items():
        lines.append(f'  {dep}: "{constraint}"')
    lines += ["distribution:", "  include: [manifest.yaml]"]
    return "\n".join(lines) + "\n"


class PublishingApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="publishing-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, directory: str, body: str) -> Path:
        path = self.root / directory / "manifest.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8", newline="\n")
        return path

    def test_only_changed_packages_are_released(self):
        low = self.write("b-low", _manifest("b", "2026.12.19.1"))
        self.write("b-high", _manifest("b", "2026.12.19.2"))
        self.write("a", _manifest("a", "2026.12.19.1", {"b": SPAN}))
        published = {"packages": {"b": {"version": "2026.12.19.2",
                                        "digest": hashlib.sha256((self.root / "b-high" / "manifest.yaml").read_bytes()).hexdigest()}}}
        plan = p.release_plan(published, {"roots": ["a"], "manifests": self.root})
        self.assertEqual([item["name"] for item in plan["releases"]], ["a"])
        self.assertEqual(plan["combination"], ["b", "a"])
        self.assertEqual(plan["releases"][0]["tag"], "modules/a/v2026.12.19.1")

    def test_digest_mismatch_blocks(self):
        self.write("a", _manifest("a", "2026.12.19.1"))
        with self.assertRaises(ValueError) as caught:
            p.release_plan({"packages": {}}, {"roots": ["a"], "manifests": self.root,
                                              "bytes": {"a": b"tampered"}})
        self.assertTrue(str(caught.exception).startswith("摘要异常:"))

    def test_publish_point_needs_version_and_commit(self):
        point = p.publish_point("2026.12.19", "abc123")
        self.assertEqual(point["identity"], "2026.12.19@abc123")
        self.assertEqual(point["marker"], "docs-publish: version 2026.12.19")
        with self.assertRaises(p.PublishingError):
            p.publish_point("2026.12.19", "")

    def test_offline_bundle_is_reproducible(self):
        manifest = self.write("a", _manifest("a", "2026.12.19.1"))
        plan = p.release_plan({"packages": {}}, {"roots": ["a"], "manifests": self.root})
        sources = {"a": manifest}
        first = self.root / "bundle-1"
        second = self.root / "bundle-2"
        index1 = p.build_offline_bundle(plan, sources, first)
        index2 = p.build_offline_bundle(plan, sources, second)
        self.assertEqual(index1, index2)
        self.assertEqual((first / "index.json").read_bytes(), (second / "index.json").read_bytes())
        self.assertTrue((first / "releases" / "2026.12.19.1" / "a").is_file())

    def test_local_double_simulates_partial_remote_failure(self):
        self.write("a", _manifest("a", "2026.12.19.1", {"b": SPAN}))
        self.write("b", _manifest("b", "2026.12.19.1"))
        plan = p.release_plan({"packages": {}}, {"roots": ["a"], "manifests": self.root})
        result = p.simulate_destinations(plan, ["local-double"], failing=["a"])
        self.assertTrue(result["partial"])
        self.assertEqual(result["stopped_at"], "a")
        self.assertEqual(result["written"], ["b"])
        self.assertIn("pending", result["evidence"])


if __name__ == "__main__":
    unittest.main()
