"""Replay the documented handoff against the public SDD interface, without a model."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from execution.test_ownership import version

ROOT = Path(__file__).resolve().parents[2]
MODULE = ROOT


class Risk(unittest.TestCase):
    """Check the published decision table. Session behavior needs a live replay."""

    def setUp(self):
        refs = ROOT / "references"
        self.preset = (refs / "capabilities/implementation.md").read_text()
        self.review = (refs / "capabilities/review.md").read_text()
        self.stage = (refs / "stages/development.md").read_text()

    def test_independent_review_before_write(self):
        for change in ("共享规则", "并发", "权限", "迁移", "不可逆"):
            self.assertRegex(self.review, rf"{change}[^。]*高风险")
        self.assertIn("认领或写入前", self.review)
        self.assertIn("缺项暂停", self.review)
        self.assertIn("非实施上下文", self.review)
        self.assertIn("受委派者交接即停", self.stage)

    def test_one_startup_read(self):
        self.assertNotIn("check、status", self.preset)
        self.assertNotIn("check、status", (MODULE / "references/contracts/execution.md").read_text())
        for command in ("single-claim", "single-update"):
            self.assertIn(command, self.preset)

    def test_local_behavior(self):
        self.assertRegex(self.review, r"局部行为[^。]*TDD[^。]*同一上下文")
        for page in ("testing", "review"):
            self.assertIn(f"](../capabilities/{page}.md)", self.stage)
        self.assertIn("工程必检", self.review)

    def test_comment_only(self):
        self.assertIn("纯文案核对差异", self.review)
        self.assertRegex(self.stage, r"快速实现模式[^。]*不额外建票")


class Replay(unittest.TestCase):
    def test_paths(self):
        cases = json.loads((ROOT / "evals/implementation.json").read_text())["evals"]
        case = next(c for c in cases if c["id"] == "A06")
        for mode in ("direct", "single", "delegated"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                self.replay(Path(tmp).resolve(), mode, case)

    def replay(self, root, mode, case):
        feature = root / "spec-package"
        ticket = feature / "issues/01-package.md"
        user = root / "notes"
        user.write_text("未提交的用户修改")
        original = user.stat().st_mtime_ns, user.read_bytes()
        env = dict(os.environ, SDD_TOKEN="", SDD_ACCEPTANCE_CONTEXT="{}")

        def cli(action, *args, code=0):
            result = subprocess.run(
                [sys.executable, "-B", MODULE / "scripts/sdd.py", action, feature, *args],
                capture_output=True, text=True, env=env)
            self.assertEqual(result.returncode, code, result.stdout + result.stderr)
            return json.loads(result.stdout)

        if mode != "direct":
            # The orchestrator prepares delegated work before handoff.
            ticket.parent.mkdir(parents=True)
            ticket.write_text(case["ticket"])
            if mode == "single":
                rev = cli("single-claim", "01", "--workspace", root, "--run", "demo",
                          "--worker", "worker", "--base", "base",
                          "--mtime-ns", str(ticket.stat().st_mtime_ns),
                          "--sha256", hashlib.sha256(ticket.read_bytes()).hexdigest())
                env["SDD_TOKEN"] = rev["token"]
            else:
                env["SDD_TOKEN"] = cli("acquire", "--workspace", root, "--run", "demo")["token"]
                cli("claim", "01", "--worker", "worker", "--base", "base", *version(ticket))
            before = ticket.stat().st_mtime_ns, ticket.read_bytes()
            self.assertTrue(cli("status")["ok"])

        paths = list(case["examples"])
        self.assertEqual([Path(p).name for p in paths[:2]], ["api", "api"])
        first = {p: ".".join(Path(p).parts[-2:]) for p in paths}
        self.assertNotEqual(first, case["examples"])  # review found a deeper path
        final = {p: p.replace("/", ".") for p in paths}
        self.assertEqual(final, case["examples"])
        self.assertEqual(original, (user.stat().st_mtime_ns, user.read_bytes()))
        if mode == "direct":
            self.assertFalse(feature.exists())
            return
        self.assertEqual(before, (ticket.stat().st_mtime_ns, ticket.read_bytes()))
        if mode == "delegated":
            self.assertIn("status: claimed", ticket.read_text())
            return

        digest = subprocess.check_output([
            sys.executable, "-B", "-c",
            "from scripts.api import requirements_digest; from pathlib import Path; "
            "print(requirements_digest(Path.cwd(), '01'))",
        ], cwd=feature, env=dict(env, PYTHONPATH=str(MODULE)), text=True).strip()
        context = dict(version=json.dumps(final), dirty="clean", environment=sys.version,
                       commands="unittest Replay.test_paths")
        env["SDD_ACCEPTANCE_CONTEXT"] = json.dumps(dict(context, published_issues=["01"]))
        record = dict(**context, requirements=digest, inputs=str(paths), scope="包名",
                      results=["完整路径生成包名通过"], limitations="隔离样本",
                      standards="pass", behavior="pass", verdict="pass",
                      baseline={}, failures={}, exceptions={}, references={})
        body = before[1].decode().replace("[ ]", "[x]")
        for candidate, code in ((first, 1), (final, 0)):
            evidence = json.dumps(dict(record, version=json.dumps(candidate)))
            ticket.write_text(body + "## Evidence\n```yaml\n" + evidence + "\n```\n")
            data = ticket.read_bytes()
            result = cli("single-update", "01", "--worker", "worker", "--from", "claimed",
                         "--to", "resolved", "--mtime-ns", str(ticket.stat().st_mtime_ns),
                         "--sha256", hashlib.sha256(data).hexdigest(), code=code)
            if code:
                self.assertEqual(ticket.read_bytes(), data)
        self.assertEqual(result["status"], "resolved")
        self.assertEqual(cli("status")["state"], "completed")
        self.assertIsNone(json.loads((feature / ".sdd-owner").read_bytes()))
