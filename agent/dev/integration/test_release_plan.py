"""发布计划：版本排序、锁复用与摘要校验。"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from release_support import SRC, SPAN, _bash5, _manifest, _sha, _snapshot


class ReleasePlanTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="release-plan-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.bash = _bash5()

    def write(self, relative: str, body: str) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8", newline="\n")
        return path

    def load_release_plan(self):
        release_py = SRC / "release.py"
        self.assertTrue(release_py.is_file(), "缺少接口 release_plan：release.py 不存在")
        from release import release_plan

        return release_plan

    def test_same_day_serial_ten_sorts_above_two(self):
        low = self.write("foundation-low/manifest.yaml", _manifest("core/foundation", "2026.12.16.2"))
        high = self.write("foundation-high/manifest.yaml", _manifest("core/foundation", "2026.12.16.10"))
        skill = self.write(
            "publish/manifest.yaml",
            _manifest(
                "docs-publish",
                "2026.12.16.1",
                {"core/foundation": ">=2026.12.16.1,<2027.01.01.1"},
                kind="skill",
            ),
        )
        preview = self.root / "preview"
        preview.mkdir()
        (preview / "keep.txt").write_text("stay\n", encoding="utf-8", newline="\n")
        before = _snapshot(self.root)
        release_plan = self.load_release_plan()
        plan = release_plan(
            {"packages": {}},
            {"roots": ["docs-publish"], "manifests": self.root, "preview_root": str(preview)},
        )
        self.assertEqual(plan["combination"], ["core/foundation", "docs-publish"])
        by_name = {item["name"]: item for item in plan["releases"]}
        self.assertEqual(set(by_name), {"core/foundation", "docs-publish"})
        self.assertEqual([item["name"] for item in plan["releases"]], ["core/foundation", "docs-publish"])
        foundation = by_name["core/foundation"]
        self.assertEqual(foundation["version"], "2026.12.16.10")
        self.assertNotEqual(foundation["version"], "2026.12.16.2")
        self.assertEqual(foundation["kind"], "module")
        self.assertEqual(foundation["tag"], "modules/core/foundation/v2026.12.16.10")
        self.assertEqual(foundation["artifact"], "releases/2026.12.16.10/core/foundation")
        self.assertEqual(foundation["digest"], _sha(high.read_bytes()))
        self.assertNotEqual(foundation["digest"], _sha(low.read_bytes()))
        published = by_name["docs-publish"]
        self.assertEqual(published["kind"], "skill")
        self.assertEqual(published["version"], "2026.12.16.1")
        self.assertEqual(published["tag"], "skills/docs-publish/v2026.12.16.1")
        self.assertEqual(published["artifact"], "releases/2026.12.16.1/docs-publish")
        self.assertEqual(published["digest"], _sha(skill.read_bytes()))
        self.assertEqual(_snapshot(self.root), before)
        self.assertEqual((preview / "keep.txt").read_text(encoding="utf-8"), "stay\n")

    def test_upper_bound_excludes_same_day_serial_ten(self):
        self.write("foundation-low/manifest.yaml", _manifest("core/foundation", "2026.12.16.2"))
        self.write("foundation-high/manifest.yaml", _manifest("core/foundation", "2026.12.16.10"))
        self.write(
            "engineering/manifest.yaml",
            _manifest(
                "core/engineering",
                "2026.12.16.1",
                {"core/foundation": ">=2026.12.16.1,<2026.12.16.10"},
            ),
        )
        before = _snapshot(self.root)
        release_plan = self.load_release_plan()
        plan = release_plan({"packages": {}}, {"roots": ["core/engineering"], "manifests": self.root})
        self.assertEqual(plan["combination"], ["core/foundation", "core/engineering"])
        versions = {item["name"]: item["version"] for item in plan["releases"]}
        self.assertEqual(versions["core/foundation"], "2026.12.16.2")
        self.assertNotIn("2026.12.16.10", versions.values())
        self.assertEqual(_snapshot(self.root), before)

    def test_conflict_chain_is_not_a_partial_plan(self):
        self.write(
            "a/manifest.yaml",
            _manifest("A", "2026.12.16.1", {"B": SPAN}),
        )
        self.write(
            "b/manifest.yaml",
            _manifest("B", "2026.12.16.1", {"A": SPAN}),
        )
        before = _snapshot(self.root)
        release_plan = self.load_release_plan()
        from packages import PackageResolveError

        with self.assertRaises(PackageResolveError) as caught:
            release_plan({"packages": {}}, {"roots": ["A"], "manifests": self.root})
        self.assertEqual(caught.exception.chain, "A/B/A")
        self.assertEqual(str(caught.exception), "A/B/A")
        self.assertEqual(_snapshot(self.root), before)

    def test_valid_lock_reuses_exact_version(self):
        low = self.write("foundation-low/manifest.yaml", _manifest("core/foundation", "2026.12.16.2"))
        self.write("foundation-high/manifest.yaml", _manifest("core/foundation", "2026.12.16.10"))
        digest = _sha(low.read_bytes())
        before = _snapshot(self.root)
        release_plan = self.load_release_plan()
        plan = release_plan(
            {
                "packages": {},
                "lock": [
                    {
                        "kind": "module",
                        "name": "core/foundation",
                        "version": "2026.12.16.2",
                        "digest": digest,
                    }
                ],
            },
            {"roots": ["core/foundation"], "manifests": self.root},
        )
        self.assertEqual(plan["combination"], ["core/foundation"])
        self.assertEqual(len(plan["releases"]), 1)
        chosen = plan["releases"][0]
        self.assertEqual(chosen["version"], "2026.12.16.2")
        self.assertEqual(chosen["digest"], digest)
        self.assertEqual(chosen["tag"], "modules/core/foundation/v2026.12.16.2")
        self.assertEqual(_snapshot(self.root), before)

    def test_digest_mismatch_raises_and_leaves_tree(self):
        self.write("alpha/manifest.yaml", _manifest("alpha", "2026.12.16.1"))
        preview = self.root / "preview"
        preview.mkdir()
        (preview / "keep.txt").write_bytes(b"preview-root\n")
        before = _snapshot(self.root)
        release_plan = self.load_release_plan()
        with self.assertRaises(ValueError) as caught:
            release_plan(
                {"packages": {}},
                {
                    "roots": ["alpha"],
                    "manifests": self.root,
                    "preview_root": str(preview),
                    "bytes": {"alpha": b"not-the-manifest"},
                },
            )
        self.assertTrue(str(caught.exception).startswith("摘要异常:"))
        self.assertIn("alpha", str(caught.exception))
        self.assertEqual(_snapshot(self.root), before)
        self.assertEqual((preview / "keep.txt").read_bytes(), b"preview-root\n")

    def test_unchanged_package_is_omitted_from_releases(self):
        foundation = self.write("foundation/manifest.yaml", _manifest("core/foundation", "2026.12.16.1"))
        engineering = self.write(
            "engineering/manifest.yaml",
            _manifest("core/engineering", "2026.12.16.3", {"core/foundation": SPAN}),
        )
        digest = _sha(foundation.read_bytes())
        before = _snapshot(self.root)
        release_plan = self.load_release_plan()
        plan = release_plan(
            {"packages": {"core/foundation": {"version": "2026.12.16.01", "digest": digest}}},
            {"roots": ["core/engineering"], "manifests": self.root},
        )
        self.assertEqual(plan["combination"], ["core/foundation", "core/engineering"])
        names = [item["name"] for item in plan["releases"]]
        self.assertEqual(names, ["core/engineering"])
        self.assertEqual(plan["releases"][0]["version"], "2026.12.16.3")
        self.assertEqual(plan["releases"][0]["digest"], _sha(engineering.read_bytes()))
        self.assertEqual(plan["releases"][0]["tag"], "modules/core/engineering/v2026.12.16.3")
        self.assertEqual(_snapshot(self.root), before)



if __name__ == "__main__":
    unittest.main()
