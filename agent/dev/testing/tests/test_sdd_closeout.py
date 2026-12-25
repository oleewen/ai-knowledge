"""SDD closeout must enforce checked acceptance and real archive moves."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
TOOL = ROOT / "agent/dev/tooling/sdd-closeout.py"


def issue(status: str, *checks: tuple[str, str], comments: tuple[str, ...] = ()) -> str:
    lines = [
        "# 01: 示例任务",
        "",
        f"**Status:** {status}",
        "",
        "## 验收条件",
        "",
    ]
    lines.extend(f"- [{mark}] {text}" for mark, text in checks)
    lines.extend(["", "## Comments", ""])
    lines.extend(comments)
    return "\n".join(lines)


class SddCloseoutTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.sdd = self.root / ".sdd"
        self.feature = self.sdd / "feature-demo"

    def run_tool(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-B", str(TOOL), *args, "--root", str(self.root)],
            capture_output=True,
            text=True,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )

    def make_feature(
        self,
        *,
        status: str = "ready-for-agent",
        checks=((" ", "验收一"),),
        comments: tuple[str, ...] = (),
    ) -> Path:
        (self.feature / "issues").mkdir(parents=True, exist_ok=True)
        (self.feature / "spec.md").write_text("# 示例功能\n\nStatus: ready-for-agent\n", encoding="utf-8")
        path = self.feature / "issues/01-demo.md"
        path.write_text(issue(status, *checks, comments=comments), encoding="utf-8")
        self.sdd.joinpath("README.md").write_text(
            "# SDD 功能索引\n\n## 待实施\n\n"
            "- [示例功能](feature-demo/spec.md) · ready-for-agent · 示例。\n\n"
            "## 已归档\n\n| 功能 | 归档入口 | 说明 |\n| --- | --- | --- |\n",
            encoding="utf-8",
        )
        return path

    def test_check_allows_unresolved_issue_with_unchecked_acceptance(self):
        self.make_feature()
        result = self.run_tool("check")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("feature-demo", result.stdout)

    def test_check_summary_reports_execution_progress(self):
        self.make_feature(status="claimed", checks=((" ", "验收一"),), comments=("实现：待补齐",))
        result = self.run_tool("check", "--summary")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("进度", result.stdout)
        self.assertIn("claimed=1", result.stdout)
        self.assertIn("ready-for-agent=0", result.stdout)
        self.assertIn("resolved=0", result.stdout)

    def test_require_complete_fails_with_pending_issue_and_frontier(self):
        self.make_feature(status="claimed", checks=((" ", "验收一"),))
        result = self.run_tool("check", "--require-complete")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("未完成", result.stderr)
        self.assertIn("feature-demo", result.stderr)
        self.assertIn("01-demo", result.stderr)

    def test_require_complete_passes_after_archive(self):
        self.make_feature(status="resolved", checks=(("x", "已完成"),))
        self.assertEqual(self.run_tool("archive", "demo").returncode, 0)
        result = self.run_tool("check", "--require-complete", "--feature", "demo")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_require_evidence_fails_for_claimed_without_implementation_and_verification(self):
        self.make_feature(
            status="claimed",
            checks=((" ", "验收一"),),
            comments=("2026-12-25 认领 01。下一步补 AC01 失败用例。",),
        )
        result = self.run_tool("check", "--require-evidence")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("claimed", result.stderr)
        self.assertIn("实现", result.stderr)
        self.assertIn("验证", result.stderr)

    def test_require_evidence_passes_for_claimed_with_structured_evidence(self):
        self.make_feature(
            status="claimed",
            checks=((" ", "验收一"),),
            comments=("实现：agent/modules/demo.py", "验证：unittest 通过，退出码 0"),
        )
        result = self.run_tool("check", "--require-evidence")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_require_evidence_allows_unclaimed_issue_without_comments(self):
        self.make_feature(status="ready-for-agent", checks=((" ", "验收一"),))
        result = self.run_tool("check", "--require-evidence")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_resolved_with_unchecked_acceptance_fails_check(self):
        self.make_feature(status="resolved", checks=(("x", "已完成"), (" ", "未完成")))
        result = self.run_tool("check")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("未勾销", result.stderr)
        self.assertIn("第 8 行", result.stderr)

    def test_resolve_refuses_when_acceptance_unchecked(self):
        issue_path = self.make_feature(checks=(("x", "已完成"), (" ", "未完成")))
        before = issue_path.read_bytes()
        result = self.run_tool("resolve", "demo", "01")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("拒绝将", result.stderr)
        self.assertEqual(issue_path.read_bytes(), before)

    def test_resolve_refuses_claimed_without_evidence(self):
        issue_path = self.make_feature(
            status="claimed", checks=(("x", "已完成"),), comments=("2026-12-25 认领 01。",)
        )
        before = issue_path.read_bytes()
        result = self.run_tool("resolve", "demo", "01")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("claimed", result.stderr)
        self.assertIn("证据", result.stderr)
        self.assertEqual(issue_path.read_bytes(), before)

    def test_resolve_accepts_claimed_with_implementation_and_verification_evidence(self):
        issue_path = self.make_feature(
            checks=(("x", "已完成"),),
            comments=("实现：agent/modules/demo.py", "验证：unittest 通过，退出码 0"),
        )
        result = self.run_tool("resolve", "demo", "01")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("**Status:** resolved", issue_path.read_text(encoding="utf-8"))

    def test_resolve_marks_done_only_after_all_checked(self):
        issue_path = self.make_feature(checks=(("x", "已完成"), ("x", "也完成")))
        result = self.run_tool("resolve", "demo", "01")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        text = issue_path.read_text(encoding="utf-8")
        self.assertIn("**Status:** resolved", text)
        self.assertNotIn("**Status:** ready-for-agent", text)
        again = self.run_tool("resolve", "demo", "01")
        self.assertEqual(again.returncode, 0, again.stdout + again.stderr)

    def test_check_requires_completed_feature_to_be_archived(self):
        self.make_feature(status="resolved", checks=(("x", "已完成"),))
        result = self.run_tool("check", "--feature", "demo")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("请执行 sdd-closeout.py archive demo", result.stderr)

    def test_bulk_and_explicit_checks_fail_completed_feature_left_active(self):
        self.make_feature(status="resolved", checks=(("x", "已完成"),))
        for args in (("check",), ("check", "--feature", "demo")):
            with self.subTest(args=args):
                result = self.run_tool(*args)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("所有 issue 已 resolved", result.stderr)

    def test_archive_refuses_until_all_issues_are_resolved_and_checked(self):
        self.make_feature(checks=(("x", "已完成"),))
        result = self.run_tool("archive", "demo")
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue((self.feature / "issues/01-demo.md").is_file())
        self.assertFalse((self.sdd / "archive/feature-demo").exists())

    def test_archive_moves_directory_and_updates_index(self):
        self.make_feature(status="resolved", checks=(("x", "已完成"),))
        result = self.run_tool("archive", "demo", "--summary", "已验收")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(self.feature.exists())
        archived = self.sdd / "archive/feature-demo"
        self.assertTrue((archived / "spec.md").is_file())
        self.assertTrue((archived / "issues/01-demo.md").is_file())
        index = (self.sdd / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("(feature-demo/spec.md)", index)
        self.assertIn("[spec.md](archive/feature-demo/spec.md)", index)
        self.assertIn("已验收", index)

    def test_archive_conflict_never_overwrites(self):
        self.make_feature(status="resolved", checks=(("x", "已完成"),))
        existing = self.sdd / "archive/feature-demo"
        existing.mkdir(parents=True)
        (existing / "spec.md").write_text("different\n", encoding="utf-8")
        result = self.run_tool("archive", "demo")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("拒绝覆盖", result.stderr)
        self.assertTrue((self.feature / "issues/01-demo.md").is_file())
        self.assertEqual((existing / "spec.md").read_text(encoding="utf-8"), "different\n")

    def test_archive_is_idempotent_with_identical_archive(self):
        self.make_feature(status="resolved", checks=(("x", "已完成"),))
        self.assertEqual(self.run_tool("archive", "demo", "--summary", "首次摘要").returncode, 0)
        second = self.run_tool("archive", "demo", "--summary", "重试摘要")
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertIn("已在归档目录中", second.stdout)
        index = (self.sdd / "README.md").read_text(encoding="utf-8")
        self.assertIn("首次摘要", index)
        self.assertNotIn("重试摘要", index)

    def test_symlink_inside_feature_is_rejected(self):
        self.make_feature(status="resolved", checks=(("x", "已完成"),))
        outside = self.root / "outside.txt"
        outside.write_text("x\n", encoding="utf-8")
        (self.feature / "link.txt").symlink_to(outside)
        result = self.run_tool("check")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("软链", result.stderr)
        self.assertTrue((self.feature / "issues/01-demo.md").is_file())


class StaticGateSddTests(unittest.TestCase):
    def test_static_check_fails_for_resolved_issue_with_unchecked_box(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "agent/dev/testing").mkdir(parents=True)
            (root / "agent/dev/tooling").mkdir(parents=True)
            script = Path(__file__).resolve().parents[1] / "static-check.sh"
            (root / "agent/dev/testing/static-check.sh").write_text(script.read_text(encoding="utf-8"), encoding="utf-8")
            (root / "agent/dev/testing/env.sh").write_text(
                Path(__file__).resolve().parents[1].joinpath("env.sh").read_text(encoding="utf-8"), encoding="utf-8")
            (root / "agent/dev/tooling/sdd-closeout.py").write_text(TOOL.read_text(encoding="utf-8"), encoding="utf-8")
            (root / ".github/workflows").mkdir(parents=True)
            feature = root / ".sdd" / "feature-demo"
            issues = feature / "issues"
            issues.mkdir(parents=True)
            (feature / "spec.md").write_text("# Demo\n", encoding="utf-8")
            (issues / "01-demo.md").write_text(
                issue("resolved", (" ", "尚未完成")), encoding="utf-8")
            result = subprocess.run(
                ["bash", str(root / "agent/dev/testing/static-check.sh")],
                capture_output=True, text=True, env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("未勾销", result.stderr + result.stdout)


if __name__ == "__main__":
    unittest.main()
