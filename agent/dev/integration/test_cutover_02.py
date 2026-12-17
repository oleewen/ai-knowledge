"""任务 2：清单发现与依赖解析。夹具断言安装顺序、循环链和冲突零写入。"""
from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "modules" / "platform" / "distribution" / "src"
sys.path.insert(0, str(SRC))

from packages import PackageResolveError, resolve_packages  # noqa: E402


def _manifest(name: str, version: str, dependencies: dict[str, str] | None = None, kind: str = "module") -> str:
    lines = [
        f"kind: {kind}",
        f"name: {name}",
        f'version: "{version}"',
        "dependencies:",
    ]
    if dependencies:
        for dep, constraint in dependencies.items():
            lines.append(f'  {dep}: "{constraint}"')
    text = "\n".join(lines) + "\n"
    return text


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
        self.write_manifest("A", _manifest("A", "2026.12.15.1", {"B": ">=2026.12.01.1,<2027.01.01.1"}))
        self.write_manifest("B", _manifest("B", "2026.12.15.1"))
        before = _snapshot(self.root)
        order = resolve_packages(["A"], self.root)
        self.assertEqual(order, ["B", "A"])
        self.assertEqual(_snapshot(self.root), before)

    def test_mutual_dependency_reports_cycle_chain(self):
        self.write_manifest(
            "A",
            _manifest("A", "2026.12.15.1", {"B": ">=2026.12.01.1,<2027.01.01.1"}),
        )
        self.write_manifest(
            "B",
            _manifest("B", "2026.12.15.1", {"A": ">=2026.12.01.1,<2027.01.01.1"}),
        )
        with self.assertRaises(PackageResolveError) as caught:
            resolve_packages(["A"], self.root)
        self.assertEqual(caught.exception.chain, "A/B/A")
        self.assertEqual(str(caught.exception), "A/B/A")

    def test_version_conflict_leaves_preview_tree_unchanged(self):
        self.write_manifest(
            "A",
            _manifest("A", "2026.12.15.1", {"B": ">=2026.12.20.1,<2026.12.21.1"}),
        )
        self.write_manifest("B", _manifest("B", "2026.12.15.1"))
        sentinel = self.root / "keep.txt"
        sentinel.write_text("preview-root\n", encoding="utf-8", newline="\n")
        before = _snapshot(self.root)
        with self.assertRaises(PackageResolveError) as caught:
            resolve_packages(["A"], self.root)
        self.assertEqual(caught.exception.chain, "A/B")
        self.assertEqual(_snapshot(self.root), before)
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "preview-root\n")
        self.assertFalse((self.root / "manifest.lock").exists())

    def test_range_intersection_excludes_upper_bound(self):
        # 2026.12.15.10 按字符串会排在 .9 之前；按整数流水号更高，且右端点必须排除。
        self.write_manifest(
            "A",
            _manifest("A", "2026.12.15.1", {"B": ">=2026.12.15.2,<2026.12.15.10"}),
        )
        self.write_manifest("B", _manifest("B", "2026.12.15.9"))
        self.write_manifest("B-high", _manifest("B", "2026.12.15.10", {"D": ">=2026.01.01.1,<2027.01.01.1"}))
        self.write_manifest("D", _manifest("D", "2026.12.15.1"))
        order = resolve_packages(["A"], self.root)
        self.assertEqual(order, ["B", "A"])

    def test_numeric_order_prefers_later_month_over_string_order(self):
        # 字符串序把 2026.12.2.1 排在 2026.2.15.1 之前；整数比较应选 12 月。
        self.write_manifest("A", _manifest("A", "2026.12.15.1", {"B": ">=2026.1.1.1,<2027.1.1.1"}))
        self.write_manifest("B-feb", _manifest("B", "2026.2.15.1"))
        self.write_manifest(
            "B-dec",
            _manifest("B", "2026.12.2.1", {"D": ">=2026.1.1.1,<2027.1.1.1"}),
        )
        self.write_manifest("D", _manifest("D", "2026.12.2.1"))
        order = resolve_packages(["A"], self.root)
        self.assertEqual(order, ["D", "B", "A"])

    def test_constraint_intersection_picks_single_version(self):
        self.write_manifest(
            "A",
            _manifest("A", "2026.12.15.1", {"B": ">=2026.12.01.1,<2026.12.20.1"}),
        )
        self.write_manifest(
            "C",
            _manifest("C", "2026.12.15.1", {"B": ">=2026.12.15.1,<2026.12.16.1"}),
        )
        self.write_manifest(
            "B-high",
            _manifest("B", "2026.12.18.1", {"D": ">=2026.01.01.1,<2027.01.01.1"}),
        )
        self.write_manifest("B-mid", _manifest("B", "2026.12.15.2"))
        self.write_manifest("B-low", _manifest("B", "2026.12.10.1"))
        self.write_manifest("D", _manifest("D", "2026.12.15.1"))
        order = resolve_packages(["A", "C"], self.root)
        self.assertEqual(order, ["B", "A", "C"])

    def test_valid_lock_is_reused_instead_of_newest(self):
        b_low = self.write_manifest("B-low", _manifest("B", "2026.12.15.2"))
        self.write_manifest(
            "B-high",
            _manifest("B", "2026.12.15.10", {"D": ">=2026.01.01.1,<2027.01.01.1"}),
        )
        a_path = self.write_manifest(
            "A",
            _manifest("A", "2026.12.15.1", {"B": ">=2026.12.15.1,<2026.12.16.1"}),
        )
        self.write_manifest("D", _manifest("D", "2026.12.15.1"))
        digest_a = hashlib.sha256(a_path.read_bytes()).hexdigest()
        digest_b = hashlib.sha256(b_low.read_bytes()).hexdigest()
        lock = "\n".join(
            [
                "packages:",
                "  - kind: module",
                "    name: A",
                '    version: "2026.12.15.1"',
                f'    digest: "{digest_a}"',
                "  - kind: module",
                "    name: B",
                '    version: "2026.12.15.2"',
                f'    digest: "{digest_b}"',
                "",
            ]
        )
        (self.root / "manifest.lock").write_text(lock, encoding="utf-8", newline="\n")
        before = _snapshot(self.root)
        order = resolve_packages(["A"], self.root)
        self.assertEqual(order, ["B", "A"])
        self.assertEqual(_snapshot(self.root), before)

    def test_digest_mismatch_ignores_lock_and_picks_newest(self):
        self.write_manifest("B-low", _manifest("B", "2026.12.15.2"))
        self.write_manifest(
            "B-high",
            _manifest("B", "2026.12.15.10", {"D": ">=2026.01.01.1,<2027.01.01.1"}),
        )
        a_path = self.write_manifest(
            "A",
            _manifest("A", "2026.12.15.1", {"B": ">=2026.12.15.1,<2026.12.16.1"}),
        )
        self.write_manifest("D", _manifest("D", "2026.12.15.1"))
        digest_a = hashlib.sha256(a_path.read_bytes()).hexdigest()
        lock = "\n".join(
            [
                "packages:",
                "  - kind: module",
                "    name: A",
                '    version: "2026.12.15.1"',
                f'    digest: "{digest_a}"',
                "  - kind: module",
                "    name: B",
                '    version: "2026.12.15.2"',
                '    digest: "0000000000000000000000000000000000000000000000000000000000000000"',
                "",
            ]
        )
        (self.root / "manifest.lock").write_text(lock, encoding="utf-8", newline="\n")
        order = resolve_packages(["A"], self.root)
        self.assertEqual(order, ["D", "B", "A"])

    def test_diamond_shared_dependency_orders_each_package_once(self):
        span = ">=2026.12.01.1,<2027.01.01.1"
        self.write_manifest("A", _manifest("A", "2026.12.15.1", {"B": span, "C": span}))
        self.write_manifest("B", _manifest("B", "2026.12.15.1", {"D": span}))
        self.write_manifest("C", _manifest("C", "2026.12.15.1", {"D": span}))
        self.write_manifest("D", _manifest("D", "2026.12.15.1"))
        order = resolve_packages(["A"], self.root)
        self.assertEqual(order, ["D", "B", "C", "A"])
        self.assertEqual(len(order), len(set(order)))

    def test_shared_dependency_conflict_names_package_and_keeps_preview(self):
        span = ">=2026.12.01.1,<2027.01.01.1"
        self.write_manifest("A", _manifest("A", "2026.12.15.1", {"B": span, "C": span}))
        self.write_manifest("B", _manifest("B", "2026.12.15.1", {"D": ">=2026.12.01.1,<2026.12.16.1"}))
        self.write_manifest("C", _manifest("C", "2026.12.15.1", {"D": ">=2026.12.20.1,<2026.12.21.1"}))
        self.write_manifest("D", _manifest("D", "2026.12.15.1"))
        sentinel = self.root / "keep.txt"
        sentinel.write_text("preview-root\n", encoding="utf-8", newline="\n")
        before = _snapshot(self.root)
        with self.assertRaises(PackageResolveError) as caught:
            resolve_packages(["A"], self.root)
        parts = caught.exception.chain.split("/")
        self.assertIn("D", parts)
        self.assertEqual(len(parts), len(set(parts)))
        self.assertNotEqual(caught.exception.chain, "A")
        self.assertEqual(_snapshot(self.root), before)
        self.assertFalse((self.root / "manifest.lock").exists())

    def test_invalid_kind_rejected_at_load(self):
        self.write_manifest("A", _manifest("A", "2026.12.15.1"))
        self.write_manifest("Z", _manifest("Z", "2026.12.15.1", kind="bundle"))
        with self.assertRaises(ValueError) as caught:
            resolve_packages(["A"], self.root)
        message = str(caught.exception)
        self.assertTrue(message.startswith("非法种类:"))
        self.assertIn("bundle", message)
        self.assertNotIn("/", message)

    def test_duplicate_identity_rejected_at_load(self):
        self.write_manifest("A-one", _manifest("A", "2026.12.15.1"))
        self.write_manifest("A-two", _manifest("A", "2026.12.15.1"))
        with self.assertRaises(ValueError) as caught:
            resolve_packages(["A"], self.root)
        message = str(caught.exception)
        self.assertTrue(message.startswith("重复身份:"))
        self.assertIn("A", message)
        self.assertIn("2026.12.15.1", message)
        self.assertNotEqual(message, "A/A")
        self.assertFalse(message.startswith("A/"))


if __name__ == "__main__":
    unittest.main()
