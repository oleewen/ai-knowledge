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
        self.preset = (ROOT / "references/tospec/implement.md").read_text()

    def route(self, change):
        rows = [line.strip().strip("|").split("|") for line in self.preset.splitlines()
                if "|" in line]
        matches = [cells for cells in rows if len(cells) == 3 and change in cells[0]]
        self.assertEqual(len(matches), 1, change)
        _, skills, review = matches[0]
        return skills.strip(), review.strip()

    def test_independent_review_before_write(self):
        for change in ("共享规则", "并发", "权限", "迁移", "不可逆"):
            with self.subTest(change=change):
                skills, review = self.route(change)
                self.assertIn("code-review", skills)
                self.assertRegex(skills, r"行为.*tdd")
                self.assertIn("独立", review)
        self.assertRegex(self.preset, r"缺[^。]*认领[^。]*前[^。]*(?:停|阻断)")
        self.assertRegex(self.preset, r"受委派[^。]*局部")
        self.assertNotIn("](implement-spec.md)", self.preset)

    def test_one_startup_read(self):
        self.assertNotIn("check、status", self.preset)
        self.assertNotIn("check、status", (MODULE / "references/contracts/execution.md").read_text())
        for command in ("single-claim", "single-update"):
            self.assertIn(command, self.preset)

    def test_local_behavior(self):
        skills, review = self.route("局部行为")
        self.assertIn("tdd", skills)
        self.assertIn("同一", review)
        self.assertIn("](tdd.md)", self.preset)
        self.assertIn("](code-review.md)", self.preset)
        self.assertIn("工程强制检查", self.preset)

    def test_comment_only(self):
        for change in ("纯注释", "无行为影响的文案"):
            skills, review = self.route(change)
            self.assertEqual(skills, "无")
            self.assertIn("同一", review)
        self.assertRegex(self.preset, r"简单模式[^\n]*(?:无需|不建|不生成)工单")


class Replay(unittest.TestCase):
    def test_paths(self):
        case = json.loads((ROOT / "evals/implement.json").read_text())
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

        paths = list(case["expected"])
        self.assertEqual([Path(p).name for p in paths[:2]], ["api", "api"])
        first = {p: ".".join(Path(p).parts[-2:]) for p in paths}
        self.assertNotEqual(first, case["expected"])  # review found a deeper path
        final = {p: p.replace("/", ".") for p in paths}
        self.assertEqual(final, case["expected"])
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
            "from scripts.lib.acceptance import requirements_digest; from pathlib import Path; "
            "print(requirements_digest(Path.cwd(), '01'))",
        ], cwd=feature, env=dict(env, PYTHONPATH=str(MODULE)), text=True).strip()
        context = dict(version=json.dumps(final), dirty="clean", environment=sys.version,
                       commands="unittest Replay.test_paths")
        env["SDD_ACCEPTANCE_CONTEXT"] = json.dumps(context)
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
