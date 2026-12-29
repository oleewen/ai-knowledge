import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from modules.knowledge.authoring.authoring import governance
from modules.knowledge.authoring.production.build import chapters

OLD = "# 订单\n## refund\n- 类型: BD\n- ID: BD-A\n不支持退款\n"
NEW = OLD.replace("不支持退款", "支持原路退款")


class Admission(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = "knowledge/business/chapters/order.md"
        self.doc = self.root / self.path
        self.doc.parent.mkdir(parents=True)
        self.git("init", "-qb", "main")
        self.git("config", "user.name", "review")
        self.git("config", "user.email", "review@example.org")
        (self.root / "rule").write_text("退款批准")
        self.stage(OLD)
        self.git("commit", "-qm", "base")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, text=True).strip()

    def stage(self, text):
        self.doc.write_text(text)
        self.git("add", ".")

    def review(self):
        return dict(base=self.git("rev-parse", "main"), tree=self.git("write-tree"),
                    sources=[("rule", hashlib.sha256("退款批准".encode()).hexdigest())],
                    scan_scope={k: [self.path] for k in governance.LEVELS},
                    authorization="owner-42")

    def check(self, **kw):
        return chapters.admit(self.root, "main", self.review(), **kw)

    def query(self):
        return chapters.resolve(self.root, self.git("rev-parse", "main"), [], {})[0]["BD-A"]["body"]

    def test_direct_and_revert(self):
        self.stage(NEW)
        approved = self.review()
        self.doc.write_text("draft")
        self.assertIn("不支持退款", self.query())
        result = chapters.admit(self.root, "main", approved)
        self.assertIn("支持原路退款", result["diff"])
        self.assertNotIn("draft", result["diff"])
        self.git("commit", "-qm", "accept")
        self.assertIn("支持原路退款", self.query())
        self.stage(NEW)
        self.git("revert", "-n", "HEAD")
        with self.assertRaises(ValueError):
            chapters.admit(self.root, "main", approved)
        self.assertIn("+不支持退款", self.check()["diff"])
        self.git("commit", "-qm", "restore")
        self.assertIn("不支持退款", self.query())

    def test_archive_merge_and_conflict(self):
        self.git("switch", "-qc", "archive")
        item = "[A] 支持原路退款"
        buffer = self.root / "knowledge/overview/refund.md"
        buffer.parent.mkdir()
        buffer.write_text("---\ntitle: 示例\n---\n# 示例\n\n"
                          "| 主标题 | 副标题 | 归档业务知识 |\n| --- | --- | --- |\n"
                          f"| 订单 | [退款](../business/chapters/order.md#refund) | {item} |\n"
                          "\n### 文档关键词\n\x60\x60\x60yaml\nkeywords:\n  - 退款\n\x60\x60\x60\n")
        self.git("add", ".")
        self.git("commit", "-qm", "delta")
        script = Path(__file__).resolve().parents[6] / "skills/kn-archive/scripts/archive.py"

        def run(action, *args):
            p = subprocess.run([sys.executable, "-B", script, action, "--root", ".",
                                "--authorized", "--governance-pass", "--basis", "rule", *args],
                               cwd=self.root, capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            return json.loads(p.stdout)

        plan = run("prepare", "--overview", "knowledge/overview/refund.md", "--chapter",
                   self.path, "--anchor", "refund", "--content", NEW, "--entry", item)
        run("apply", "--plan-id", plan["plan_id"], "--approve", plan["approval"], "--chapter-accepted")
        self.assertNotIn(item, buffer.read_text())
        self.assertIn("不支持退款", self.query())
        approved = self.review()
        self.git("switch", "-q", "main")
        self.stage(OLD.replace("不支持", "禁止"))
        self.git("commit", "-qm", "diverge")
        with self.assertRaises(subprocess.CalledProcessError):
            self.git("merge", "--no-commit", "archive")
        with self.assertRaises(ValueError):
            chapters.admit(self.root, "main", approved)
        self.doc.write_text(NEW)
        self.git("add", self.path)
        with self.assertRaises(ValueError):
            chapters.admit(self.root, "main", approved)
        self.assertIn("-禁止退款", self.check()["diff"])
        self.git("commit", "-qm", "accepted merge")
        self.assertIn("支持原路退款", self.query())

    def test_stale_evidence_conflict_and_permission(self):
        self.stage(NEW)
        for change in (dict(authorization=""), dict(sources=[("rule", "stale")]),
                       dict(conflicts=[governance.Conflict("HARD", "OPEN", "BD-A")]),
                       dict(scan_scope={"HARD": [self.path]})):
            with self.subTest(change=change), self.assertRaises(ValueError):
                chapters.admit(self.root, "main", self.review() | change)

    def test_impacts(self):
        self.stage(OLD.replace("退款", "退款。"))
        self.assertEqual(self.check(kinds=["text"])["checks"], ["document"])
        self.stage(NEW + "## 方案\n- 类型: BS\n- ID: BS-A\n- 属性 owner: 组织\n"
                   "- 属性 goal: 交付\n- 属性 boundary: 订单\n- 属性 enterprise_parent: 集团\n"
                   "## 子域\n- 类型: BSD\n- ID: BSD-X\n- 宿主: BS-A\n- 关系 domain: BD-A\n")
        report = self.check(kinds=["text"])
        self.assertTrue({"bindings", "entities", "endpoints", "derived"} <= set(report["checks"]))
        self.assertIn("BD-A", report["affected"])
        self.assertIn("library", self.check(kinds=["other"], federation={})["checks"])
        with self.assertRaisesRegex(ValueError, "统一切换"):
            self.check(kinds=["incompatible"])
        self.stage(self.doc.read_text().replace("domain: BD-A", "domain: BD-X"))
        with self.assertRaises(ValueError):
            self.check(kinds=["text"])

    def test_federation(self):
        missing = {str(self.root / "missing"): self.git("rev-parse", "main")}
        self.stage(NEW)
        report = self.check(federation=missing)
        self.assertEqual(report["blind"], list(missing))
        self.assertEqual(report["visible"], {str(self.root): report["tree"]})
        self.stage(NEW.replace("BD-A", "BD-B"))
        move = {"BD-A": "BD-B"}
        with self.assertRaisesRegex(ValueError, "不可见"):
            self.check(federation=missing, moves=move)
        with self.assertRaises(ValueError):
            self.check(federation={})
        self.assertIn("federation", self.check(federation={}, moves=move)["checks"])
        self.stage("# 订单\n")
        for auth in ({}, {"BD-X": "owner"}):
            with self.assertRaises(ValueError):
                self.check(federation={}, deletions=auth)
        with self.assertRaisesRegex(ValueError, "不可见"):
            self.check(federation=missing, deletions={"BD-A": "owner"})
        self.assertIn("references", self.check(federation={}, deletions={"BD-A": "owner"})["checks"])

    def test_report(self):
        self.stage(NEW)
        review = dict(self.review(), requirement="原路退款", current="不支持退款",
                      target="支持原路退款", verified_at="2026-12-29T03:50:00Z")
        result = chapters.admit(self.root, "main", review)
        self.assertEqual(result["requirement"], "原路退款")
        self.assertEqual(result["current"], "不支持退款")
        self.assertEqual(result["target"], "支持原路退款")
        self.assertEqual(result["verified_at"], review["verified_at"])
        self.stage(NEW + "\x60\x60\x60yaml knowledge\nbindings:\n"
                   "  - {path: missing.json, field: ttl, scope: 测试, unit: 秒}\n\x60\x60\x60\n")
        with self.assertRaisesRegex(ValueError, "绑定待核实"):
            self.check(kinds=["text"])

    def test_visible_reference(self):
        peer = self.root / "peer"
        other = peer / self.path
        other.parent.mkdir(parents=True)
        other.write_text("## 方案\n- 类型: BS\n- ID: BS-A\n- 属性 owner: 组织\n"
                         "- 属性 goal: 交付\n- 属性 boundary: 订单\n- 属性 enterprise_parent: 集团\n"
                         "## 子域\n- 类型: BSD\n- ID: BSD-X\n- 宿主: BS-A\n- 关系 domain: BD-A\n")
        self.git("add", "peer")
        self.git("commit", "-qm", "peer")
        self.stage("# 订单\n")
        with self.assertRaises(ValueError):
            self.check(federation={peer: self.git("rev-parse", "main")}, deletions={"BD-A": "owner"})
        self.stage(NEW)
        result = self.check(federation={peer: self.git("rev-parse", "main")}, kinds=["relation"])
        self.assertIn(str(peer), result["visible"])
        self.assertIn("BSD-X", result["affected"])

    def test_staged_conflict(self):
        self.stage(OLD + "<<<<<<< HEAD\n禁止退款\n=======\n原路退款\n>>>>>>> archive\n")
        with self.assertRaisesRegex(ValueError, "冲突"):
            self.check(kinds=["text"])

    def test_stale_peer(self):
        peer = self.root / "peer"
        other = peer / self.path
        other.parent.mkdir(parents=True)
        other.write_text("## 待定义\n")
        self.git("add", "peer")
        self.git("commit", "-qm", "peer")
        other.write_text(OLD)
        self.stage("# 订单\n")
        with self.assertRaises(ValueError):
            self.check(federation={peer: self.git("rev-parse", "main")}, deletions={"BD-A": "owner"})

    def test_shared_repository_scope(self):
        library = self.root / "A"
        chapter = library / self.path
        chapter.parent.mkdir(parents=True)
        chapter.write_text(OLD)
        (library / "rule").write_text("退款批准")
        others = [self.root / "B", library / "nested"]
        for other in others:
            path = other / self.path
            path.parent.mkdir(parents=True)
            path.write_text(OLD.replace("BD-A", "BD-B"))
        self.git("add", ".")
        self.git("commit", "-qm", "shared libraries")
        self.git("config", "diff.relative", "true")
        chapter.write_text(OLD.replace("退款", "退款。"))
        self.git("add", "A")
        result = chapters.admit(library, "main", self.review(), kinds=["text"])
        self.assertEqual(result["checks"], ["document"])
        for other in others:
            name = str((other / self.path).relative_to(self.root))
            self.git("rm", "--cached", "--", name)
            for kind in ("text", "fact"):
                with self.subTest(path=name, kind=kind), self.assertRaisesRegex(ValueError, "超出验收范围"):
                    chapters.admit(library, "main", self.review(), kinds=[kind])
            self.git("add", "--", name)

        nested_config = library / "nested/settings.json"
        nested_config.write_text("{}")
        self.git("add", "A")
        with self.assertRaisesRegex(ValueError, "超出验收范围"):
            chapters.admit(library, "main", self.review(), kinds=["fact"])
