"""Document package tests: field/body preview, byte roundtrip, conflict guard."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[5]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.knowledge.instance.document import (  # noqa: E402
    BaselineConflict,
    apply_preview,
    inspect,
    preview_body,
    preview_fields,
    preview_section,
    snapshot,
    view,
)


ENTITY = (
    "---\n"
    "ontology:\n"
    "  version: 1\n"
    "  id: APP-1\n"
    "  type: Application\n"
    "  title: 旧标题\n"
    "  description: 描述\n"
    "  tags: [a, b]\n"
    "  timestamp: 2026-12-10T00:00:00+08:00\n"
    "  hierarchy: APP\n"
    "---\n"
    "# 旧标题\n\n"
    "## 详细说明\n\n"
    "正文旧\n"
)


class DocumentApiTests(unittest.TestCase):
    def test_public_write_check_rejects_new_model_before_io(self):
        from modules.knowledge.instance import document

        document.check_write(ENTITY.encode())
        with self.assertRaises(document.DocumentError):
            document.check_write(b"---\nontology:\n  model_version: definitions-1\n---\n")

    def _write(self, root: Path) -> Path:
        path = root / "APP-1.md"
        path.write_bytes(ENTITY.encode("utf-8"))
        return path

    def test_field_preview_keeps_body_bytes(self):
        preview = preview_fields(ENTITY, {"title": "新标题"})
        self.assertTrue(preview.changed)
        self.assertEqual(len(preview.fields), 1)
        self.assertEqual(preview.fields[0].before, "旧标题")
        updated = preview.updated.decode("utf-8")
        self.assertIn("title: \"新标题\"", updated)
        self.assertIn("正文旧", updated)
        self.assertNotIn("正文旧", preview.body[0].before if preview.body else "")

    def test_body_section_preview_is_local(self):
        preview = preview_section(ENTITY, "详细说明", "正文新\n")
        updated = preview.updated.decode("utf-8")
        self.assertIn("正文新", updated)
        self.assertIn("ontology:\n  version: 1", updated)
        self.assertTrue(preview.changed)

    def test_preview_body_range(self):
        raw = ENTITY.encode("utf-8")
        start = raw.find("正文旧".encode("utf-8"))
        preview = preview_body(ENTITY, start, start + len("正文旧".encode("utf-8")), "正文新")
        self.assertEqual(preview.updated.decode("utf-8"), ENTITY.replace("正文旧", "正文新"))

    def test_apply_writes_atomically_and_rejects_stale_baseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = self._write(root)
            preview = preview_fields(ENTITY, {"title": "新标题"})
            before = snapshot(root, path.name)[0]
            # Another writer changes the file first: baseline must conflict.
            path.write_text(ENTITY.replace("描述", "外部改动"), encoding="utf-8")
            with self.assertRaises(BaselineConflict):
                apply_preview(root, path.name, preview, before)
            # Unchanged baseline writes and round-trips all bytes.
            path.write_bytes(ENTITY.encode("utf-8"))
            state = snapshot(root, "APP-1.md")[0]
            out = apply_preview(root, "APP-1.md", preview, state)
            self.assertEqual(out.digest, __import__("hashlib").sha256(preview.updated).hexdigest())
            self.assertEqual(view(path.read_text(encoding="utf-8")).fields["title"], "新标题")

    def test_inspect_reports_missing_required_fields_without_writing(self):
        complete = inspect(ENTITY)
        self.assertTrue(complete["ok"])
        self.assertEqual(complete["missing"], [])
        broken = inspect("# 无身份\n")
        self.assertFalse(broken["ok"])
        self.assertTrue(broken["missing"] or broken["issues"])


if __name__ == "__main__":
    unittest.main()
