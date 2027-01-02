import json
import subprocess

from support.stage_support import ArchiveFixture, StageCase


# Cap writes only in the CLI child. stdout/stderr are pipes.
SHORT_WRITE = """
import resource, runpy, signal, sys
signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
resource.setrlimit(resource.RLIMIT_FSIZE, (32, 32))
sys.argv.pop(0)
runpy.run_path(sys.argv[0], run_name="__main__")
"""


class StageRecovery(ArchiveFixture, StageCase):
    def cli(self, *args, data=None, short=False):
        output = self.run_cli(*args, data=json.dumps(data), expected=int(short),
                              python_args=("-c", SHORT_WRITE) if short else ())
        return json.loads(output)

    def begin(self, version, **dependencies):
        self.data = dict(stage="delivery", version=version, dependencies=dependencies,
                         result="pending", basis=[dependencies.get("archive", version)], body="已核对清单")
        task = self.cli("evidence-append", "--workspace", self.root, "--new", "demo",
                        data=self.data)["task"]
        self.args = ("--workspace", self.root, "--task", task)

    def interrupt(self, proof):
        self.cli("evidence-append", *self.args, data=dict(self.data, result="progress", basis=[proof]))
        self.done = dict(self.data, result="completed", basis=[proof], body="核实交付")
        failure = self.cli("evidence-append", *self.args, data=self.done, short=True)
        self.assertIn("暂停", failure["errors"][0]["message"])
        self.assertEqual(self.results(), ["pending", "progress"])

    def results(self):
        return [r["result"] for r in self.cli("evidence-read", *self.args)["records"]]

    def backfill(self):
        self.cli("evidence-append", *self.args, data=self.done)
        self.assertEqual(self.results(), ["pending", "progress", "completed"])

    def test_archive_then_short_write(self):
        self.begin("v1", archive=str(self.target))
        original = self.path.read_bytes()
        self.assertEqual(self.archive("--dry-run")["state"], "completed")
        self.assertFalse(self.target.exists())
        self.assertEqual(self.archive("--apply")["state"], "archived")
        self.interrupt(str(self.target))
        state = self.cli("status", self.target, "--root", self.root)
        self.assertEqual((state["state"], state["ready"]), ("archived", []))
        self.assertFalse(self.feature.exists())
        archived = self.target / self.path.relative_to(self.feature)
        self.assertEqual(archived.read_bytes(), original)
        identity = self.target.stat().st_ino
        self.backfill()
        self.assertEqual(self.target.stat().st_ino, identity)
        self.assertEqual(archived.read_bytes(), original)

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
             "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", *args],
            cwd=self.root, text=True).strip()

    def test_merge_tree_change_invalidates_archive_evidence(self):
        import os
        from unittest.mock import patch

        self.git("init", "-q", "-b", "base")
        self.git("commit", "-qm", "base", "--allow-empty")
        self.git("switch", "-qc", "candidate")
        (self.root / "implementation").write_text("new")
        self.git("add", "implementation")
        self.git("commit", "-qm", "ticket")
        source = self.git("rev-parse", "HEAD")
        self.context.pop("version")
        env = patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(self.context))
        env.start()
        self.addCleanup(env.stop)
        self.write(self.path, dict(self.evidence, version=source))
        self.archive("--dry-run")
        self.git("switch", "-q", "base")
        (self.root / "dependency").write_text("updated")
        self.git("add", "dependency")
        self.git("commit", "-qm", "dependency")
        self.git("merge", "-qm", "delivery", "candidate")
        final = self.git("rev-parse", "HEAD")
        self.assertEqual(self.git("diff", "--name-only", source, final), "dependency")
        self.archive("--apply", fail=True)
        context = dict(self.context, changed=True, impact="dependency reviewed")
        with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(context)):
            self.write(self.path, dict(self.evidence, version=final))
            self.archive("--apply", fail=True)
            self.write(self.path, dict(self.evidence, version=final, impact_analysis=context["impact"]))
            self.archive("--apply")
        self.git("merge-base", "--is-ancestor", source, "base")

    def test_merge_then_short_write(self):
        self.git("init", "-q", "-b", "base")
        self.git("commit", "-qm", "base", "--allow-empty")
        base = self.git("rev-parse", "HEAD")
        self.git("switch", "-qc", "candidate")
        self.git("commit", "-qm", "candidate", "--allow-empty")
        source = self.git("rev-parse", "HEAD")
        self.git("switch", "-q", "base")
        self.begin(source, target=base)
        self.git("merge", "--ff-only", "candidate")
        self.interrupt(source)
        self.assertEqual(self.git("rev-parse", "base"), source)
        self.git("merge-base", "--is-ancestor", source, "base")
        self.backfill()
        self.assertEqual(self.git("rev-list", "--count", "base"), "2")
        self.assertEqual(self.git("reflog", "show", "--format=%H", "base").splitlines(),
                         [source, base])

    def test_stop_before_archive(self):
        original = self.path.read_bytes()
        for outcome in ("interrupted", "failed", "declined"):
            with self.subTest(outcome=outcome):
                self.begin("v1", archive=str(self.target))
                if outcome == "failed":
                    (self.feature / "decision.md").write_text("[broken](missing.md)")
                    self.archive("--apply", fail=True)
                self.cli("evidence-append", *self.args, data=dict(self.data, result=outcome))
                self.assertEqual(self.results(), ["pending", outcome])
                self.assertEqual(self.path.read_bytes(), original)
                self.assertFalse(self.target.exists())
