"""任务 7：生产与导航。夹具断言来源分类、实体块幂等和重复标记。"""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

AGENT = Path(__file__).resolve().parents[2]
SOURCE = AGENT / "modules" / "knowledge" / "authoring" / "src" / "source.py"
BLOCKS = AGENT / "modules" / "knowledge" / "indexing" / "src" / "blocks.py"

ANCHOR = "<!-- sdx-indexing:indexing_finished_ms=1700000000000 -->"
ENTITY_BEGIN = "<!-- docs-build:entity-index:begin -->"
ENTITY_END = "<!-- docs-build:entity-index:end -->"
FENCE = (
    "```markdown\n"
    f"{ENTITY_BEGIN}\n"
    "fenced example\n"
    f"{ENTITY_END}\n"
    "```\n"
)
OLD_BLOCK = f"{ENTITY_BEGIN}\nold\n{ENTITY_END}\n"
NEW_BLOCK = (
    f"{ENTITY_BEGIN}\n"
    "| id | 名称 |\n"
    "| --- | --- |\n"
    "| [API-1](knowledge/application/API-1.md) | 示例 |\n"
    f"{ENTITY_END}\n"
)
UNMANAGED = "### 3.3 维护边界\n\nKEEP\n"
GUIDE = (
    "# Guide\n\n"
    "## 三、知识视角\n\n"
    "### 3.1 视角入口\n\n"
    "### 3.2 实体导航\n\n"
    f"{FENCE}\n"
    f"{OLD_BLOCK}\n"
    f"{UNMANAGED}\n"
    f"{ANCHOR}\n"
    "## 四、领域架构\n\nTAIL\n"
)


def _load(path: Path, name: str):
    if not path.is_file():
        raise ModuleNotFoundError(path)
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ModuleNotFoundError(path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Cutover07Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="cutover-07-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = _load(SOURCE, "authoring_source_07")
        self.blocks = _load(BLOCKS, "indexing_blocks_07")

    def test_only_candidate_missing_entity_is_blocked(self):
        """只有候选且缺实体时 blocked；已归档与已有实体的候选不是阻断。"""
        missing = {"status": "candidate"}
        blank = {"status": "candidate", "entity": None}
        ready = {"status": "candidate", "entity": {"id": "API-1"}}
        archived = {"status": "archived", "entity": {"id": "API-1"}}
        archived_without_entity = {"status": "archived"}

        self.assertEqual(self.source.classify_source(missing), "blocked")
        self.assertEqual(self.source.classify_source(blank), "blocked")
        self.assertIn("entity", missing.get("gaps", []))
        self.assertIn("entity", blank.get("gaps", []))
        self.assertEqual(self.source.classify_source(ready), "candidate")
        self.assertNotIn("gaps", ready)
        self.assertEqual(self.source.classify_source(archived), "archived")
        self.assertEqual(self.source.classify_source(archived_without_entity), "archived")
        self.assertNotEqual(self.source.classify_source(archived_without_entity), "blocked")
        for record in (missing, blank, ready, archived, archived_without_entity):
            state = self.source.classify_source(record)
            self.assertIsInstance(state, str)
            self.assertIn(state, {"candidate", "archived", "blocked"})

    def test_same_entity_block_written_twice_matches(self):
        """同一实体块写两次结果相同，围栏、锚点和非受管正文保持。"""
        guide = self.root / "INDEX-GUIDE.md"
        guide.write_text(GUIDE, encoding="utf-8", newline="\n")
        original = guide.read_text(encoding="utf-8")
        payload = NEW_BLOCK
        once = self.blocks.update_block(original, payload)
        twice = self.blocks.update_block(once, payload)
        self.assertEqual(once, twice)
        self.assertIn("API-1", once)
        self.assertNotIn("\nold\n", once)
        self.assertIn(FENCE, once)
        self.assertIn(UNMANAGED, once)
        self.assertIn("TAIL", once)
        self.assertEqual(once.count(ANCHOR), 1)
        self.assertEqual(guide.read_bytes(), original.encode("utf-8"))

    def test_duplicate_markers_raise_and_anchor_bytes_stay(self):
        """重复标记报错，且不改写锚点字节，也不就地改坏输入。"""
        duplicated = GUIDE.replace(OLD_BLOCK, OLD_BLOCK + "\n" + OLD_BLOCK, 1)
        self.assertEqual(duplicated.count(ENTITY_BEGIN), 3)
        raw = bytearray(duplicated.encode("utf-8"))
        before = bytes(raw)
        anchor = ANCHOR.encode("utf-8")
        self.assertIn(anchor, before)
        with self.assertRaises(ValueError):
            self.blocks.update_block(raw, NEW_BLOCK)
        self.assertEqual(bytes(raw), before)
        self.assertIn(anchor, bytes(raw))


if __name__ == "__main__":
    unittest.main()
