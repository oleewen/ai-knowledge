"""Catalog tests: snapshot, digest/signature trust, missing source, offline guard."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[5]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.platform.distribution import catalog as c  # noqa: E402


def _manifest(name: str, version: str, dependencies: dict[str, str] | None = None) -> str:
    lines = ["kind: module", f"name: {name}", f'version: "{version}"', "dependencies:"]
    for dep, constraint in (dependencies or {}).items():
        lines.append(f'  {dep}: "{constraint}"')
    return "\n".join(lines) + "\n"


class CatalogApiTests(unittest.TestCase):
    def _write(self, root: Path, directory: str, body: str) -> Path:
        path = root / directory / "manifest.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8", newline="\n")
        return path

    def test_snapshot_carries_digest_and_dependencies(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = self._write(root, "A", _manifest("A", "2026.12.15.1", {"B": ">=2026.12.01.1"}))
            candidates = c.snapshot(root)
            self.assertEqual(len(candidates), 1)
            item = candidates[0]
            self.assertEqual(item.name, "A")
            self.assertEqual(item.digest, c.digest_bytes(path.read_bytes()))
            self.assertEqual(item.dependencies["B"], ">=2026.12.01.1")

    def test_invalid_kind_and_duplicate_identity_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write(root, "A", "kind: bundle\nname: A\nversion: \"2026.12.15.1\"\n")
            with self.assertRaises(c.CatalogError) as caught:
                c.snapshot(root)
            self.assertTrue(str(caught.exception).startswith("非法种类:"))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write(root, "one", _manifest("A", "2026.12.15.1"))
            self._write(root, "two", _manifest("A", "2026.12.15.1"))
            with self.assertRaises(c.CatalogError) as caught:
                c.snapshot(root)
            self.assertTrue(str(caught.exception).startswith("重复身份:"))

    def test_digest_and_signature_mismatch_never_activate(self):
        raw = b"payload"
        self.assertEqual(c.verify_artifact(raw, c.digest_bytes(raw)), c.digest_bytes(raw))
        with self.assertRaises(c.TrustError):
            c.verify_artifact(raw, "0" * 64)
        with self.assertRaises(c.TrustError):
            c.verify_artifact(raw, "")
        with self.assertRaises(c.TrustError):
            c.verify_signature(raw, "deadbeef", required=True)
        with self.assertRaises(c.TrustError):
            c.verify_signature(raw, None, required=True)
        self.assertTrue(c.verify_signature(raw, c.digest_bytes(raw), required=True))

    def test_missing_source_fails_closed(self):
        with self.assertRaises(c.SourceMissing):
            c.require_source([c.Source("local")], "absent")

    def test_offline_refuses_remote_providers(self):
        c.require_offline_safe([c.Source("local")], offline=True)
        with self.assertRaises(c.OfflineViolation):
            c.require_offline_safe([c.Source("origin", provider="git")], offline=True)
        c.require_offline_safe([c.Source("origin", provider="git")], offline=False)

    def test_coverage_gaps_reported(self):
        candidates = [c.Candidate("module", "A", "2026.12.15.1", "d")]
        self.assertEqual(c.coverage_gaps(candidates, [("A", "2026.12.15.1")]), [])
        self.assertEqual(c.coverage_gaps(candidates, [("A", "2026.12.16.1")]), ["A 2026.12.16.1"])


if __name__ == "__main__":
    unittest.main()
