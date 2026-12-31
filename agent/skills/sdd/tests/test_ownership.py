import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

CLI = Path(__file__).resolve().parents[1] / "scripts/sdd.py"


def version(path):
    return ["--mtime-ns", str(path.stat().st_mtime_ns),
            "--sha256", hashlib.sha256(path.read_bytes()).hexdigest()]


class Ownership(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.feature = self.root / "spec-one"
        self.other = self.root / "spec-two"
        for folder in (self.feature, self.other):
            (folder / "issues").mkdir(parents=True)
            (folder / "spec.md").write_text("# Spec")
        self.acquire = ["acquire", self.feature, "--run", "r", "--workspace", self.root]
        self.token = ""

    def invoke(self, args):
        code = ("import sys,runpy; print('ready',flush=True); sys.stdin.readline(); "
                "sys.argv.pop(0); runpy.run_path(sys.argv[0],run_name='__main__')")
        p = subprocess.Popen([sys.executable, "-B", "-c", code, CLI, *args],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                             env=dict(os.environ, SDD_TOKEN=self.token))
        self.assertEqual(p.stdout.readline(), "ready\n")
        return p

    def call(self, *args, fail=False, race=False):
        jobs = [self.invoke(args) for _ in range(2 if race else 1)]
        for p in jobs:
            p.stdin.write("\n")
            p.stdin.flush()
        outputs = [p.communicate(timeout=10)[0] for p in jobs]
        self.assertEqual(sorted(p.returncode for p in jobs), [0, 1] if race else [int(fail)], outputs)
        results = {p.returncode: json.loads(out) for p, out in zip(jobs, outputs)}
        if 1 in results:
            self.assertTrue(results[1]["errors"])
        return results[int(fail)]

    def test_exclusive_dispatch_and_rotation(self):
        old = self.call(*self.acquire, race=True)["token"]
        self.call("acquire", self.other, *self.acquire[2:], fail=True)
        self.call("release", self.feature, fail=True)
        self.token = old
        self.call("release", self.feature)
        new = self.call(*self.acquire)["token"]
        self.call("release", self.feature, fail=True)
        self.token = new
        self.call("release", self.feature)
        self.call("acquire", self.other, *self.acquire[2:])

    def ticket(self, key="01", deps=()):
        path = self.feature / "issues" / f"{key}-example.md"
        path.write_bytes((f'---\nformat_version: 1\nid: "{key}"\ntype: task\nstatus: pending\n'
                          f'blocked_by: {json.dumps(deps)}\nextra: [keep]\n---\n'
                          '# Test\n## Outcome\nShip\n## Acceptance Criteria\n- [ ] Works\n'
                          ).replace("\n", "\r\n").encode())
        return path

    def test_version_mismatch_preserves_claim_and_occupancy(self):
        path = self.ticket()
        self.token = self.call(*self.acquire)["token"]
        claim = ["claim", self.feature, "01", "--worker", "w", "--base", "a"]
        source = path.read_bytes()
        lease = self.feature / ".sdd-owner"
        writer = self.root / ".sdd-writer"

        def unchanged(*args):
            def snapshot():
                return [(p.stat().st_mtime_ns, p.read_bytes()) for p in (path, lease, writer)]
            before = snapshot()
            self.assertIn("format_version", str(self.call(*args, fail=True)["errors"]))
            self.assertEqual(before, snapshot())

        path.write_bytes(source.replace(b"format_version: 1", b"format_version: 999"))
        unchanged(*claim, *version(path))
        path.write_bytes(source)
        self.call(*claim, *version(path))
        path.write_bytes(path.read_bytes().replace(b"format_version: 1", b""))
        unchanged("update", self.feature, "01", "--worker", "w", "--from", "claimed",
                  "--to", "implemented", "--mtime-ns", str(path.stat().st_mtime_ns),
                  "--sha256", hashlib.sha256(path.read_bytes()).hexdigest())

    def test_invalid_graph_leaves_feature_and_workspace_free(self):
        self.ticket("01", ["02"])
        for error in ("missing", "cycle"):
            with self.subTest(error=error):
                if error == "cycle":
                    self.ticket("02", ["01"])
                result = self.call(*self.acquire, fail=True)
                self.assertEqual(result["errors"][0]["code"], error)
                self.assertFalse((self.feature / ".sdd-owner").exists())
                self.assertFalse((self.root / ".sdd-writer").exists())
        self.call("acquire", self.other, *self.acquire[2:])

    def test_claim_requires_snapshot(self):
        path = self.ticket()
        self.token = self.call(*self.acquire)["token"]
        claim = ["claim", self.feature, "01", "--worker", "w", "--base", "abc"]
        flags = version(path)
        for missing, supplied in (("--mtime-ns", flags[2:]), ("--sha256", flags[:2])):
            result = subprocess.run([sys.executable, "-B", CLI, *claim, *supplied],
                                    env=dict(os.environ, SDD_TOKEN=self.token),
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn(missing, result.stderr)
            self.assertEqual(version(path), flags)

    def test_claim_rejects_valid_edit_and_timestamp_only_change(self):
        path = self.ticket()
        self.token = self.call(*self.acquire)["token"]
        for edit in (True, False):
            flags = version(path)
            if edit:
                path.write_bytes(path.read_bytes().replace(b"Ship", b"Deliver"))
            stamp = int(flags[1]) + (0 if edit else 1000000000)
            os.utime(path, ns=(stamp, stamp))
            files = (path, self.feature / ".sdd-owner", self.root / ".sdd-writer")
            before = list(map(version, files))
            result = self.call("claim", self.feature, "01", "--worker", "w", "--base", "abc",
                               *flags, fail=True)
            self.assertIn("工单版本已变化", str(result["errors"]))
            self.assertEqual(list(map(version, files)), before)

    def test_claim_once_when_ready(self):
        path = self.ticket()
        before = path.read_bytes()
        waiting = self.ticket("02", ["01"])
        args = ["--worker", "w", "--base", "abc"]
        token = self.call(*self.acquire)["token"]
        self.token = "r"
        self.call("claim", self.feature, "01", *args, *version(path), fail=True)
        self.token = token
        self.call("claim", self.feature, "02", *args, *version(waiting), fail=True)
        self.assertEqual(path.read_bytes(), before)
        self.call("claim", self.feature, "01", *args, *version(path), race=True)
        header = next(yaml.safe_load_all(path.read_text()))
        self.assertEqual(header["status"], "claimed")
        self.assertEqual(header["extra"], ["keep"])
        self.assertEqual(header["claim"]["worker"], "w")
        self.assertEqual(header["claim"]["run"], "r")
        self.assertEqual(header["claim"]["base"], "abc")
        self.assertTrue(header["claim"]["started_at"])
        self.assertEqual(before.split(b"---\r\n")[-1], path.read_bytes().split(b"---\r\n")[-1])
        self.assertIn(b"status: pending", waiting.read_bytes())
        self.call("release", self.feature, fail=True)

    def test_update_checks_owner_version_and_transition(self):
        path = self.ticket()
        token = self.call(*self.acquire)["token"]
        self.token = token
        rev = self.call("claim", self.feature, "01", "--worker", "w", "--base", "abc", *version(path))
        original = path.read_bytes()

        def update(target, worker="w", fail=True, extra=()):
            return self.call("update", self.feature, "01", "--worker", worker,
                             "--from", rev["status"], "--to", target, "--mtime-ns",
                             rev["mtime_ns"], "--sha256", rev["sha256"], *extra, fail=fail)

        self.token = "fake"
        update("implemented")
        self.token = token
        update("implemented", "other")
        update("claimed")
        update("resolved")
        update("blocked")
        self.assertEqual(path.read_bytes(), original)
        old_time = int(rev["mtime_ns"])
        os.utime(path, ns=(old_time, old_time - 1000000))
        update("implemented")
        edited = original.replace(b"Ship", b"Stop")
        path.write_bytes(edited)
        os.utime(path, ns=(old_time, old_time))
        update("implemented")
        self.assertEqual(path.read_bytes(), edited)
        path.write_bytes(original)
        os.utime(path, ns=(old_time, old_time))
        rev = update("implemented", fail=False)
        rev = update("blocked", fail=False, extra=("--reason", "broken", "--unblock-when", "fixed"))
        self.assertEqual(next(yaml.safe_load_all(path.read_text()))["reason"], "broken")
        rev = update("pending", fail=False, extra=("--reason", "fixed"))
        self.assertNotIn("claim:", path.read_text())
        self.call("release", self.feature)

    def fault(self, args, injection, *, fail=True):
        code = ("import os,sys,runpy,pathlib\nsys.path.insert(0,str(pathlib.Path(sys.argv[1]).parents[1]))\n"
                "from scripts.lib import ownership\nmove=ownership.atomic_move\n"
                "def inject(src,dst,exchange):\n" + injection +
                "\nownership.atomic_move=inject\nsys.argv.pop(0)\nrunpy.run_path(sys.argv[0],run_name='__main__')")
        result = subprocess.run([sys.executable, "-B", "-c", code, CLI, *args],
                                env=dict(os.environ, SDD_TOKEN=self.token), capture_output=True)
        self.assertEqual(result.returncode, int(fail), result.stdout)
        if fail:
            self.assertTrue(json.loads(result.stdout)["errors"])

    def test_planning_edits_during_claim(self):
        path = self.ticket()
        self.token = self.call(*self.acquire)["token"]
        claim = ["claim", self.feature, "01", "--worker", "w", "--base", "abc"]
        self.fault([*claim, *version(path)], """
    move(src,dst,exchange)
    for name in ('spec.md', 'plan.md'):
        (dst.parent.parent / name).write_text('# Changed')
""", fail=False)
        self.assertEqual(next(yaml.safe_load_all(path.read_text()))["status"], "claimed")

    def test_failed_second_write_can_retry(self):
        self.fault(self.acquire, """
    if dst.name == '.sdd-owner':
        raise OSError('interrupted')
    move(src,dst,exchange)
""")
        self.token = self.call(*self.acquire)["token"]
        self.fault(["release", self.feature], """
    if dst.name == '.sdd-owner':
        raise OSError('interrupted')
    move(src,dst,exchange)
""")
        self.call("release", self.feature)

    def test_write_failure_and_external_edits(self):
        path = self.ticket()
        original = path.read_bytes()
        self.token = self.call(*self.acquire)["token"]
        claim = ["claim", self.feature, "01", "--worker", "w", "--base", "abc"]
        self.fault([*claim, *version(path)], "    raise OSError('disk full')")
        self.assertEqual(path.read_bytes(), original)
        self.fault([*claim, *version(path)], """
    move(src,dst,exchange)
    dst.write_bytes(b'external')
""")
        self.assertEqual(path.read_bytes(), b"external")
        path.write_bytes(original)
        self.fault([*claim, *version(path)], """
    move(src,dst,exchange)
    (dst.parent.parent / '.sdd-owner').write_bytes(b'external')
""")
        self.assertEqual((self.feature / ".sdd-owner").read_bytes(), b"external")

    def test_corrupt_record_does_not_grant_ownership(self):
        self.token = self.call(*self.acquire)["token"]
        marker = self.feature / ".sdd-owner"
        marker.write_bytes(b"{}")
        self.call(*self.acquire[:-1], self.other, fail=True)
        self.assertEqual(marker.read_bytes(), b"{}")

    def test_forged_claim_with_fresh_revision(self):
        import hashlib
        path = self.ticket()
        self.token = self.call(*self.acquire)["token"]
        self.call("claim", self.feature, "01", "--worker", "w", "--base", "abc", *version(path))
        forged = path.read_bytes().replace(b"worker: w", b"worker: fake")
        path.write_bytes(forged)
        self.call("update", self.feature, "01", "--worker", "fake", "--from", "claimed",
                  "--to", "implemented", "--mtime-ns", str(path.stat().st_mtime_ns),
                  "--sha256", hashlib.sha256(forged).hexdigest(), fail=True)
        self.assertEqual(path.read_bytes(), forged)

    def test_replacement_after_final_check_restores_external_inode(self):
        path = self.ticket()
        self.token = self.call(*self.acquire)["token"]
        external = self.root / "external"
        external.write_bytes(b"external")
        inode = external.stat().st_ino
        self.fault(["claim", self.feature, "01", "--worker", "w", "--base", "abc", *version(path)], """
    incoming = dst.parents[2] / 'external'
    if incoming.exists():
        os.rename(incoming, dst)
    move(src,dst,exchange)
""")
        self.assertEqual(path.stat().st_ino, inode)
        self.assertEqual(path.read_bytes(), b"external")

    def test_first_publication_never_replaces_concurrent_creator(self):
        self.fault(self.acquire, """
    if dst.name == '.sdd-writer':
        dst.write_bytes(b'external')
    move(src,dst,exchange)
""")
        self.assertEqual((self.root / ".sdd-writer").read_bytes(), b"external")
        self.assertFalse((self.feature / ".sdd-owner").exists())

    def test_second_edit_preserves_both_external_versions(self):
        path = self.ticket()
        self.token = self.call(*self.acquire)["token"]
        self.fault(["claim", self.feature, "01", "--worker", "w", "--base", "abc", *version(path)], """
    dst.write_bytes(b'first edit')
    move(src,dst,exchange)
    dst.write_bytes(b'second edit')
""")
        self.assertEqual(path.read_bytes(), b"second edit")
        self.assertIn(b"first edit", [p.read_bytes() for p in path.parent.iterdir()])

    def test_guard_replacing_prepared_file_stops_publication(self):
        from scripts.lib.ownership import publish, snapshot

        path = self.root / "config"
        path.write_bytes(b"original")
        old = snapshot(path)
        foreign = self.root / "foreign"
        foreign.write_bytes(b"user edit")

        def guard():
            foreign.replace(next(self.root.glob("tmp*")))

        with self.assertRaisesRegex(ValueError, "外部修改"):
            publish(path, old, b"candidate", guard, prepared=lambda _: None)
        self.assertEqual(snapshot(path), old)
        self.assertEqual(next(self.root.glob("tmp*")).read_bytes(), b"user edit")

    def test_interrupted_exchange_restores_only_unchanged_pair(self):
        from scripts.lib.ownership import publish, snapshot

        for edited in (None, "config", "backup"):
            with self.subTest(edited=edited), tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "config"
                path.write_bytes(b"original")
                old = snapshot(path)

                def interrupted():
                    if edited:
                        target = path if edited == "config" else next(path.parent.glob("tmp*"))
                        target.write_bytes(b"user edit")
                    raise OSError("interrupted")

                with self.assertRaises((OSError, ValueError)):
                    publish(path, old, b"candidate", lambda: None, on_move=interrupted)
                if not edited:
                    self.assertEqual(snapshot(path), old)
                else:
                    backup = next(path.parent.glob("tmp*"))
                    self.assertEqual(path.read_bytes(), b"user edit" if edited == "config" else b"candidate")
                    self.assertEqual(backup.read_bytes(), b"user edit" if edited == "backup" else b"original")

    def test_transient_read_failure_after_swap_restores_original(self):
        from unittest.mock import patch
        from scripts.lib.ownership import publish, snapshot

        path = self.root / "config"
        path.write_bytes(b"original")
        old = snapshot(path)
        read = Path.read_bytes
        failed = False

        def read_once(file):
            nonlocal failed
            if file == path and file.stat().st_ino != old[0] and not failed:
                failed = True
                raise OSError("transient read failure")
            return read(file)

        with patch.object(Path, "read_bytes", read_once), self.assertRaises(OSError):
            publish(path, old, b"candidate", lambda: None)
        self.assertTrue(failed)
        self.assertEqual(snapshot(path), old)
