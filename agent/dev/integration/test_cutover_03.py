"""任务 3：资源与基础解析。夹具断言软链越界、换根副本和围栏区域。"""
from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "modules" / "core" / "foundation" / "src"
INDEXING_LOG = (
    Path(__file__).resolve().parents[2] / "modules" / "knowledge" / "indexing" / "scanning" / "__init__.py"
)
sys.path.insert(0, str(SRC))

from resources import ExportResolveError, body_regions, resolve_export  # noqa: E402


# 提取前用 indexing_log.body_regions 固化的围栏样本。返回结构保持 (regions, safe_append)。
FENCE_SAMPLES = (
    (
        "frontmatter_fence",
        b"---\ntitle: x\n---\n\n# Title\n\nbefore\n\n```python\ncode\n```\n\nafter\n",
        [(17, 35), (54, 61)],
        True,
    ),
    (
        "unclosed_fence",
        b"before\n```\ncode\n",
        [(0, 7)],
        False,
    ),
    (
        "plain_fence",
        b"before\n```\ncode\n```\nafter\n",
        [(0, 7), (20, 26)],
        True,
    ),
    (
        "list_fence",
        b"1. Example\n\n    ```html\n    <!-- sdx-indexing:indexing_finished_ms=90 -->\n    ```\n\n",
        [(0, 12), (82, 83)],
        True,
    ),
    (
        "indented_code",
        b"# Guide\n\n    code\n\nbody\n",
        [(0, 9), (18, 18), (19, 24)],
        True,
    ),
    (
        "blockquote_fence",
        b"> ```html\n> code\n> ```\n\nafter\n",
        [(0, 0), (23, 30)],
        True,
    ),
    (
        "tilde_fence",
        b"see\n~~~\nnot body\n~~~\ndone\n",
        [(0, 4), (21, 26)],
        True,
    ),
    (
        "inline_ticks_not_fence",
        b"use ```code``` here\n",
        [(0, 20)],
        True,
    ),
)


def _manifest(name: str, export_key: str, export_path: str, kind: str = "module") -> str:
    return (
        f"kind: {kind}\n"
        f"name: {name}\n"
        'schema: 2\ncontract: 1.0.0\nversion: "2026.1215.1"\n'
        f"distribution:\n  include: [{export_path}]\n"
        "exports:\n"
        f"  {export_key}: {export_path}\n"
    )


def _load_indexing_log():
    spec = importlib.util.spec_from_file_location("indexing_log_cutover_03", INDEXING_LOG)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Cutover03Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="cutover-03-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write_package(self, root: Path, directory: str, name: str, key: str, relative: str, body: str) -> Path:
        package = root / directory
        target = package / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8", newline="\n")
        manifest = package / "manifest.yaml"
        manifest.write_text(_manifest(name, key, relative), encoding="utf-8", newline="\n")
        return target

    def test_symlink_escaping_package_is_rejected(self):
        package = self.root / "modules" / "core" / "foundation"
        package.mkdir(parents=True)
        outside = self.root / "outside.txt"
        outside.write_text("secret\n", encoding="utf-8", newline="\n")
        (package / "manifest.yaml").write_text(
            _manifest("core/foundation", "body", "escaped.md"),
            encoding="utf-8",
            newline="\n",
        )
        cases = {
            "absolute": outside,
            "relative": Path("../outside-rel.txt"),
        }
        relative_outside = self.root / "modules" / "core" / "outside-rel.txt"
        relative_outside.write_text("secret-rel\n", encoding="utf-8", newline="\n")
        for label, target in cases.items():
            with self.subTest(label=label):
                link = package / "escaped.md"
                if link.is_symlink() or link.exists():
                    link.unlink()
                link.symlink_to(target)
                with self.assertRaises(ExportResolveError):
                    resolve_export(self.root, "core/foundation", "body")
        self.assertEqual(outside.read_text(encoding="utf-8"), "secret\n")
        self.assertEqual(relative_outside.read_text(encoding="utf-8"), "secret-rel\n")

    def test_modules_tree_symlink_is_rejected(self):
        src = self.root / "src"
        dst = self.root / "dst"
        exported = self.write_package(
            src,
            "modules/core/foundation",
            "core/foundation",
            "body",
            "notes/readme.md",
            "from-src\n",
        )
        dst.mkdir()
        (dst / "modules").symlink_to(src / "modules")
        resolved = None
        with self.assertRaises(ExportResolveError):
            resolved = resolve_export(dst, "core/foundation", "body")
        self.assertIsNone(resolved)
        self.assertTrue(exported.resolve().is_relative_to(src.resolve()))
        self.assertFalse(exported.resolve().is_relative_to(dst.resolve()))

    def test_corrupt_sibling_manifest_does_not_hide_valid_package(self):
        exported = self.write_package(
            self.root,
            "modules/core/foundation",
            "core/foundation",
            "body",
            "notes/readme.md",
            "ok\n",
        )
        broken = self.root / "modules" / "broken"
        broken.mkdir()
        (broken / "manifest.yaml").write_text("[\n", encoding="utf-8", newline="\n")
        resolved = resolve_export(self.root, "core/foundation", "body")
        self.assertEqual(resolved.resolve(), exported.resolve())
        self.assertEqual(resolved.read_text(encoding="utf-8"), "ok\n")

    def test_switching_roots_reads_only_the_new_copy(self):
        # 包不在固定的 modules/<name> 层，只能按清单 name 找到导出。
        nested = "modules/extra/nest/foundation"
        file_a = self.write_package(
            self.root / "copy-a", nested, "core/foundation", "body", "notes/readme.md", "from-a\n"
        )
        file_b = self.write_package(
            self.root / "copy-b", nested, "core/foundation", "body", "notes/readme.md", "from-b\n"
        )
        path_a = resolve_export(self.root / "copy-a", "core/foundation", "body")
        path_b = resolve_export(self.root / "copy-b", "core/foundation", "body")
        again_a = resolve_export(self.root / "copy-a", "core/foundation", "body")
        self.assertEqual(path_a.read_text(encoding="utf-8"), "from-a\n")
        self.assertEqual(path_b.read_text(encoding="utf-8"), "from-b\n")
        self.assertEqual(again_a.read_text(encoding="utf-8"), "from-a\n")
        self.assertEqual(path_a.resolve(), file_a.resolve())
        self.assertEqual(path_b.resolve(), file_b.resolve())
        self.assertTrue(path_b.resolve().is_relative_to((self.root / "copy-b").resolve()))
        self.assertFalse(path_b.resolve().is_relative_to((self.root / "copy-a").resolve()))

    def test_fence_samples_match_previous_body_regions(self):
        indexing = _load_indexing_log()
        for name, content, regions, safe in FENCE_SAMPLES:
            with self.subTest(name=name):
                self.assertEqual(body_regions(content), (regions, safe))
                self.assertEqual(indexing.body_regions(content), (regions, safe))
                self.assertIsInstance(regions, list)
                self.assertIsInstance(safe, bool)


if __name__ == "__main__":
    unittest.main()
