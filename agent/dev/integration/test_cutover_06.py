"""任务 6：联邦写入。预览后的外部编辑必须拒绝；部分失败要列出三组。"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from support import bash5 as _shared_bash5, python as _shared_python

AGENT = Path(__file__).resolve().parents[2]
MODULE = AGENT / "modules" / "knowledge" / "federation" / "src" / "operations.py"
WRAPPER = AGENT / "dev" / "tooling" / "tools" / "federation_write" / "operations.py"
LINK = AGENT / "dev" / "tooling" / "tools" / "federation-link" / "docs-link.sh"
TOOLS = AGENT / "dev" / "tooling" / "tools"
# Federation may consume Instance only through its public packages
# (``modules.knowledge.instance.identity`` / ``...document``); private ``src``
# imports and legacy flat ``identity`` imports stay forbidden.
INSTANCE_PRIVATE_IMPORT = re.compile(
    r"knowledge[/.]instance[/.]src\b|^from\s+identity\s+import|^import\s+identity\b",
    re.M,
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


def _bash() -> str:
    return _shared_bash5()

def _origin(root: Path) -> Path:
    path = (root / "origin").resolve()
    path.mkdir()
    return path


def _change(origin: Path, steps: list[dict]) -> dict:
    return {
        "origin": str(origin),
        "roots": [str(origin)],
        "action": "link",
        "steps": steps,
    }


class Cutover06Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="cutover-06-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_external_edit_after_preview_is_rejected_and_kept(self):
        """预览后改目标字节，执行必须停下，外部字节保持不变。"""
        ops = _load(MODULE, "federation_ops_external_06")
        origin = _origin(self.root)
        target = origin / "knowledge-links.yaml"
        target.write_text("baseline\n", encoding="utf-8")
        baseline = target.read_bytes()
        prepared = ops.prepare(
            _change(origin, [{"path": str(target), "kind": "file", "text": "planned\n"}]),
            {},
        )
        self.assertEqual(
            prepared["fingerprint"][str(target.resolve())]["sha256"],
            hashlib.sha256(baseline).hexdigest(),
        )
        self.assertEqual(len(prepared["plan_hash"]), 64)
        target.write_text("external\n", encoding="utf-8")
        kept = target.read_bytes()
        with self.assertRaises(ValueError):
            ops.apply(prepared["plan"], prepared["fingerprint"])
        self.assertEqual(target.read_bytes(), kept)
        self.assertFalse((origin / "governance" / "operations").exists())

    def test_second_step_failure_lists_three_groups_and_recovery_basis(self):
        """第二项写失败时返回已写、失败、未写，并带上准备阶段的计划指纹。"""
        ops = _load(MODULE, "federation_ops_partial_06")
        origin = _origin(self.root)
        paths = [origin / name for name in ("one.yaml", "two.yaml", "three.yaml")]
        prepared = ops.prepare(
            _change(
                origin,
                [{"path": str(path), "kind": "file", "text": f"{path.name}\n"} for path in paths],
            ),
            {},
        )
        basis = prepared["plan_hash"]
        prepared["plan"]["steps"][1]["text"] = "tampered\n"
        results = ops.apply(prepared["plan"], prepared["fingerprint"])
        self.assertEqual(
            [item["status"] for item in results],
            ["written", "failed", "not-written"],
        )
        self.assertEqual(paths[0].read_text(encoding="utf-8"), "one.yaml\n")
        self.assertFalse(paths[1].exists())
        self.assertFalse(paths[2].exists())
        self.assertEqual(results[1]["recovery"]["basis"], basis)
        self.assertEqual(results[0]["before"], {"kind": "absent"})
        self.assertFalse((origin / "governance" / "operations").exists())

    def test_retry_refuses_to_overwrite_concurrent_edit(self):
        """部分成功后再改已写文件，重试不得覆盖这次外部编辑。"""
        ops = _load(MODULE, "federation_ops_retry_06")
        origin = _origin(self.root)
        paths = [origin / name for name in ("one.yaml", "two.yaml", "three.yaml")]
        prepared = ops.prepare(
            _change(
                origin,
                [{"path": str(path), "kind": "file", "text": f"{path.name}\n"} for path in paths],
            ),
            {},
        )
        prepared["plan"]["steps"][1]["text"] = "tampered\n"
        ops.apply(prepared["plan"], prepared["fingerprint"])
        paths[0].write_text("concurrent\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            ops.apply(prepared["plan"], prepared["fingerprint"])
        self.assertEqual(paths[0].read_text(encoding="utf-8"), "concurrent\n")
        self.assertFalse(paths[1].exists())
        self.assertFalse(paths[2].exists())

    def test_retry_from_planned_before_bytes_continues(self):
        """已写文件回到计划前字节时，重试继续写后面的项。"""
        ops = _load(MODULE, "federation_ops_before_retry_06")
        origin = _origin(self.root)
        paths = [origin / name for name in ("one.yaml", "two.yaml", "three.yaml")]
        prepared = ops.prepare(
            _change(
                origin,
                [{"path": str(path), "kind": "file", "text": f"{path.name}\n"} for path in paths],
            ),
            {},
        )
        prepared["plan"]["steps"][1]["text"] = "tampered\n"
        first = ops.apply(prepared["plan"], prepared["fingerprint"])
        self.assertEqual(
            [item["status"] for item in first],
            ["written", "failed", "not-written"],
        )
        paths[0].unlink()
        self.assertEqual(ops.fingerprint(paths[0]), {"kind": "absent"})
        prepared["plan"]["steps"][1]["text"] = "two.yaml\n"
        second = ops.apply(prepared["plan"], prepared["fingerprint"])
        self.assertEqual(
            [item["status"] for item in second],
            ["written", "written", "written"],
        )
        self.assertEqual(paths[0].read_text(encoding="utf-8"), "one.yaml\n")
        self.assertEqual(paths[1].read_text(encoding="utf-8"), "two.yaml\n")
        self.assertEqual(paths[2].read_text(encoding="utf-8"), "three.yaml\n")

    def test_resume_refuses_closed_log_without_rewriting(self):
        """resume 只走历史恢复。已关闭的记录不能重新打开，也不能改业务文件。"""
        ops = _load(MODULE, "federation_ops_resume_06")
        origin = _origin(self.root)
        marker = origin / "marker.txt"
        marker.write_text("stay\n", encoding="utf-8")
        record = {
            "schema": 1,
            "id": "closedlog",
            "origin": str(origin),
            "roots": [str(origin)],
            "action": "historical",
            "checks": {},
            "steps": [],
            "done": [],
            "validation": {},
            "limitations": [],
            "inventories": {},
            "state": "complete",
        }
        record["plan_sha256"] = ops.plan_hash(record)
        journal = ops.operation_journal_dir(origin) / "closedlog.yaml"
        journal.parent.mkdir(parents=True, exist_ok=True)
        journal.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        self.addCleanup(journal.unlink, missing_ok=True)
        with self.assertRaisesRegex(ValueError, "已关闭"):
            ops.resume(str(journal))
        self.assertEqual(marker.read_text(encoding="utf-8"), "stay\n")
        self.assertTrue(ops.governance_disabled(origin))

    def test_execute_only_prepares_then_applies(self):
        """实写入口只调用 prepare 与 apply。plan_hash 不在执行阶段再算一次。"""
        ops = _load(MODULE, "federation_ops_execute_06")
        origin = _origin(self.root)
        target = origin / "knowledge-links.yaml"
        plan = ops.Plan(origin, [origin], "link")
        plan.file(target, "live\n")
        order = []
        real_prepare, real_apply = ops.prepare, ops.apply

        def track_prepare(*args, **kwargs):
            order.append("prepare")
            return real_prepare(*args, **kwargs)

        def track_apply(*args, **kwargs):
            order.append("apply")
            return real_apply(*args, **kwargs)

        ops.prepare = track_prepare
        ops.apply = track_apply
        preview = plan.execute(dry_run=True)
        self.assertEqual(order, ["prepare", "apply"])
        self.assertEqual(preview, [])
        self.assertFalse(target.exists())
        digest = plan.record["plan_sha256"]
        self.assertTrue(digest)
        order.clear()
        result = plan.execute()
        self.assertEqual(order, ["prepare", "apply"])
        self.assertTrue(all(item["status"] == "written" for item in result))
        self.assertEqual(target.read_text(encoding="utf-8"), "live\n")
        self.assertEqual(result[0]["recovery"]["basis"], digest)
        self.assertEqual(plan.record["plan_sha256"], digest)
        hashed = []
        real_hash = ops.plan_hash

        def track_hash(record):
            hashed.append(record)
            return real_hash(record)

        ops.plan_hash = track_hash
        again = ops.Plan(origin, [origin], "link")
        other = origin / "other.yaml"
        again.file(other, "once\n")
        again.execute()
        self.assertEqual(len(hashed), 1)
        self.assertEqual(other.read_text(encoding="utf-8"), "once\n")

    def test_federation_package_uses_instance_public_api_only(self):
        root = MODULE.parents[1]
        files = [path for path in root.rglob("*.py") if path.is_file()]
        self.assertTrue(files, MODULE)
        for path in files:
            self.assertIsNone(INSTANCE_PRIVATE_IMPORT.search(path.read_text(encoding="utf-8")), path)

    def test_scripts_only_tree_prepares_and_apply_without_modules(self):
        """安装只复制 dev/tooling/tools。没有 modules 时同目录垫片仍能准备并写入。"""
        install = self.root / "scripts-only" / "agent"
        package = install / "dev" / "tooling" / "tools" / "federation_write"
        shutil.copytree(
            WRAPPER.parent,
            package,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        self.assertFalse((install / "modules").exists())
        schema_path = Path("dev/migrations/ontology-v1/fixtures/schema.json")
        (install / schema_path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(AGENT / schema_path, install / schema_path)
        self.assertTrue((package / "operations_local.py").is_file())
        ops = _load(package / "operations.py", "scripts_only_federation_ops_06")
        origin = (self.root / "work").resolve()
        origin.mkdir()
        target = origin / "knowledge-links.yaml"
        prepared = ops.prepare(
            _change(origin, [{"path": str(target), "kind": "file", "text": "installed\n"}]),
            {},
        )
        results = ops.apply(prepared["plan"], prepared["fingerprint"])
        self.assertEqual([item["status"] for item in results], ["written"])
        self.assertEqual(target.read_text(encoding="utf-8"), "installed\n")

    def test_docs_link_help_works_without_modules(self):
        """只复制技能脚本和 scripts/tools。没有 modules 时帮助仍退出 0，并说明恢复已关闭。"""
        install = self.root / "link-only"
        scripts = install / "skills" / "docs-link" / "scripts"
        tools = install / "scripts" / "tools"
        shutil.copytree(LINK.parent, scripts, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        tools.mkdir(parents=True)
        shutil.copy2(TOOLS / "federation-write.py", tools / "federation-write.py")
        self.assertFalse((install / "modules").exists())
        help_run = subprocess.run(
            [_bash(), str(scripts / "docs-link.sh"), "--help"],
            capture_output=True,
            text=True,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        help_text = help_run.stdout + help_run.stderr
        self.assertEqual(help_run.returncode, 0, help_text)
        self.assertIn("不使用操作记录", help_text)


if __name__ == "__main__":
    unittest.main()
