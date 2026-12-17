"""任务 9：校验编排。

领域检查器由外层注入。必要检查器缺失为 incomplete，结构通过不能改写关系失败。
历史证据命令保持 SKIP。夹具使用临时目录。
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


AGENT = Path(__file__).resolve().parents[2]
RUNNER = AGENT / "modules" / "platform" / "validation" / "src" / "runner.py"
CORE = AGENT / "dev" / "tooling" / "tools" / "knowledge_validation" / "core.py"
FEDERATION = AGENT / "dev" / "tooling" / "tools" / "knowledge_validation" / "federation.py"
EVIDENCE = AGENT / "dev" / "tooling" / "tools" / "knowledge-evidence.py"
SKIP = {"status": "SKIP", "evidence": "不登记证据，也不写操作记录"}
ACTIONS = ("check", "create", "update", "refresh", "resume")
MANIFEST = """kind: module
name: platform/validation
version: "2026.12.16.1"
exports:
  run_checks: src/runner.py
validators: [structure, relations]
distribution:
  include:
    - src/
"""


def _load_run_checks():
    if not RUNNER.is_file():
        raise AssertionError(f"缺少编排模块: {RUNNER}")
    spec = importlib.util.spec_from_file_location("platform_validation_runner_cutover_09", RUNNER)
    if spec is None or spec.loader is None:
        raise AssertionError(f"无法装载编排模块: {RUNNER}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    run_checks = getattr(module, "run_checks", None)
    if not callable(run_checks):
        raise AssertionError("runner 未提供 run_checks")
    return run_checks


def _item(check: str, status: str, location: str = "fixture", reason: str = "fixture") -> dict:
    return {"check": check, "status": status, "location": location, "reason": reason}


class Cutover09Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="cutover-09-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "manifest.yaml").write_text(MANIFEST, encoding="utf-8", newline="\n")

    def test_missing_required_checker_is_incomplete(self):
        """必要检查器没有注入实现时返回 incomplete，且不能被当成通过。"""
        run_checks = _load_run_checks()
        result = run_checks(
            {"required": ["structure", "relations"], "root": self.root},
            {"structure": lambda: _item("structure", "pass", "doc.md", "结构通过")},
        )
        self.assertIsInstance(result, list)
        relations = [item for item in result if item.get("check") == "relations"]
        self.assertEqual(len(relations), 1)
        self.assertEqual(set(relations[0]), {"check", "status", "location", "reason"})
        self.assertEqual(relations[0]["status"], "incomplete")
        self.assertNotEqual(relations[0]["status"], "pass")
        self.assertTrue(all(item["status"] != "pass" for item in relations))

    def test_structure_pass_does_not_hide_relation_failure(self):
        """结构 pass 与关系 fail 同时出现时，关系项保持 fail。"""
        run_checks = _load_run_checks()
        result = run_checks(
            {"required": ["structure", "relations"], "root": self.root},
            {
                "structure": lambda: _item("structure", "pass", "doc.md", "结构通过"),
                "relations": lambda: _item("relations", "fail", "doc.md", "关系失败"),
            },
        )
        relation = next(item for item in result if item["check"] == "relations")
        structure = next(item for item in result if item["check"] == "structure")
        self.assertEqual(set(relation), {"check", "status", "location", "reason"})
        self.assertEqual(relation["status"], "fail")
        self.assertEqual(relation["reason"], "关系失败")
        self.assertEqual(structure["status"], "pass")
        self.assertIn(relation, result)

    def test_fail_takes_priority_over_incomplete(self):
        """同一批结果里已有 fail 时，不把失败项改成 incomplete，也不丢掉失败项。"""
        run_checks = _load_run_checks()
        result = run_checks(
            {"required": ["structure", "relations", "coverage"], "root": self.root},
            {
                "structure": lambda: _item("structure", "pass", "doc.md", "结构通过"),
                "relations": lambda: _item("relations", "fail", "link.md", "关系失败"),
            },
        )
        by_check = {item["check"]: item for item in result}
        self.assertEqual(by_check["relations"]["status"], "fail")
        self.assertEqual(by_check["coverage"]["status"], "incomplete")
        self.assertEqual(by_check["structure"]["status"], "pass")
        self.assertLess(
            [item["status"] for item in result].index("fail"),
            [item["status"] for item in result].index("incomplete"),
        )

    def test_evidence_commands_stay_skip(self):
        """check、create、update、refresh、resume 仍只打印 SKIP 并返回 0。"""
        self.assertTrue(EVIDENCE.is_file(), EVIDENCE)
        doc = self.root / "doc"
        doc.mkdir()
        for action in ACTIONS:
            result = subprocess.run(
                [sys.executable, "-B", str(EVIDENCE), action, "--doc", str(doc)],
                text=True,
                capture_output=True,
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), SKIP)
            self.assertFalse(list(doc.rglob("*")))

    def test_core_and_federation_do_not_import_each_other_or_the_cli(self):
        """核心不导入链接 CLI，联邦不导入核心，双方互不导入。"""
        core_text = CORE.read_text(encoding="utf-8")
        federation_text = FEDERATION.read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"(?m)^\s*(?:from|import)\s+validate_link_reachable\b", core_text))
        self.assertNotRegex(core_text, r"(?m)^(?:from|import)[^\n]*\bfederation\b")
        self.assertNotRegex(federation_text, r"(?m)^(?:from|import)[^\n]*\bcore\b")
        self.assertIsNone(re.search(r"\.parents\[\d+\]", core_text))
        runner_text = RUNNER.read_text(encoding="utf-8")
        self.assertNotIn("validate_link_reachable", runner_text)
        self.assertNotIn("knowledge_validation", runner_text)
        self.assertNotRegex(runner_text, r"(?m)^(?:from|import)\s+(?:agent|scripts|modules)\b")

    def test_scripts_only_tree_imports_core_without_modules(self):
        """只复制 scripts/tools/knowledge_validation 时，核心仍能导入。"""
        tools = self.root / "agent" / "scripts" / "tools"
        package = tools / "knowledge_validation"
        shutil.copytree(
            CORE.parent,
            package,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        # 无 modules 时 document.py 走 v1 fixture 回退路径
        schema = self.root / "agent" / "dev" / "migrations" / "ontology-v1" / "fixtures"
        schema.mkdir(parents=True)
        shutil.copy2(AGENT / "modules" / "knowledge" / "ontology" / "model" / "schemas" / "schema.json", schema / "schema.json")
        self.assertFalse((self.root / "agent" / "modules").exists())
        self.assertFalse((tools / "validate_link_reachable.py").exists())
        inserted = str(tools)
        sys.path.insert(0, inserted)
        removed = []
        try:
            for name in list(sys.modules):
                if name == "knowledge_validation" or name.startswith("knowledge_validation."):
                    removed.append((name, sys.modules.pop(name)))
            module = importlib.import_module("knowledge_validation.core")
            self.assertTrue(callable(module.validate))
            self.assertNotIn("validate_link_reachable", Path(module.__file__).read_text(encoding="utf-8"))
        finally:
            if sys.path and sys.path[0] == inserted:
                sys.path.pop(0)
            for name, previous in removed:
                sys.modules[name] = previous
            for name in list(sys.modules):
                if name == "knowledge_validation" or name.startswith("knowledge_validation."):
                    if name not in {item[0] for item in removed}:
                        sys.modules.pop(name, None)


if __name__ == "__main__":
    unittest.main()
