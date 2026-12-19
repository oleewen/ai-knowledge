"""Instance CLI tests: identity, check/preview, export, validate, exit codes."""
from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[5]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.knowledge.instance import cli  # noqa: E402

ENTITY_TEXT = (
    "---\n"
    "ontology:\n"
    "  version: 1\n"
    "  id: APP-1\n"
    "  type: Application\n"
    "  title: 应用\n"
    "  description: 描述\n"
    "  tags: [application, APP]\n"
    "  timestamp: 2026-12-10T00:00:00+08:00\n"
    "  hierarchy: APP\n"
    "---\n"
    "# 应用\n\n"
    "## 详细说明\n\n"
    "正文旧\n"
)


def run(argv):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(argv)
    return code, out.getvalue()


class InstanceCliTests(unittest.TestCase):
    def test_identity_ok_and_unverified(self):
        code, out = run(["identity", "MS-order", "--host", "APP-a", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["id"], "APP-a/MS-order")
        code, out = run(["identity", "MS-order", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["status"], "UNVERIFIED")

    def test_check_preview_and_apply(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "APP-1.md"
            path.write_text(ENTITY_TEXT, encoding="utf-8")
            code, out = run(["check", str(path), "--json"])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out)["status"], "PASS")
            before = path.read_bytes()
            code, out = run(["preview", str(path), "--field", 'title="新标题"', "--json"])
            self.assertEqual(code, 0)
            self.assertEqual(path.read_bytes(), before)  # preview writes nothing
            self.assertTrue(json.loads(out)["changed"])
            code, out = run(["preview", str(path), "--section", "详细说明", "--body", "正文新\n", "--json"])
            self.assertEqual(code, 0)
            self.assertEqual(path.read_bytes(), before)
            code, out = run(["apply", str(path), "--field", 'title="新标题"', "--json"])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out)["status"], "PASS")
            self.assertIn("新标题", path.read_text(encoding="utf-8"))

    def test_export_and_validate_batch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            entity = root / "APP-1.md"
            entity.write_text(ENTITY_TEXT, encoding="utf-8")
            out_dir = root / "batch"
            code, out = run(["export", str(out_dir), "--entity", str(entity), "--json"])
            self.assertEqual(code, 0)
            payload = json.loads(out)
            self.assertEqual(payload["entities"], 1)
            for name in ("manifest.json", "models.json", "entities.jsonl", "sources.jsonl"):
                self.assertTrue((out_dir / name).is_file(), name)
            code, out = run(["validate", str(out_dir), "--json"])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out)["status"], "PASS")

    def test_missing_file_is_rejected(self):
        code, out = run(["check", "/no/such/file.md", "--json"])
        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertEqual(json.loads(out)["status"], "UNSUPPORTED")


if __name__ == "__main__":
    unittest.main()
