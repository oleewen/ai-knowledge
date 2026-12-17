"""增量任务 7：agent-publish 与按已发行组合锁复现。"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DIST = ROOT / "agent/modules/platform/distribution/src"
sys.path.insert(0, str(DIST))
from install_plan import build_install_plan, write_lock  # noqa: E402
from release import release_plan  # noqa: E402

SKILL = ROOT / "agent/skills/agent-publish"
INSTALLER = ROOT / "agent/skills/agent-install/scripts/agent-install.sh"


def bash5():
    for p in ("/opt/homebrew/bin/bash", "/usr/local/bin/bash", shutil.which("bash") or ""):
        if p and Path(p).is_file() and subprocess.run([p, "-c", "(( BASH_VERSINFO[0] >= 5 ))"], capture_output=True).returncode == 0:
            return p
    raise AssertionError("缺少 Bash 5+")


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def manifest(name: str, version: str, deps=None) -> str:
    lines = ["kind: module", f"name: {name}", f'version: "{version}"']
    if deps is not None:
        lines.append("dependencies:")
        for k, v in deps.items(): lines.append(f'  {k}: "{v}"')
    return "\n".join(lines) + "\n"


class Task7AgentPublishTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="task7-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.catalog = self.root / "catalog"
        write(self.catalog / "modules/a/manifest.yaml", manifest("a", "2026.12.17.1"))
        write(self.catalog / "modules/a/src/a.txt", "a\n")
        write(self.catalog / "modules/b/manifest.yaml", manifest("b", "2026.12.17.2", {"a": ">=2026.12.01.1,<2027.01.01.1"}))
        write(self.catalog / "modules/b/src/b.txt", "b\n")

    def test_agent_publish_skill_declares_scope_manifest_artifact_and_git_tag(self):
        self.assertTrue((SKILL / "SKILL.md").is_file())
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        for marker in ("运行清单", "入口", "验收", "仅发布有变化的包", "Tag", "SHA-256", "releases/", "不将知识库发布", "第三方技能更新"):
            self.assertIn(marker, text)
        for rel in ("references/workflow.md", "references/gates.md", "agents/openai.yaml", "agents/grader.md", "evals/evals.json"):
            self.assertTrue((SKILL / rel).is_file(), rel)

    def test_release_plan_keeps_tag_artifact_format_and_only_changed_packages(self):
        plan = release_plan(
            {"packages": {"a": {"version": "2026.12.17.1", "digest": hashlib.sha256((self.catalog / "modules/a/manifest.yaml").read_bytes()).hexdigest()}}},
            {"roots": ["b"], "manifests": self.catalog},
        )
        self.assertEqual(plan["combination"], ["a", "b"])
        self.assertEqual([item["name"] for item in plan["releases"]], ["b"])
        self.assertEqual(plan["releases"][0]["tag"], "modules/b/v2026.12.17.2")
        self.assertEqual(plan["releases"][0]["artifact"], "releases/2026.12.17.2/b")
        self.assertEqual(len(plan["releases"][0]["digest"]), 64)

    def test_release_reproduce_requires_exact_version_and_digest(self):
        install_plan = build_install_plan(self.catalog, ["b"], target="/target")
        lock_path = self.root / "manifest.lock"
        write(lock_path, write_lock([
            {"kind": p["kind"], "name": p["name"], "version": p["version"],
             "digest": p["artifact_digest"], "manifest_digest": p["manifest_digest"]}
            for p in install_plan["packages"]
        ]))
        home = self.root / "home"
        env = dict(os.environ, HOME=str(home), PATH="/opt/homebrew/bin:/usr/bin:" + os.environ.get("PATH", ""))
        result = subprocess.run(
            [bash5(), str(INSTALLER), "--meta", str(self.catalog), "--packages", "b", "--lock", str(lock_path),
             "--target", str(home), "--agents=codex", "--workspace", str(home / "ws")],
            capture_output=True, text=True, env=env,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((home / ".agents/manifest.lock").is_file())
        self.assertTrue((home / ".agents/modules/b/src/b.txt").is_file())
        # lock mismatch must be zero-write
        bad_lock = self.root / "bad.lock"
        text = lock_path.read_text().replace(install_plan["packages"][-1]["artifact_digest"], "0" * 64)
        write(bad_lock, text)
        home2 = self.root / "home2"
        before = sorted(str(p.relative_to(home2)) for p in home2.rglob("*")) if home2.exists() else []
        result = subprocess.run(
            [bash5(), str(INSTALLER), "--meta", str(self.catalog), "--packages", "b", "--lock", str(bad_lock),
             "--target", str(home2), "--agents=codex", "--workspace", str(home2 / "ws")],
            capture_output=True, text=True, env=env,
        )
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(sorted(str(p.relative_to(home2)) for p in home2.rglob("*")) if home2.exists() else [], before)

    def test_publish_record_requires_verified_combination_and_acceptance_scope(self):
        # Skill and script expose a record writer that rejects unverified or mismatched combinations.
        record_script = SKILL / "scripts/agent-publish.py"
        self.assertTrue(record_script.is_file())
        output = self.root / "releases/2026.12.17.1"
        plan = build_install_plan(self.catalog, ["a"], target="/target")
        record = {
            "version": "2026.12.17.1",
            "combination": ["a"],
            "lock": [{"kind": p["kind"], "name": p["name"], "version": p["version"], "digest": p["artifact_digest"]} for p in plan["packages"]],
            "artifacts": {p["name"]: p["artifact_digest"] for p in plan["packages"]},
            "acceptance": ["combo"],
        }
        (self.root / "record.json").write_text(json.dumps(record), encoding="utf-8")
        result = subprocess.run([sys.executable, "-B", str(record_script), "plan", "--record", str(self.root / "record.json"), "--output", str(output)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((output / "manifest.lock").is_file())
        self.assertTrue((output / "checksums.sha256").is_file())
        self.assertTrue((output / "compatibility.yaml").is_file())
        bad = dict(record, acceptance=[])
        (self.root / "bad.json").write_text(json.dumps(bad), encoding="utf-8")
        bad_result = subprocess.run([sys.executable, "-B", str(record_script), "plan", "--record", str(self.root / "bad.json"), "--output", str(self.root / "bad-out")], capture_output=True, text=True)
        self.assertNotEqual(bad_result.returncode, 0)
        resolved = {
            "packages": [{"name": p["name"], "version": p["version"], "digest": p["artifact_digest"]} for p in plan["packages"]]
        }
        (self.root / "resolved.json").write_text(json.dumps(resolved), encoding="utf-8")
        inherited = subprocess.run([sys.executable, "-B", str(record_script), "inherit", "--record", str(self.root / "record.json"), "--resolve", str(self.root / "resolved.json")], capture_output=True, text=True)
        self.assertEqual(inherited.returncode, 0, inherited.stdout + inherited.stderr)
        self.assertIn("inherited", inherited.stdout)
        changed = json.loads(json.dumps(resolved)); changed["packages"][0]["digest"] = "0" * 64
        (self.root / "changed.json").write_text(json.dumps(changed), encoding="utf-8")
        rejected = subprocess.run([sys.executable, "-B", str(record_script), "inherit", "--record", str(self.root / "record.json"), "--resolve", str(self.root / "changed.json")], capture_output=True, text=True)
        self.assertNotEqual(rejected.returncode, 0)


if __name__ == "__main__":
    unittest.main()
