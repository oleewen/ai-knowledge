"""I04 / I01 / I02 with committed local Git snapshots."""
import json
import os
from pathlib import Path
import subprocess
import sys

import unittest
from unittest.mock import patch

SKILLS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SKILLS.parent))

from dev.testing.tests.test_regression import TinyCheckout

from modules.platform.distribution.installation import artifacts

V1 = "2026.1228.1"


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


def git(root, *args):
    return subprocess.check_output(["git", "-C", root, "-c", "user.name=Fixture",
                                    "-c", "user.email=test@example.org", *args], text=True).strip()


def commit(root):
    git(root, "add", ".")
    git(root, "commit", "-qm", "fixture")


def package(repo, version=V1, contract="1.0.0"):
    path = repo / "agent/skills/demo"
    path.mkdir(parents=True, exist_ok=True)
    (path / "SKILL.md").write_text(f"---\nname: demo\n---\n{version}\n")
    (path / "manifest.yaml").write_text(json.dumps(dict(
        schema=2, kind="skill", name="demo", version=version, contract=contract,
        exports={"entry": "SKILL.md"}, distribution={"include": ["manifest.yaml", "SKILL.md"]})))
    return path


def command(skill, action, *args, fail=False):
    script = SKILLS / ("agent-" + skill) / "scripts" / (skill + ".py")
    result = subprocess.run([sys.executable, "-IB", script, action, *args],
                            capture_output=True, text=True)
    if fail:
        assert result.returncode, result.stdout
        return result.stderr
    assert not result.returncode, result.stderr
    return json.loads(result.stdout)


def publish(release, *, apply=True):
    repo, origin, record = release
    args = ("--meta", repo, "--record", record, "--output", origin / "releases")
    plan = command("publish", "preview", *args)
    if apply:
        result = command("publish", "apply", *args, "--approve", plan["approval"])
        assert result["lock"] == plan["lock"]
        if result["releases"]:
            commit(origin)
    return plan


def apply_command(skill, args):
    plan = command(skill, "preview", *args)
    return command(skill, "apply", *args, "--approve", plan["approval"])


