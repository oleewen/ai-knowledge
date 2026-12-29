"""任务 2：清单发现与依赖解析。夹具断言安装顺序、循环链和冲突零写入。"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from modules.platform.distribution.resolution import PackageResolveError, dump_lock, replay
from release_support import CONTEXT, candidates, resolve, _manifest


def order_for(names, root):
    return [row["name"] for row in resolve(root, *names).lock["packages"]]


def _snapshot(root: Path) -> dict[str, object]:
    files: dict[str, object] = {}
    dirs: list[str] = []
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.is_symlink():
            files[rel] = ("symlink", Path(path).readlink().as_posix())
        elif path.is_dir():
            dirs.append(rel)
        elif path.is_file():
            files[rel] = path.read_bytes()
    return {"dirs": dirs, "files": files}


class Cutover02Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="cutover-02-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write_manifest(self, directory: str, body: str) -> Path:
        path = self.root / directory / "manifest.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8", newline="\n")
        return path

    def test_dependency_installs_dependency_first(self):
        self.write_manifest("a", _manifest("a", "2026.1215.1", {"b": "[1.0.0, 2.0.0)"}))
        self.write_manifest("b", _manifest("b", "2026.1215.1"))
        before = _snapshot(self.root)
        order = order_for(["a"], self.root)
        self.assertEqual(order, ["b", "a"])
        self.assertEqual(_snapshot(self.root), before)

    def test_mutual_dependency_reports_cycle_chain(self):
        self.write_manifest(
            "a",
            _manifest("a", "2026.1215.1", {"b": "[1.0.0, 2.0.0)"}),
        )
        self.write_manifest(
            "b",
            _manifest("b", "2026.1215.1", {"a": "[1.0.0, 2.0.0)"}),
        )
        with self.assertRaises(PackageResolveError) as caught:
            order_for(["a"], self.root)
        self.assertEqual(caught.exception.chain, "a -> b -> a")
        self.assertEqual(str(caught.exception), "a -> b -> a")

    def test_version_conflict_leaves_preview_tree_unchanged(self):
        self.write_manifest(
            "a",
            _manifest("a", "2026.1215.1", {"b": "[2.0.0, 3.0.0)"}),
        )
        self.write_manifest("b", _manifest("b", "2026.1215.1"))
        sentinel = self.root / "keep.txt"
        sentinel.write_text("preview-root\n", encoding="utf-8", newline="\n")
        before = _snapshot(self.root)
        with self.assertRaises(PackageResolveError) as caught:
            order_for(["a"], self.root)
        self.assertEqual(caught.exception.chain, "module:a -> module:b [2.0.0, 3.0.0)")
        self.assertEqual(_snapshot(self.root), before)
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "preview-root\n")
        self.assertFalse((self.root / "manifest.lock").exists())

    def test_range_intersection_excludes_upper_bound(self):
        # 2026.1215.10 按字符串会排在 .9 之前；按整数流水号更高，且右端点必须排除。
        self.write_manifest(
            "a",
            _manifest("a", "2026.1215.1", {"b": "[1.0.2, 1.0.10)"}),
        )
        self.write_manifest("b", _manifest("b", "2026.1215.9", contract="1.0.9"))
        self.write_manifest("B-high", _manifest("b", "2026.1215.10", {"d": "[1.0.0, 2.0.0)"}, contract="1.0.10"))
        self.write_manifest("d", _manifest("d", "2026.1215.1"))
        order = order_for(["a"], self.root)
        self.assertEqual(order, ["b", "a"])

    def test_numeric_order_prefers_later_month_over_string_order(self):
        # 跨月选择较新的 12 月版本。
        self.write_manifest("a", _manifest("a", "2026.1215.1", {"b": "[1.0.0, 2.0.0)"}))
        self.write_manifest("B-feb", _manifest("b", "2026.0215.1"))
        self.write_manifest(
            "B-dec",
            _manifest("b", "2026.1202.1", {"d": "[1.0.0, 2.0.0)"}),
        )
        self.write_manifest("d", _manifest("d", "2026.1202.1"))
        order = order_for(["a"], self.root)
        self.assertEqual(order, ["d", "b", "a"])

    def test_constraint_intersection_picks_single_version(self):
        self.write_manifest(
            "a",
            _manifest("a", "2026.1215.1", {"b": "[1.0.0, 1.0.20)"}),
        )
        self.write_manifest(
            "c",
            _manifest("c", "2026.1215.1", {"b": "[1.0.15, 1.0.16)"}),
        )
        self.write_manifest(
            "B-high",
            _manifest("b", "2026.1218.1", {"d": "[1.0.0, 2.0.0)"}, contract="1.0.18"),
        )
        self.write_manifest("B-mid", _manifest("b", "2026.1215.2", contract="1.0.15"))
        self.write_manifest("B-low", _manifest("b", "2026.1210.1", contract="1.0.10"))
        self.write_manifest("d", _manifest("d", "2026.1215.1"))
        order = order_for(["a", "c"], self.root)
        self.assertEqual(order, ["b", "a", "c"])

    def locked_selection(self):
        self.write_manifest("b-low", _manifest("b", "2026.1215.2", contract="1.0.15"))
        self.write_manifest("a", _manifest("a", "2026.1215.1", {"b": "[1.0.0, 2.0.0)"}))
        lock = resolve(self.root, "a").lock
        self.write_manifest("b-high", _manifest("b", "2026.1215.10", {"d": "[1.0.0, 2.0.0)"}, contract="1.0.10"))
        self.write_manifest("d", _manifest("d", "2026.1215.1"))
        return lock

    def test_valid_lock_is_reused_instead_of_newest(self):
        path = self.root / "manifest.lock"
        path.write_bytes(dump_lock(self.locked_selection()))
        before = _snapshot(self.root)
        lock = replay(path.read_bytes(), candidates(self.root), **CONTEXT)
        self.assertEqual([r["name"] for r in lock["packages"]], ["b", "a"])
        self.assertEqual(lock["packages"][0]["version"], "2026.1215.2")
        self.assertEqual(_snapshot(self.root), before)

    def test_digest_mismatch_stops_until_explicit_resolve(self):
        lock = self.locked_selection()
        lock["packages"][0]["artifact_sha256"] = "0" * 64
        before = _snapshot(self.root)
        with self.assertRaisesRegex(ValueError, "missing or changed release.*'b'"):
            replay(json.dumps(lock), candidates(self.root), **CONTEXT)
        self.assertEqual(order_for(["a"], self.root), ["d", "b", "a"])
        self.assertEqual(_snapshot(self.root), before)

    def test_diamond_shared_dependency_orders_each_package_once(self):
        span = "[1.0.0, 2.0.0)"
        self.write_manifest("a", _manifest("a", "2026.1215.1", {"b": span, "c": span}))
        self.write_manifest("b", _manifest("b", "2026.1215.1", {"d": span}))
        self.write_manifest("c", _manifest("c", "2026.1215.1", {"d": span}))
        self.write_manifest("d", _manifest("d", "2026.1215.1"))
        order = order_for(["a"], self.root)
        self.assertEqual(order, ["d", "b", "c", "a"])
        self.assertEqual(len(order), len(set(order)))

    def test_shared_dependency_conflict_names_package_and_keeps_preview(self):
        span = "[1.0.0, 2.0.0)"
        self.write_manifest("a", _manifest("a", "2026.1215.1", {"b": span, "c": span}))
        self.write_manifest("b", _manifest("b", "2026.1215.1", {"d": "[1.0.0, 1.0.16)"}))
        self.write_manifest("c", _manifest("c", "2026.1215.1", {"d": "[2.0.0, 3.0.0)"}))
        self.write_manifest("d", _manifest("d", "2026.1215.1"))
        sentinel = self.root / "keep.txt"
        sentinel.write_text("preview-root\n", encoding="utf-8", newline="\n")
        before = _snapshot(self.root)
        with self.assertRaises(PackageResolveError) as caught:
            order_for(["a"], self.root)
        self.assertEqual(caught.exception.chain,
                         "module:a -> module:b -> module:d [1.0.0, 1.0.16) / "
                         "module:a -> module:c -> module:d [2.0.0, 3.0.0)")
        self.assertEqual(_snapshot(self.root), before)
        self.assertFalse((self.root / "manifest.lock").exists())

    def test_invalid_kind_rejected_at_load(self):
        self.write_manifest("a", _manifest("a", "2026.1215.1"))
        self.write_manifest("Z", _manifest("Z", "2026.1215.1", kind="bundle"))
        with self.assertRaises(ValueError) as caught:
            order_for(["a"], self.root)
        message = str(caught.exception)
        self.assertTrue(message.startswith("invalid identity:"))
        self.assertIn("bundle", message)
        self.assertNotIn("/", message)

    def test_duplicate_identity_rejected_at_load(self):
        self.write_manifest("A-one", _manifest("a", "2026.1215.1"))
        self.write_manifest("A-two", _manifest("a", "2026.1215.1"))
        with self.assertRaises(ValueError) as caught:
            order_for(["a"], self.root)
        message = str(caught.exception)
        self.assertTrue(message.startswith("duplicate release:"))
        self.assertIn("a", message)
        self.assertEqual(message, "duplicate release: ('module', 'a')")
        self.assertNotEqual(message, "A/A")
        self.assertFalse(message.startswith("A/"))


if __name__ == "__main__":
    unittest.main()
