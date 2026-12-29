"""I04 with committed local Git snapshots."""
import json
import os
from pathlib import Path
import subprocess
import sys

import unittest

SKILLS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SKILLS.parent))

from dev.testing.tests.test_regression import TinyCheckout

from modules.platform.distribution.installation import artifacts

V1 = "2026.1228.1"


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


def command(action, *args, fail=False):
    return run_cli(SKILLS / "agent-publish/scripts/publish.py", action, *args, fail=fail)


def run_cli(script, action, *args, fail=False):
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
    plan = command("preview", *args)
    if apply:
        result = command("apply", *args, "--approve", plan["approval"])
        assert result["lock"] == plan["lock"]
        if result["releases"]:
            commit(origin)
    return plan


class ReleaseFixture(TinyCheckout):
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


class Official(ReleaseFixture, unittest.TestCase):
    def test_unrelated_suite_cannot_certify_bundle(self):
        repo, origin, record = self.release
        request = json.loads(record.read_bytes())
        request["acceptance"] = "agent/dev/integration/test_example.py"
        record.write_text(json.dumps(request))
        plan = publish(self.release, apply=False)
        args = ("--meta", repo, "--record", record, "--output", origin / "releases")
        assert "组合验收" in command("apply", *args, "--approve", plan["approval"], fail=True)
        assert not (origin / "releases").exists()

    def assert_unrelated_rejected(self, body):
        repo, origin, record = self.release
        (repo / "agent/dev/test_bundle.py").write_text(
            'import unittest\nfrom pathlib import Path\nclass Bundle(unittest.TestCase):\n'
            '    def test_entry(self):\n' + body)
        commit(repo)
        plan = publish(self.release, apply=False)
        args = ("--meta", repo, "--record", record, "--output", origin / "releases")
        error = command("apply", *args, "--approve", plan["approval"], fail=True)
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
        assert "extra" in command("apply", *args, "--approve", plan["approval"], fail=True)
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
        result = command("apply", *args, "--approve", plan["approval"])
        old = json.loads((origin / "releases" / V1 / "index.json").read_bytes())
        assert result["evidence"]["round_id"] != old["round_id"]
        assert result["receipt"]["completed"] == []
        suite.write_text(suite.read_text().replace("name: demo", "wrong"))
        commit(repo)
        plan = publish(self.release, apply=False)
        assert "验收" in command("apply", *args, "--approve", plan["approval"], fail=True)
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
        assert "同版" in command("preview", *args, fail=True)
        assert not git(origin, "status", "--porcelain")

    def test_separate_permissions_and_partial_receipt(self):
        import runpy
        import io
        from contextlib import redirect_stdout

        repo, origin, record = self.release
        args = ["--meta", str(repo), "--output", str(origin / "releases"), "--record", str(record)]
        plan = command("preview", *args, "--tag", "--push")
        args += ["--tag", "--push", "--approve", plan["approval"]]
        assert "Tag" in command("apply", *args, fail=True)
        args += ["--approve-tag", plan["permissions"]["tag"]]
        assert "推送" in command("apply", *args, fail=True)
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
            assert "验收" in command("preview", *args, fail=True)
        record.write_text(json.dumps(good))
        plan = publish(self.release, apply=False)
        assert "授权" in command("apply", *args, fail=True)
        suite = repo / good["acceptance"]
        original = suite.read_text()
        suite.write_text(original.replace("name: demo", "wrong"))
        assert "提交" in command("apply", *args, "--approve", plan["approval"], fail=True)
        commit(repo)
        plan = publish(self.release, apply=False)
        assert "验收" in command("apply", *args, "--approve", plan["approval"], fail=True)
        assert not (origin / "releases").exists()
        suite.write_text(original)
        commit(repo)
        publish(self.release)
        record.write_text(json.dumps(dict(good, roots={"skill:demo": None})))
        assert "范围" in command("preview", *args, fail=True)
        assert not git(origin, "status", "--porcelain")