class Official(TinyCheckout, unittest.TestCase):
    def setUp(self):
        super().setUp()
        repo, tmp_path = self.repo, self.repo.parent
        origin = tmp_path / "origin"
        origin.mkdir()
        for root in (repo, origin):
            git(root, "init", "-q")
            (root / ".gitignore").write_text(".agent-regression/\n")
            commit(root)
        (repo / "agent/dev/test_bundle.py").write_text(
            'import unittest\nfrom pathlib import Path\nclass Bundle(unittest.TestCase):\n'
            '    def test_entry(self): self.assertIn("name: demo", '
            '(Path.home() / ".agents/skills/demo/SKILL.md").read_text())\n')
        os.environ["AGENT_OFFICIAL_GIT"] = str(origin)
        package(repo)
        commit(repo)
        record = tmp_path / "record.json"
        record.write_text(json.dumps(dict(version=V1, roots={"skill:demo": "[1.0.0, 2.0.0)"},
                                          acceptance="agent/dev/test_bundle.py")))
        self.release = repo, origin, record

    def test_unrelated_suite_cannot_certify_bundle(self):
        repo, origin, record = self.release
        request = json.loads(record.read_bytes())
        request["acceptance"] = "agent/dev/integration/test_example.py"
        record.write_text(json.dumps(request))
        plan = publish(self.release, apply=False)
        args = ("--meta", repo, "--record", record, "--output", origin / "releases")
        assert "组合验收" in command("publish", "apply", *args, "--approve", plan["approval"], fail=True)
        assert not (origin / "releases").exists()

    def assert_unrelated_rejected(self, body):
        repo, origin, record = self.release
        (repo / "agent/dev/test_bundle.py").write_text(
            'import unittest\nfrom pathlib import Path\nclass Bundle(unittest.TestCase):\n'
            '    def test_entry(self):\n' + body)
        commit(repo)
        plan = publish(self.release, apply=False)
        args = ("--meta", repo, "--record", record, "--output", origin / "releases")
        error = command("publish", "apply", *args, "--approve", plan["approval"], fail=True)
        self.assertIn("组合验收", error)
        self.assertFalse((origin / "releases").exists())

    def test_control_cache_cannot_certify_bundle(self):
        self.assert_unrelated_rejected(
            '        cache = Path.home() / "cache"\n'
            '        warm = cache.exists()\n'
            '        cache.touch()\n'
            '        self.assertTrue(warm)\n')

    def test_control_scratch_cannot_certify_bundle(self):
        self.assert_unrelated_rejected(
            '        self.assertFalse(list(Path.home().glob("tmp*")))\n')

    def test_suite_must_exercise_every_root(self):
        repo, origin, record = self.release
        second = repo / "agent/skills/extra"
        second.mkdir()
        for file in (repo / "agent/skills/demo").iterdir():
            (second / file.name).write_text(file.read_text().replace("demo", "extra"))
        commit(repo)
        request = json.loads(record.read_bytes())
        request["roots"]["skill:extra"] = None
        record.write_text(json.dumps(request))
        plan = publish(self.release, apply=False)
        args = ("--meta", repo, "--record", record, "--output", origin / "releases")
        assert "extra" in command("publish", "apply", *args, "--approve", plan["approval"], fail=True)
        assert not (origin / "releases").exists()
        suite = repo / request["acceptance"]
        suite.write_text(suite.read_text() + '    def test_extra(self): self.assertIn("name: extra", '
                         '(Path.home() / ".agents/skills/extra/SKILL.md").read_text())\n')
        commit(repo)
        assert len(publish(self.release)["releases"]) == 2

    def test_fixed_build(self):
        tmp_path = self.repo.parent / 'build'
        tmp_path.mkdir()
        from modules.platform.distribution.publishing.stable import build
        git(tmp_path, "init", "-q")
        path = package(tmp_path)
        commit(tmp_path)
        first = build(tmp_path, ("skill", "demo"))
        assert artifacts.decode(first.raw)["SKILL.md"].data == (path / "SKILL.md").read_bytes()
        manifest = path / "manifest.yaml"
        manifest.write_text("# comment\n" + manifest.read_text())
        with self.assertRaisesRegex(ValueError, "提交"):
            build(tmp_path, ("skill", "demo"))
        commit(tmp_path)
        assert build(tmp_path, ("skill", "demo")) == first
        manifest.write_text(manifest.read_text().replace(V1, "2026.1228.2"))
        commit(tmp_path)
        assert build(tmp_path, ("skill", "demo")).effective == first.effective
        (path / "SKILL.md").write_text("---\nname: demo\n---\nchanged")
        commit(tmp_path)
        assert build(tmp_path, ("skill", "demo")).effective != first.effective


    def test_suite_edit_revalidates_without_republishing(self):
        repo, origin, record = self.release
        first = publish(self.release)
        previous = git(origin, "rev-parse", "HEAD")
        suite = repo / "agent/dev/test_bundle.py"
        suite.write_text(suite.read_text() + "# revised\n")
        commit(repo)
        plan = publish(self.release, apply=False)
        assert plan["scope"]["suite_sha256"] != first["scope"]["suite_sha256"]
        assert plan["lock"] == first["lock"] and not plan["releases"]
        args = ("--meta", repo, "--record", record, "--output", origin / "releases")
        result = command("publish", "apply", *args, "--approve", plan["approval"])
        old = json.loads((origin / "releases" / V1 / "index.json").read_bytes())
        assert result["evidence"]["round_id"] != old["round_id"]
        assert result["receipt"]["completed"] == []
        suite.write_text(suite.read_text().replace("name: demo", "wrong"))
        commit(repo)
        plan = publish(self.release, apply=False)
        assert "验收" in command("publish", "apply", *args, "--approve", plan["approval"], fail=True)
        assert git(origin, "rev-parse", "HEAD") == previous
        assert not git(origin, "status", "--porcelain")

    def test_local_record(self):
        release = self.release
        repo, origin, record = release
        plan = publish(release)
        assert plan["releases"][0]["tag"] == "skills/demo/v" + V1
        folder = origin / "releases" / V1
        assert json.loads((folder / "manifest.lock").read_bytes()) == plan["lock"]
        assert artifacts.decode((folder / "demo").read_bytes())
        manifest = repo / "agent/skills/demo/manifest.yaml"
        manifest.write_text("# comment\n" + manifest.read_text())
        commit(repo)
        assert publish(release)["releases"] == []
        (manifest.parent / "SKILL.md").write_text("---\nname: demo\n---\nnew")
        commit(repo)
        args = ("--meta", repo, "--record", record, "--output", origin / "releases")
        assert "同版" in command("publish", "preview", *args, fail=True)
        assert not git(origin, "status", "--porcelain")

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

    def test_separate_permissions_and_partial_receipt(self):
        import runpy
        import io
        from contextlib import redirect_stdout

        repo, origin, record = self.release
        args = ["--meta", str(repo), "--output", str(origin / "releases"), "--record", str(record)]
        plan = command("publish", "preview", *args, "--tag", "--push")
        args += ["--tag", "--push", "--approve", plan["approval"]]
        assert "Tag" in command("publish", "apply", *args, fail=True)
        args += ["--approve-tag", plan["permissions"]["tag"]]
        assert "推送" in command("publish", "apply", *args, fail=True)
        assert not (origin / "releases").exists()
        args += ["--approve-push", plan["permissions"]["push"]]
        calls = []

        def destination(action, tag, commit, source):
            calls.append(action)
            if action == "push":
                raise OSError("offline")

        main = runpy.run_path(str(SKILLS / "agent-publish/scripts/publish.py"))["main"]
        out = io.StringIO()
        with redirect_stdout(out):
            assert main(["apply", *args], destination=destination) == 1
        receipt = json.loads(out.getvalue())["receipt"]
        assert calls == ["tag", "push"]
        assert receipt["completed"] == ["record", "tag:skills/demo/v" + V1]
        assert receipt["stopped"] == "push:skills/demo/v" + V1
        assert (origin / "releases" / V1 / "index.json").is_file()
        assert not git(origin, "tag", "--list")

    def test_gate_requires_scoped_execution_and_clean_source(self):
        repo, origin, record = self.release
        args = ("--meta", repo, "--record", record, "--output", origin / "releases")
        good = json.loads(record.read_bytes())
        for value in (True, [], ["ok"], None):
            record.write_text(json.dumps(dict(good, acceptance=value)))
            assert "验收" in command("publish", "preview", *args, fail=True)
        record.write_text(json.dumps(good))
        plan = publish(self.release, apply=False)
        assert "授权" in command("publish", "apply", *args, fail=True)
        suite = repo / good["acceptance"]
        original = suite.read_text()
        suite.write_text(original.replace("name: demo", "wrong"))
        assert "提交" in command("publish", "apply", *args, "--approve", plan["approval"], fail=True)
        commit(repo)
        plan = publish(self.release, apply=False)
        assert "验收" in command("publish", "apply", *args, "--approve", plan["approval"], fail=True)
        assert not (origin / "releases").exists()
        suite.write_text(original)
        commit(repo)
        publish(self.release)
        record.write_text(json.dumps(dict(good, roots={"skill:demo": None})))
        assert "范围" in command("publish", "preview", *args, fail=True)
        assert not git(origin, "status", "--porcelain")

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
