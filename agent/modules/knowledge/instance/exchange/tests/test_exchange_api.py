"""Exchange package tests: standard batch export/read/consistency."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[5]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.knowledge.instance.exchange import (  # noqa: E402
    BatchError,
    build_batch,
    entity_from_text,
    read_batch,
    validate_batch,
    write_batch,
)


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
    "## 关系\n\n"
    "- implements_to: SYS-1\n"
)


class ExchangeApiTests(unittest.TestCase):
    def test_entity_from_text_keeps_relations_and_fields(self):
        record = entity_from_text(ENTITY_TEXT, layer_scope="system")
        self.assertEqual(record.id, "APP-1")
        self.assertEqual(record.hierarchy, "APP")
        self.assertEqual(record.tags, ("application", "APP"))
        self.assertEqual(record.relations[0]["verb"], "implements_to")

    def test_batch_roundtrip_and_digest(self):
        record = entity_from_text(ENTITY_TEXT, layer_scope="system")
        batch = build_batch([record], coverage={"scope": ["system"]})
        self.assertEqual(validate_batch(batch), [])
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "batch"
            written = write_batch(batch, out)
            self.assertEqual(len(written), 4)
            loaded = read_batch(out)
            self.assertEqual(loaded.entities, batch.entities)
            self.assertEqual(loaded.batch_digest, batch.batch_digest)

    def test_batch_rejects_duplicate_ids_and_missing_coverage(self):
        record = entity_from_text(ENTITY_TEXT, layer_scope="system")
        batch = build_batch([record, record], coverage={"scope": ["system"]})
        problems = validate_batch(batch)
        self.assertTrue(any("duplicate entity id" in item for item in problems))
        batch2 = build_batch([record], coverage={})
        self.assertIn("manifest 缺少 coverage 声明", validate_batch(batch2))

    def test_read_batch_rejects_digest_mismatch(self):
        record = entity_from_text(ENTITY_TEXT, layer_scope="system")
        batch = build_batch([record], coverage={"scope": ["system"]})
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "batch"
            write_batch(batch, out)
            entities = out / "entities.jsonl"
            entities.write_text(entities.read_text(encoding="utf-8") + "", encoding="utf-8")
            manifest = out / "manifest.json"
            import json
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["batch_digest"] = "0" * 64
            manifest.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(BatchError):
                read_batch(out)


if __name__ == "__main__":
    unittest.main()
