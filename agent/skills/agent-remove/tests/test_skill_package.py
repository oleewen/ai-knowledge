"""agent-remove package contract and shared dependency retention."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "remove.py"


sys.path.insert(0, str(AGENT))
from modules.platform.distribution.installation import managed  # noqa: E402


def install(home, skills=("a",)):
    from modules.platform.distribution.resolution import v2

    catalog = home / "catalog"
    catalog.mkdir()
    context = dict(source="catalog", snapshot="abc123", platform="darwin-arm64")
    roots = {("module", "b"): None}
    pool = []
    for kind, name in [("module", "b"), *(("skill", s) for s in skills)]:
        skill = kind == "skill"
        entry = "SKILL.md" if skill else "run"
        if skill:
            roots["skill", name] = None
        md = f'---\nname: {name}\ncli: {{demo: "[1.0.0, 2.0.0)"}}\n---\n'.encode()
        manifest = dict(schema=2, kind=kind, name=name,
                        version="2026.1228.1", contract="1.0.0", exports={"api": entry},
                        dependencies={"b": "[1.0.0, 2.0.0)"} if skill else {},
                        distribution={"include": ["manifest.yaml", entry]})
        artifact = catalog / f"{kind}-{name}"
        artifact.write_bytes(md if skill else b"module")
        pool.append(v2.Candidate(**context, manifest=json.dumps(manifest).encode(),
                                 artifact=artifact.read_bytes(), skill_md=md if skill else None))
    tools = (v2.CliCandidate(**context, name="demo", version="1.0.0", artifact=b"print(1)"),)
    plan = v2.solve(roots, pool, cli=tools, **context)

    def unpack(item):
        entry = "SKILL.md" if item.skill_md else "run"
        return {"manifest.yaml": item.manifest, entry: item.artifact}

    source = managed.Source(plan, pool, unpack, ides=("codex", "cursor"),
                            cli=tools, unpack_cli=managed.python_cli)
    managed.apply(home, source, managed.preview(home, source).digest)
    catalog.rename(home / "offline")


# Deny sockets, external commands and access to the original catalog in the CLI process.
OFFLINE = """
import runpy, sys
sys.argv = sys.argv[1:]
catalog = sys.argv[sys.argv.index('--home') + 1] + '/catalog'
def audit(event, args):
    if fail_cleanup and event == 'os.rename' and str(args[0]).endswith('/cli/demo/1.0.0'):
        raise PermissionError('busy')
    if event.startswith(('socket.', 'subprocess.', 'os.exec', 'os.spawn', 'os.system')) or (
            event in ('open', 'os.listdir', 'os.scandir') and str(args[0]).startswith(catalog)):
        raise SystemExit(91)
