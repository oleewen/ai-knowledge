"""I01 / I02 · 从本地 Git 发行记录按锁安装并升级。"""
from importlib import import_module
import json
import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

# 只复用发行夹具，避免 unittest 重收包内用例。
release_fixture = import_module("skills.agent-publish.tests.test_official")
V1 = release_fixture.V1
commit = release_fixture.commit
package = release_fixture.package
publish = release_fixture.publish


def command(skill, action, *args, fail=False):
    scripts = {
        "install": "agent-install/scripts/install.py",
        "upgrade": "agent-upgrade/scripts/upgrade.py",
    }
    return release_fixture.run_cli(release_fixture.SKILLS / scripts[skill], action, *args, fail=fail)


def apply_command(skill, args):
    plan = command(skill, "preview", *args)
    return command(skill, "apply", *args, "--approve", plan["approval"])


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


class OfficialDistribution(release_fixture.ReleaseFixture, unittest.TestCase):
    def test_exact_install_and_upgrade(self):
        release, tmp_path = self.release, self.repo.parent
        repo, origin, record = release
        first = publish(release)
        home = tmp_path / "home"
        home.mkdir()
        lock = origin / "releases" / V1 / "manifest.lock"
        install = ("--home", home, "--lock", lock)
        assert apply_command("install", install)["lock"] == first["lock"]
        assert (home / ".agents/manifest.lock").read_bytes() == lock.read_bytes()
        entry = home / ".agents/skills/demo/SKILL.md"
        assert entry.read_bytes() == (repo / "agent/skills/demo/SKILL.md").read_bytes()
        assert command("install", "preview", *install, "--packages", "other", fail=True)
        for i, contract in [(2, "1.5.0"), (3, "2.0.0")]:
            number = f"2026.1228.{i}"
            package(repo, number, contract)
            commit(repo)
            record.write_text(json.dumps(dict(version=number, roots={"skill:demo": None},
                                              acceptance="agent/dev/test_bundle.py")))
            publish(release)
        other = tmp_path / "old"
        other.mkdir()
        apply_command("install", ("--home", other, "--version", V1))
        assert (other / ".agents/manifest.lock").read_bytes() == lock.read_bytes()
        source = ("--source-kind", "repo", "--source", first["source"], "--packages", "demo")
        for installed in (home, other):
            entry = installed / ".agents/skills/demo/SKILL.md"
            assert V1 in entry.read_text()
            result = apply_command("upgrade", ("--store", installed, *source))
            assert result["lock"]["packages"][0]["version"] == "2026.1228.2"
            assert "2026.1228.2" in entry.read_text()
            assert json.loads((installed / ".agents/manifest.lock").read_bytes()) == result["lock"]
            assert result["lock"]["source"] == first["source"]
        upgraded = home / ".agents/manifest.lock"
        assert (other / ".agents/manifest.lock").read_bytes() == upgraded.read_bytes()
        restored = tmp_path / "restored"
        restored.mkdir()
        invalid = tmp_path / "wrong.lock"
        changed = json.loads(upgraded.read_bytes())
        changed["roots"][0]["constraint"] = None
        invalid.write_text(json.dumps(changed, sort_keys=True, separators=(",", ":")) + "\n")
        assert command("install", "preview", "--home", restored, "--lock", invalid, fail=True)
        assert command("install", "preview", "--home", restored, "--lock", upgraded,
                       "--version", V1, fail=True)
        changed = json.loads(upgraded.read_bytes())
        changed["packages"][0]["artifact_sha256"] = "0" * 64
        invalid.write_text(json.dumps(changed, sort_keys=True, separators=(",", ":")) + "\n")
        assert command("install", "preview", "--home", restored, "--lock", invalid, fail=True)
        assert not list(restored.iterdir())
        (origin / "README").write_text("later revision")
        commit(origin)
        apply_command("install", ("--home", restored, "--lock", upgraded))
        assert (restored / ".agents/manifest.lock").read_bytes() == upgraded.read_bytes()
        assert (restored / ".agents/skills/demo/SKILL.md").read_bytes() == entry.read_bytes()
        empty = tmp_path / "empty"
        empty.mkdir()
        args = ("--home", empty, "--lock", lock)
        approval = command("install", "preview", *args)["approval"]
        pending = tmp_path / "pending"
        pending.mkdir()
        apply_command("install", ("--home", pending, "--version", V1))
        request = ("--store", pending, *source)
        pending_approval = command("upgrade", "preview", *request)["approval"]
        (lock.parent / "demo").write_bytes(b"corrupt")
        commit(origin)
        assert "摘要" in command("install", "apply", *args, "--approve", approval, fail=True)
        assert not list(empty.iterdir())
        for action, target, extra in (
            ("preview", other, ()),
            ("apply", pending, ("--approve", pending_approval)),
        ):
            trace = tmp_path / f"{action}-git.jsonl"
            before = home_snapshot(target)
            with patch.dict(os.environ, GIT_TRACE2_EVENT=str(trace), GIT_ALLOW_PROTOCOL=""):
                error = command("upgrade", action, "--store", target, *source, *extra, fail=True)
            self.assertIn("摘要", error)
            self.assertEqual(home_snapshot(target), before)
            events = [json.loads(line) for line in trace.read_text().splitlines()]
            repos = {Path(e["worktree"]).resolve() for e in events if e["event"] == "def_repo"}
            assert repos == {origin.resolve()}
            commands = {e["name"] for e in events if e["event"] == "cmd_name"}
            assert commands.isdisjoint({"fetch", "clone", "pull", "ls-remote"})
        os.environ["AGENT_OFFICIAL_GIT"] = str(tmp_path / "absent")
        assert command("install", "preview", *args, fail=True)
        assert not list(empty.iterdir())

    def test_reuses_unchanged_dependency_and_cli(self):
        repo, origin, record = self.release
        root = repo / "agent/skills/demo"
        manifest = root / "manifest.yaml"
        dep = repo / "agent/modules/common"
        dep.mkdir(parents=True)
        (dep / "run").write_text("module")
        (dep / "manifest.yaml").write_text(json.dumps(dict(
            schema=2, kind="module", name="common", version=V1, contract="1.0.0",
            exports={"run": "run"}, distribution={"include": ["manifest.yaml", "run"]})))
        cli = repo / "agent/cli/demo-cli/1.0.0"
        cli.parent.mkdir(parents=True)
        cli.write_text("print(42)")
        doc = root / "SKILL.md"
        doc.write_text('---\nname: demo\ncli: {demo-cli: "[1.0.0, 2.0.0)"}\n---\nrun')
        data = dict(json.loads(manifest.read_bytes()), dependencies={"common": "[1.0.0, 2.0.0)"})
        manifest.write_text(json.dumps(data))
        request = dict(json.loads(record.read_bytes()), cli={"demo-cli": "1.0.0"})
        record.write_text(json.dumps(request))
        commit(repo)
        first = publish(self.release)
        assert len(first["releases"]) == 2
        new = "2026.1228.2"
        manifest.write_text(json.dumps(dict(data, version=new)))
        record.write_text(json.dumps(dict(request, version=new)))
        commit(repo)
        assert not publish(self.release, apply=False)["releases"]
        doc.write_text(doc.read_text() + " changed")
        commit(repo)
        second = publish(self.release)
        assert [r["name"] for r in second["releases"]] == ["demo"]
        home = repo.parent / "target"
        home.mkdir()
        lock = origin / "releases" / new / "manifest.lock"
        apply_command("install", ("--home", home, "--lock", lock))
        from modules.platform.distribution.installation import managed
        assert subprocess.check_output([managed.cli_path(home, "demo", "demo-cli")]) == b"42\n"
        assert (home / ".agents/modules/common/run").read_text() == "module"

    def test_changed_checkout_and_mismatched_index_fail_closed(self):
        repo, origin, record = self.release
        publish(self.release)
        home = repo.parent / "target"
        home.mkdir()
        args = ("--home", home, "--version", V1)
        path = origin / "releases" / V1 / "index.json"
        path.write_text(json.dumps(dict(json.loads(path.read_bytes()), lock_sha256="0" * 64)))
        assert command("install", "preview", *args, fail=True)
        commit(origin)
        assert command("install", "preview", *args, fail=True)
        assert not list(home.iterdir())
