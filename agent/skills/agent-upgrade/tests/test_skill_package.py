"""agent-upgrade package contract and split source orchestration."""
from __future__ import annotations

import io
import json
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "upgrade.py"

if str(AGENT) not in sys.path:
    sys.path.insert(0, str(AGENT))
from modules.platform.distribution.installation import managed
from modules.platform.distribution.resolution import v2

main = runpy.run_path(str(SCRIPT))["main"]
CTX = dict(source="git.example/team/repo", snapshot="a" * 40, platform="linux-arm64")
V1, V2 = "[1.0.0, 2.0.0)", "[2.0.0, 3.0.0)"


def package(name, n=1, deps=None, contract="1.0.0", skill=None, *, run=None):
    files = {"run": run if run is not None else str(n).encode()}
    if skill:
        files["SKILL.md"] = skill
    manifest = json.dumps(dict(
        schema=2, kind="skill" if skill else "module", name=name,
        version=f"2026.1228.{n}", contract=contract, dependencies=deps or {},
        exports={"api": "run"}, distribution={"include": ["manifest.yaml", *files]},
    )).encode()
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as archive:
        for path, data in {"manifest.yaml": manifest, **files}.items():
            archive.writestr(zipfile.ZipInfo(path), data)
    return v2.Candidate(**CTX, manifest=manifest, artifact=raw.getvalue(), skill_md=skill)


def home_snapshot(home):
    entries = {}
    for path in (home, *home.rglob("*")):
        info = path.lstat()
        if path.is_symlink():
            content = os.readlink(path)
        else:
            content = path.read_bytes() if path.is_file() else None
        entries[path.relative_to(home)] = (info.st_mode, info.st_ino, info.st_mtime_ns, content)
    return entries


def unpack(item):
    with zipfile.ZipFile(io.BytesIO(item.artifact)) as archive:
        return {path: archive.read(path) for path in archive.namelist()}


class AgentUpgradePackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "agent-upgrade"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("第三方", text)
        self.assertIn("agent-install", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("modules.platform.distribution", text)
        self.assertIn("delegate_external", text)
        self.assertNotIn("def upgrade_plan", text)
        self.assertNotIn("def selective_plan", text)
        self.assertNotIn("delegate-fail", text)
        self.assertNotIn("delegate_fail", text)

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "agent-upgrade" for item in samples["samples"]))
        self.assertTrue(any(item["expect"] == "agent-install" for item in samples["samples"]))


class UpgradeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.pool = [
            package("a", deps={"b": V1}),
            package("c", deps={"b": V1}, run=(
                b"from pathlib import Path\nimport runpy\n"
                b"b = runpy.run_path(str(Path(__file__).parents[1] / 'b/run'))\n"
                b"print('1:' + b['value'])\n")),
            package("b", deps={"d": V1}, run=(
                b"from pathlib import Path\n"
                b"value = '1:' + (Path(__file__).parents[1] / 'd/run').read_text()\n")),
            package("d"),
        ]
        self.tools = []
        self.install("module", "a", "c")
        self.repo = ["--source-kind", "repo", "--source", CTX["source"], "--store",
                     str(self.home), "--packages", "a"]

    def install(self, kind, *names):
        state = managed.read(self.home)
        plan = v2.solve({(kind, n): None for n in names}, self.pool, **CTX,
                        installed=state and state["lock"], cli=self.tools)
        request = managed.Source(plan, self.pool, unpack, cli=self.tools,
                                 unpack_cli=managed.python_cli)
        managed.apply(self.home, request, managed.preview(self.home, request).digest)

    def official(self, source):
        self.assertEqual(source, CTX["source"])
        return CTX, self.pool, self.tools

    def call(self, *extra, args=None, error=None):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(["apply" if "--approve" in extra else "preview",
                         *(args or self.repo), *extra], official=self.official)
        self.assertEqual(code, int(error is not None), err.getvalue() or out.getvalue())
        if error is not None:
            self.assertIn(error, err.getvalue() + out.getvalue())
        return json.loads(out.getvalue()) if out.getvalue() else err.getvalue()

    def test_latest_preserves_shared_and_transitive(self):
        self.pool.extend([package("a", 2, {"b": V1}), package("a", 10, {"b": V1}),
                          package("b", 2), package("c", 2), package("d", 2)])
        plan = self.call()
        self.assertEqual(list(plan["changes"]), ["module:a"])
        self.call("--approve", plan["approval"])
        self.assertEqual({p["name"]: p["version"] for p in managed.read(self.home)["lock"]["packages"]},
                         dict(a="2026.1228.10", b="2026.1228.1", c="2026.1228.1", d="2026.1228.1"))
        self.assertEqual((self.home / ".agents/modules/a/run").read_text(), "10")

        c = self.home / ".agents/modules/c/run"
        self.assertEqual(subprocess.check_output([sys.executable, "-IB", c], cwd=self.home), b"1:1:1\n")

    def test_conflict_then_joint_requires_explicit_roots(self):
        before = managed.read(self.home)
        baseline = home_snapshot(self.home)
        self.pool.extend([package("a", 2, {"b": V2}), package("b", 2, {"d": V1}, "2.0.0")])
        self.assertIn("module:c -> module:b", self.call(error="module:a -> module:b"))
        self.assertEqual(home_snapshot(self.home), baseline)
        self.pool.append(package("c", 2, {"b": V2}))
        plan = self.call()
        self.assertEqual(plan["joint"], ["module:c"])
        self.assertEqual(set(plan["changes"]), {"module:a", "module:b", "module:c"})
        self.assertIn(V1, plan["changes"]["module:c"]["reason"])
        self.assertEqual(home_snapshot(self.home), baseline)
        self.call("--approve", plan["approval"], error="联合")
        self.assertEqual(home_snapshot(self.home), baseline)
        self.assertEqual(managed.read(self.home), before)
        self.call("--approve", plan["approval"], "--joint", "module:c")
        self.assertEqual((self.home / ".agents/modules/c/run").read_text(), "2")

    def test_skill_cli_comes_from_zip_and_evidence_is_rechecked(self):
        from dataclasses import replace
        skill = b"---\nname: demo\n---\n"
        self.pool.append(package("demo", skill=skill))
        self.install("skill", "demo")
        updated = package("demo", 2, skill=b'---\nname: demo\ncli: {tool: "[1.0.0, 2.0.0)"}\n---\n')
        self.pool.append(replace(updated, skill_md=None))
        self.tools.append(v2.CliCandidate(**CTX, name="tool", version="1.1.0", artifact=b'print(42)'))
        self.repo[-1] = "skill:demo"
        plan = self.call()
        self.pool[-1] = replace(updated, skill_md=skill)
        self.call("--approve", plan["approval"], error="SKILL.md")
        self.pool[-1] = updated
        self.call("--approve", plan["approval"])
        tool = managed.cli_path(self.home, "demo", "tool")
        self.assertEqual(subprocess.check_output([tool]), b"42\n")

    def external(self, code=2):
        from hashlib import sha256
        self.external_home = self.home / "external"
        self.external_home.mkdir()
        self.target = self.external_home / "demo"
        self.target.write_text("old")
        (self.external_home / "record").write_text("old")
        self.cli = self.home / "cli"
        self.cli.write_text("#!/bin/sh\necho called >>calls\nprintf '%%s\\n' \"$@\"\nprintf new >demo\necho detail >&2\n[ %d = 0 ] && printf new >record\nexit %d\n" % (code, code))
        self.cli.chmod(0o755)
        self.evidence = self.home / "verified.json"
        self.evidence.write_text(json.dumps(dict(
            source="ecosystem", store=str(self.external_home), operation="upgrade",
            cli_sha256=sha256(self.cli.read_bytes()).hexdigest(), argv=["upgrade", "--source", "ecosystem", "demo@2"],
            packages={"demo": dict(installed="1", candidate="2",
                                   baseline=dict.fromkeys(["demo", "record"], sha256(b"old").hexdigest()),
                                   expected=dict.fromkeys(["demo", "record"], sha256(b"new").hexdigest()))})))
        return ["--source-kind", "third-party", "--source", "ecosystem", "--store",
                str(self.external_home), "--packages", "demo", "--cli", str(self.cli),
                "--evidence", str(self.evidence)]

    def test_external_mismatched_action_never_calls_cli(self):
        args = self.external(0)
        approval = self.call(args=args)["approval"]
        data = json.loads(self.evidence.read_bytes())
        for argv in (
            ["upgrade", "--source", "other", "demo@2"],
            ["upgrade", "--source", "ecosystem", "other@2"],
            ["upgrade", "--source", "ecosystem", "demo@9"],
            ["upgrade", "--source", "ecosystem", "demo@2", "--force"],
            ["other@9"],
        ):
            with self.subTest(argv=argv):
                data["argv"] = argv
                self.evidence.write_text(json.dumps(data))
                self.call(args=args, error="CLI 参数")
                self.call("--approve", approval, args=args, error="CLI 参数")
                self.assertFalse((self.external_home / "calls").exists())
                self.assertEqual(self.target.read_text(), "old")

    def test_partial_failure_keeps_both_sites_and_stops(self):
        self.pool.append(package("a", 2, {"b": V1}))
        approval = self.call()["approval"]
        self.call("--approve", approval)
        before = managed.read(self.home)
        args = self.external()
        plan = self.call(args=args)
        self.call("--approve", approval, args=args, error="批准")
        self.assertFalse((self.external_home / "calls").exists())
        result = self.call("--approve", plan["approval"], args=args, error="stopped")
        self.assertTrue(result["written"])
        self.assertEqual(result["returncode"], 2)
        self.assertEqual(result["mismatches"], ["record"])
        self.assertEqual((self.external_home / "record").read_text(), "old")
        self.assertIn("detail", result["stderr"])
        self.assertEqual(result["external_effects"], "未核实")
        self.assertNotEqual(result["before"]["demo"], result["after"]["demo"])
        self.assertEqual(self.target.read_text(), "new")
        self.assertEqual((self.external_home / "calls").read_text(), "called\n")
        self.assertEqual(managed.read(self.home), before)
        self.assertEqual((self.home / ".agents/modules/a/run").read_text(), "2")

    def test_new_root_and_missing_source_stop_before_changes(self):
        before = managed.read(self.home)
        self.call(args=[*self.repo[:-1], "b"], error="agent-install")
        self.call(args=[*self.repo[:-1], "unknown"], error="agent-install")
        self.call(args=[*self.repo[:2], *self.repo[4:]], error="来源")
        self.assertEqual(managed.read(self.home), before)

    def test_external_success_and_stale_evidence(self):
        args = self.external(0)
        self.call(args=args[:-2], error="证据")
        plan = self.call(args=args)
        self.target.write_text("edit")
        self.assertEqual(self.call(args=args)["protected"], ["demo"])
        self.call("--approve", plan["approval"], args=args, error="差异")
        self.assertEqual(self.target.read_text(), "edit")
        self.target.write_text("old")
        plan = self.call(args=args)
        self.call("--approve", plan["approval"], args=[*args, "--source", "other"], error="来源")
        self.assertFalse((self.external_home / "calls").exists())
        result = self.call("--approve", plan["approval"], args=args)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["stdout"].splitlines(), ["upgrade", "--source", "ecosystem", "demo@2"])
        self.assertEqual(self.target.read_text(), "new")

    def test_lock_pins_older_release_and_rejects_corruption(self):
        self.pool.append(package("a", 2, {"b": V1}))
        plan = v2.solve({}, self.pool, **CTX, installed=managed.read(self.home)["lock"],
                        upgrade=[("module", "a")])
        path = self.home / "approved.lock"
        path.write_bytes(v2.dump_lock(plan.lock))
        self.pool.append(package("a", 3, {"b": V1}))
        args = [*self.repo, "--lock", str(path)]
        approval = self.call(args=args)["approval"]
        path.write_bytes(b"{}")
        self.call("--approve", approval, args=args, error="锁")
        self.assertEqual((self.home / ".agents/modules/a/run").read_text(), "1")
        path.write_bytes(v2.dump_lock(plan.lock))
        self.call("--approve", approval, args=args)
        self.assertEqual((self.home / ".agents/modules/a/run").read_text(), "2")

    def test_lock_alone_identifies_upgrade_without_source_override(self):
        self.pool.append(package("a", 2, {"b": V1}))
        path = self.home / "exact.lock"
        path.write_bytes(v2.dump_lock(v2.solve({}, self.pool, **CTX,
                         installed=managed.read(self.home)["lock"], upgrade=[("module", "a")]).lock))
        args = ["--source-kind", "repo", "--store", str(self.home), "--lock", str(path)]
        plan = self.call(args=args)
        self.assertEqual(set(plan["changes"]), {"module:a"})
        self.call("--approve", plan["approval"], args=args)

    def test_zero_exit_with_unexpected_files_stops(self):
        args = self.external(0)
        data = json.loads(self.evidence.read_bytes())
        data["packages"]["demo"]["expected"]["demo"] = "0" * 64
        self.evidence.write_text(json.dumps(data))
        result = self.call("--approve", self.call(args=args)["approval"], args=args, error="stopped")
        self.assertEqual(result["returncode"], 0)
        self.assertEqual(self.target.read_text(), "new")

    def test_source_and_target_drift_invalidate_preview(self):
        self.pool.append(package("a", 2, {"b": V1}))
        plan = self.call()
        self.assertEqual(plan["source"], CTX["source"])
        self.assertEqual(plan["snapshot"], CTX["snapshot"])
        self.pool.append(package("a", 3, {"b": V1}))
        self.call("--approve", plan["approval"], error="计划")
        path = self.home / ".agents/modules/a/run"
        path.write_text("local")
        protected = self.call()
        self.assertIn(".agents/modules/a/run", protected["protected"])
        self.call("--approve", protected["approval"], error="拒绝覆盖")
        self.assertEqual(path.read_text(), "local")

    def test_external_changed_tool_rejected(self):
        args = self.external()
        plan = self.call(args=args)
        self.cli.write_text("#!/bin/sh\nexit 0\n")
        self.call("--approve", plan["approval"], args=args, error="CLI")
        self.assertFalse((self.external_home / "calls").exists())

    def test_pending_transaction_blocks_external_delegation(self):
        args = self.external(0)
        approval = self.call(args=args)["approval"]
        (self.external_home / ".filesystem-transaction").mkdir()
        self.call("--approve", approval, args=args, error="未完成事务")
        self.assertFalse((self.external_home / "calls").exists())