sys.addaudithook(audit)
runpy.run_path(sys.argv[0], run_name='__main__')
"""


def remove(home, names, approval=None, error=None, fail_cleanup=False):
    args = ["preview"] if approval is None else ["apply", "--approve", approval]
    result = subprocess.run(
        [sys.executable, "-IB", "-c", f"fail_cleanup={fail_cleanup}\n" + OFFLINE,
         str(SCRIPT), *args,
         "--home", str(home), "--packages", names],
        capture_output=True, text=True, cwd=home,
    )
    if error:
        assert result.returncode == 1 and error in result.stderr, result
        return
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


class AgentRemovePackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "agent-remove"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("共享", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("modules.platform.distribution", text)
        self.assertNotIn("def preview", text)

    def test_offline_remove_shared_root_then_last_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            install(home)
            before = managed.read(home)
            cli = managed.cli_path(home, "a", "demo")
            plan = remove(home, "b")
            self.assertEqual(plan["removed_roots"], ["module:b"])
            self.assertEqual(plan["removed"], [])
            self.assertEqual(set(plan["changes"]), {managed.LOCK, managed.STATE})
            self.assertEqual(managed.read(home), before)
            remove(home, "b", plan["approval"])
            after = managed.read(home)
            self.assertEqual([r["name"] for r in after["lock"]["roots"]], ["a"])
            self.assertEqual(before["lock"]["packages"], after["lock"]["packages"])
            self.assertEqual(before["links"], after["links"])
            self.assertEqual(cli, managed.cli_path(home, "a", "demo"))
            self.assertTrue(cli.is_file())
            remove(home, "b", error="显式根")
            for link in after["links"]:
                self.assertTrue((home / link).exists())
            plan = remove(home, "a")
            remove(home, "a", plan["approval"])
            for link in after["links"]:
                self.assertFalse((home / link).is_symlink())
            for path in (managed.LOCK, managed.STATE, ".agents/modules/b/run",
                         ".agents/skills/a/SKILL.md", ".agents/cli/demo/1.0.0"):
                self.assertFalse((home / path).exists(), path)

    def test_shared_dependency_and_cli_survive_with_other_ide_and_local_edits(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            install(home, ("a", "c"))
            cli = managed.cli_path(home, "c", "demo")
            missing = ".agents/skills/a/manifest.yaml"
            (home / missing).rename(home / "missing")
            edits = {".agents/skills/a/SKILL.md": b"manual",
                     ".agents/skills/a/private": b"unknown",
                     ".agents/skills/a/plugin": b"third party"}
            for path, content in edits.items():
                (home / path).write_bytes(content)
            foreign = home / ".other/skills/a"
            foreign.parent.mkdir(parents=True)
            foreign.write_bytes(b"other IDE")
            plan = remove(home, "skill:a,module:b")
            result = remove(home, "skill:a,module:b", plan["approval"])
            for report in (plan, result):
                self.assertEqual(report["removed"], ["a"])
                self.assertEqual(report["retained"], ["b", "c"])
                self.assertNotIn(missing, report["changes"])
                for path in edits:
                    self.assertTrue(report["protected"][path])
            for path, content in edits.items():
                self.assertEqual((home / path).read_bytes(), content)
            self.assertEqual(foreign.read_bytes(), b"other IDE")
            self.assertTrue((home / ".cursor/skills/c/SKILL.md").is_file())
            self.assertTrue((home / ".cursor/modules/b/run").is_file())
            self.assertEqual(cli, managed.cli_path(home, "c", "demo"))
            self.assertTrue(cli.is_file())
            cli.write_bytes(b"custom")
            plan = remove(home, "c")
            result = remove(home, "c", plan["approval"])
            self.assertIn(str(cli.relative_to(home)), result["protected"])
            self.assertEqual(cli.read_bytes(), b"custom")
            self.assertTrue((cli.parent.parent / "app.pyz").exists())

    def test_only_names_shared_by_skill_and_module_get_type_prefixes(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            install(home, ("a", "b", "c"))
            plan = remove(home, "a,skill:b")
            result = remove(home, "a,skill:b", plan["approval"])
            for report in (plan, result):
                self.assertEqual(report["removed"], ["a", "skill:b"])
                self.assertEqual(report["retained"], ["c", "module:b"])

    def test_stale_approval_preserves_records_and_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            install(home)
            before = managed.read(home)
            plan = remove(home, "a,b")
            edited = home / ".agents/modules/b/run"
            edited.write_bytes(b"manual")
            remove(home, "a,b", plan["approval"], error="计划已变化")
            self.assertEqual(managed.read(home), before)
            self.assertTrue(managed.cli_path(home, "a", "demo").exists())
            self.assertEqual(edited.read_bytes(), b"manual")

    def test_cleanup_failure_reports_residual_after_committed_removal(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            install(home)
            cli = managed.cli_path(home, "a", "demo")
            plan = remove(home, "a,b")
            self.assertEqual(plan["retire"], [".agents/cli/demo/1.0.0/.venv/"])
            result = remove(home, "a,b", plan["approval"], fail_cleanup=True)
            self.assertIn("busy", result["residuals"][plan["retire"][0]])
            self.assertIsNone(managed.read(home))
            self.assertTrue(cli.exists())

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "agent-remove" for item in samples["samples"]))
        self.assertIn("agent-install", {item["expect"] for item in samples["samples"]})
        self.assertNotIn("agent-repair", {item["expect"] for item in samples["samples"]})


if __name__ == "__main__":
    unittest.main()
