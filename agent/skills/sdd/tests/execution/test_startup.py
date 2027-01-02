import json
import os
import subprocess
import sys
import secrets
import unittest

from execution import test_ownership
from recovery.test_recovery import RecoveryFixture


class Startup(unittest.TestCase):
    invoke = test_ownership.Ownership.invoke
    def call(self, command, feature, *options, fail=False):
        if command not in ("prepare", "start"):
            return test_ownership.Ownership.call(self, command, feature, *options, fail=fail)
        args = iter(options)
        positional = [next(args)] if command == "start" else []
        data = {}
        for option in args:
            if option == "--apply":
                positional.append(option)
            else:
                key = option[2:].replace("-", "_")
                data[key] = True if key in ("host_confirmed", "authorized") else str(next(args))
        return self.request(command, data, *positional, fail=fail)

    git = RecoveryFixture.git

    def setUp(self):
        test_ownership.Ownership.setUp(self)
        self.ticket = test_ownership.Ownership.ticket(self)
        self.main = self.root / "repo"
        self.main.mkdir()
        self.git(self.main, "init", "-q", "-b", "main")
        self.git(self.main, "-c", "user.name=T", "-c", "user.email=t@example.org",
                 "-c", "commit.gpgsign=false", "commit", "--allow-empty", "-qm", "base")
        self.token = secrets.token_urlsafe(32)
        self.base = self.git(self.main, "rev-parse", "HEAD")
        self.prepare = ["prepare", self.feature, "--run", "r", "--workspace", self.main,
                        "--base", self.base, "--scope", "open", "--mode", "serial"]

    def apply(self, args, **kwargs):
        plan = self.call(*args)
        if "ticket_version" in plan:
            args = [*args, "--mtime-ns", plan["ticket_version"]["mtime_ns"],
                    "--sha256", plan["ticket_version"]["sha256"]]
        return self.call(*args, "--apply", "--authorized", "--host-confirmed",
                         "--revision", plan["revision"], **kwargs)

    def test_pending_batch_blocks_all_claim_paths(self):
        marker = self.feature / ".publish-pending.json"
        version = test_ownership.version(self.ticket)
        flags = ["--worker", "w", "--base", self.base, *version]
        marker.write_text("broken")
        for args in (self.prepare, ["acquire", self.feature, "--workspace", self.main, "--run", "r"],
                     ["single-claim", self.feature, "--workspace", self.main, *flags]):
            self.assertIn("范围不明", str(self.call(*args, fail=True)))
        self.assertFalse((self.feature / ".sdd-owner").exists())
        marker.rename(self.root / "broken")
        self.apply(self.prepare)
        args = self.start(self.main)
        preview = self.call(*args)
        marker.write_text(json.dumps({"files": {"02-new.md": "pending"}}))
        for command in (["claim", self.feature, "01", *flags],
                        [*args, "--apply", "--authorized", "--host-confirmed",
                         "--revision", preview["revision"], *version]):
            self.assertIn("02-new.md", str(self.call(*command, fail=True)))
        self.assertEqual(version, test_ownership.version(self.ticket))

    def test_pending_batch_publisher_interruption_and_replay(self):
        from tickets.test_publish import Replay

        publisher = Replay()
        publisher.feature = self.feature = self.other
        batch = publisher.business()
        digest = publisher.digest(batch)
        stopped = publisher.candidate(batch, digest, "2-switch.md")
        self.assertEqual(stopped.returncode, 77, stopped.stderr)
        ticket = self.feature / "issues/1-switch.md"
        version = test_ownership.version(ticket)
        report = self.call("status", self.feature)
        self.assertEqual(report["ready"], [])
        self.assertIn("2-switch.md", report["publication_blocker"])
        data = dict(active=[], candidates={"1": ["src"], "2": ["docs"]})
        for action in ("schedule", "dispatch"):
            result = self.request(action, data, "--limit", "2", fail=True)
            self.assertEqual(result["batch"], [])
            self.assertIn("未核验", result["error"])
        self.call("single-claim", self.feature, "--workspace", self.main,
                  "--worker", "w", "--base", self.base, *version, fail=True)
        self.assertEqual(test_ownership.version(ticket), version)
        resumed = publisher.run_plan(batch, "--approved", digest, "--authorized")
        self.assertEqual(resumed.returncode, 0, resumed.stderr)
        self.assertEqual(self.request("dispatch", data, "--limit", "2")["batch"], ["1", "2"])

    def test_open_scope_pins_origin_and_rechecks_inputs(self):
        preview = self.call(*self.prepare)
        lease = self.feature / ".sdd-owner"
        self.assertFalse(lease.exists())
        self.ticket.write_bytes(self.ticket.read_bytes())
        self.call(*self.prepare, "--apply", "--authorized", "--host-confirmed",
                  "--revision", preview["revision"], fail=True)
        self.assertFalse(lease.exists())
        result = self.apply(self.prepare)
        self.assertNotIn(self.token, str(result))
        stamp = lease.stat().st_mtime_ns
        self.assertEqual(self.apply(self.prepare)["completed"], ["acquire"])
        self.assertEqual(lease.stat().st_mtime_ns, stamp)
        spec = self.feature / "spec.md"
        spec.write_bytes(spec.read_bytes())
        self.call(*self.prepare, fail=True)

    def start(self, work, *extra):
        report = self.feature / "evidence/base.txt"
        report.parent.mkdir()
        report.write_text("baseline")
        return ["start", self.feature, "01", "--run", "r", "--worker", "w",
                "--workspace", work, "--base", self.base, "--evidence", "evidence/base.txt",
                *extra]

    def test_parallel_resume_never_reclaims_or_reassigns(self):
        self.prepare[-1] = "parallel"
        self.apply(self.prepare)
        work = self.root / "worker"
        args = self.start(work, "--branch", "task")
        self.apply([*args, "--until", "worktree"])
        inode = work.stat().st_ino
        self.apply([*args, "--until", "claim"])
        stamp = self.ticket.stat().st_mtime_ns
        result = self.apply(args)
        self.assertEqual(result["completed"], ["worktree", "claim", "baseline"])
        self.assertNotIn(self.token, str(result))
        records = self.feature / "execution.yaml"
        saved = records.stat().st_mtime_ns
        self.apply(args)
        self.assertEqual(records.stat().st_mtime_ns, saved)
        self.assertEqual(inode, work.stat().st_ino)
        self.call(*["other" if a == "w" else a for a in args], fail=True)
        (work / "local").write_text("partial")
        self.call(*args, fail=True)
        self.assertEqual(stamp, self.ticket.stat().st_mtime_ns)

    def test_confirmed_single_claim_is_atomic_and_repeatable(self):
        self.prepare[-3] = "single"
        plan = self.apply(self.prepare)
        args = self.start(self.main, "--single", plan["revision"])
        self.apply(args)
        self.assertIn("single: true", self.ticket.read_text())
        self.apply(args)
        self.token = secrets.token_urlsafe(32)
        self.call(*args, fail=True)

    def test_status_distinguishes_claim_from_baseline_without_writing(self):
        self.apply(self.prepare)
        args = self.start(self.main)
        self.apply([*args, "--until", "claim"])
        result = self.call("status", self.feature)
        self.assertEqual(result["startup"]["01"]["next"], "baseline")
        self.assertFalse((self.feature / "execution.yaml").exists())
        self.apply(args)
        result = self.call("status", self.feature)
        self.assertEqual(result["startup"]["01"]["next"], "original_worker")
        self.assertEqual(result["delivery"], "pending")
        self.assertNotIn(self.token, str(result))

    def request(self, command, payload, *options, fail=False):
        result = subprocess.run([sys.executable, "-B", test_ownership.CLI, command,
                                 self.feature, *options], input=json.dumps(payload),
                                text=True, capture_output=True, env=dict(os.environ, SDD_TOKEN=self.token))
        self.assertEqual(result.returncode, int(fail), result.stderr + result.stdout)
        return json.loads(result.stdout)

    def test_json_preview_requires_explicit_apply_and_ticket_version(self):
        request = dict(run="r", workspace=str(self.main), base=self.base,
                       mode="serial", scope="open", authorized=True, host_confirmed=True)
        request["revision"] = self.request("prepare", request)["revision"]
        self.assertFalse((self.feature / ".sdd-owner").exists())
        self.request("prepare", request, "--apply")
        self.start(self.main)
        data = {k: v for k, v in request.items() if k not in ("scope", "mode", "revision")}
        data.update(worker="w", evidence="evidence/base.txt")
        plan = self.request("start", data, "01")
        data["revision"] = plan["revision"]
        self.request("start", data, "01", "--apply", fail=True)
        data.update(plan["ticket_version"])
        self.request("start", data, "01", "--apply")

    def test_expansion_checks_writer_before_creating_tree(self):
        self.apply(self.prepare)
        self.apply(self.start(self.main))
        test_ownership.Ownership.ticket(self, "02")
        work = self.root / "peer"
        data = dict(run="r", worker="peer", workspace=str(work), branch="peer",
                    base=self.base, evidence="evidence/base.txt", until="worktree",
                    resources={"01": ["a"], "02": ["b"]})
        (self.main / ".sdd-writer").write_text("null")
        self.request("start", data, "02", fail=True)
        self.assertFalse(work.exists())

    def test_serial_expansion_preserves_inflight_work(self):
        self.apply(self.prepare)
        serial = self.start(self.main)
        self.apply(serial)
        original = test_ownership.version(self.ticket)
        for content in ("one", "two"):
            (self.main / "partial").write_text(content)
            self.git(self.main, "add", "partial")
            self.git(self.main, "-c", "user.name=T", "-c", "user.email=t@example.org",
                     "-c", "commit.gpgsign=false", "commit", "-qm", content)
        head = self.git(self.main, "rev-parse", "HEAD")
        (self.main / "partial").write_text("unfinished")
        from tickets.test_publish import Replay

        publisher = Replay()
        publisher.feature = self.feature
        batch = publisher.business()
        for row, key in zip(batch["tickets"], ("02", "03")):
            row["id"] = key
        batch["tickets"][1]["blocked_by"] = ["01"]
        digest = publisher.digest(batch)
        interrupted = publisher.candidate(batch, digest, "03-switch.md", token=self.token)
        self.assertEqual(interrupted.returncode, 77, interrupted.stderr)
        peer = self.feature / "issues/02-switch.md"
        work = self.root / "peer"
        data = dict(run="r", worker="peer", workspace=str(work), branch="peer",
                    base=self.base, evidence="evidence/base.txt",
                    resources={"01": ["a"], "02": ["b"]})
        self.assertIn("未核验", str(self.request("start", data, "02", fail=True)))
        self.assertEqual(self.call("recover", self.feature, "01")["action"], "hold")
        resumed = publisher.run_plan(batch, "--approved", digest, "--authorized", token=self.token)
        self.assertEqual(resumed.returncode, 0, resumed.stderr)
        self.assertEqual(self.call("status", self.feature)["ready"], ["02"])
        unknown = self.main / ".sdd/unknown"
        unknown.parent.mkdir()
        unknown.write_text("unverified")
        self.request("start", data, "02", fail=True)
        unknown.rename(self.root / "preserved")
        self.request("start", dict(data, base=head), "02", fail=True)
        self.request("start", dict(data, resources={"01": ["a"], "03": ["b"]}), "03", fail=True)
        self.assertFalse(work.exists())
        self.call("claim", self.feature, "02", "--worker", "peer", "--base", head,
                  "--branch", "peer", *test_ownership.version(peer), fail=True)
        plan = self.request("start", data, "02")
        data.update(plan["ticket_version"], revision=plan["revision"],
                    host_confirmed=True, authorized=True)
        result = self.request("start", data, "02", "--apply")
        self.assertIn("baseline", result["completed"])
        self.assertEqual(self.git(work, "rev-parse", "HEAD"), self.base)
        self.assertFalse((work / "partial").exists())
        self.call(*serial, "--worker", "other", fail=True)
        self.assertEqual(self.apply(serial)["next"], "original_worker")
        self.assertEqual(self.git(self.main, "rev-parse", "HEAD"), head)
        self.assertEqual((self.main / "partial").read_text(), "unfinished")
        self.assertEqual(test_ownership.version(self.ticket), original)
        self.call("update", self.feature, "02", "--worker", "peer", "--from", "claimed",
                  "--to", "implemented", *test_ownership.version(peer))
        review = self.request("integrate", dict(run="r", workspace=str(self.main), base=head), "02")
        self.assertIn("01", str(review["blockers"]))
        self.call("update", self.feature, "01", "--worker", "w", "--from", "claimed",
                  "--to", "pending", "--reason", "interrupted", *original)
        review = self.request("integrate", dict(run="r", workspace=str(self.main), base=head), "02")
        self.assertIn("01", str(review["blockers"]))

    def test_serial_reuse_rejects_unintegrated_return(self):
        self.apply(self.prepare)
        self.apply(self.start(self.main))
        test_ownership.Ownership.ticket(self, "02")
        args = ["start", self.feature, "02", "--worker", "next", "--run", "r",
                "--workspace", self.main, "--base", self.base, "--evidence", "evidence/base.txt"]
        self.call(*args, fail=True)
        self.call("update", self.feature, "01", "--worker", "w", "--from", "claimed",
                  "--to", "pending", "--reason", "interrupted", *test_ownership.version(self.ticket))
        self.call(*args, fail=True)
        self.call("start", self.feature, "01", "--worker", "replacement", "--run", "r",
                  "--workspace", self.main, "--base", self.base, "--evidence", "evidence/base.txt",
                  fail=True)

    def test_serial_integration_after_start(self):
        self.land_first()
        test_ownership.Ownership.ticket(self, "02", ["01"])
        following = ["start", self.feature, "02", "--worker", "next", "--run", "r",
                     "--workspace", self.main, "--base", self.head, "--evidence", "evidence/base.txt"]
        self.call(*following, fail=True)
        self.assertIn("baseline", self.apply([*following, "--returned", "01"])["completed"])

    def test_expansion_after_handback_requires_latest_head_and_isolation(self):
        self.land_first()
        test_ownership.Ownership.ticket(self, "02", ["01"])
        data = dict(run="r", worker="peer", workspace=str(self.root / "peer"), branch="peer",
                    base=self.head, evidence="evidence/base.txt")
        self.request("start", dict(data, base=self.base), "02", fail=True)
        plan = self.request("start", data, "02")
        data.update(plan["ticket_version"], revision=plan["revision"],
                    host_confirmed=True, authorized=True)
        self.assertIn("baseline", self.request("start", data, "02", "--apply")["completed"])
        self.assertEqual(self.git(self.root / "peer", "rev-parse", "HEAD"), self.head)

    def test_expanded_claim_resumes_after_serial_landing(self):
        self.apply(self.prepare)
        self.apply(self.start(self.main))
        peer = test_ownership.Ownership.ticket(self, "02")
        (self.feature / "evidence/peer.txt").write_text("peer baseline")
        work = self.root / "peer"
        data = dict(run="r", worker="peer", workspace=str(work), branch="peer",
                    base=self.base, evidence="evidence/peer.txt")
        initial = dict(data, resources={"01": ["a"], "02": ["b"]})
        plan = self.request("start", initial, "02")
        initial.update(plan["ticket_version"], revision=plan["revision"],
                       host_confirmed=True, authorized=True)
        self.request("start", initial, "02", "--apply")
        original = test_ownership.version(peer)
        self.land_started_first()
        baseline = test_ownership.version(self.feature / "execution.yaml")
        self.request("start", dict(data, base=self.head), "02", fail=True)
        plan = self.request("start", data, "02")
        data.update(plan["ticket_version"], revision=plan["revision"],
                    host_confirmed=True, authorized=True)
        resumed = self.request("start", data, "02", "--apply")
        self.assertIn("baseline", resumed["completed"])
        self.assertEqual(resumed["base"], self.base)
        self.assertEqual(self.git(work, "rev-parse", "HEAD"), self.base)
        self.assertEqual(test_ownership.version(peer), original)
        self.assertEqual(test_ownership.version(self.feature / "execution.yaml"), baseline)

    def land_first(self):
        self.apply(self.prepare)
        self.apply(self.start(self.main))
        self.land_started_first()

    def land_started_first(self):
        from io import StringIO
        from types import SimpleNamespace
        from unittest.mock import patch
        from scripts.lib import integration, startup
        from execution.test_integration import Serial

        (self.main / "01").write_text("change")
        self.git(self.main, "add", "01")
        self.git(self.main, "-c", "user.name=T", "-c", "user.email=t@example.org",
                 "-c", "commit.gpgsign=false", "commit", "-qm", "01")
        self.head = self.git(self.main, "rev-parse", "HEAD")
        self.call("update", self.feature, "01", "--worker", "w", "--from", "claimed",
                  "--to", "implemented", *test_ownership.version(self.ticket))
        data = dict(run="r", workspace=str(self.main), base=self.head, commit=self.head,
                    expected_head=self.head, self_check="unit passed")
        preview = self.request("integrate", data, "01")
        self.assertEqual(preview["blockers"], [])
        data.update(preview["ticket_version"], authorized=True, host_confirmed=True,
                    revision=preview["revision"])
        self.request("integrate", data, "01", "--apply", fail=True)
        self.args = SimpleNamespace(operation="integrate", feature=self.feature, root=None,
                                    issue="01", apply=True)
        with patch.dict(os.environ, SDD_TOKEN=self.token), patch.object(
                integration, "SERIAL_POLICY", Serial.review.__get__(self)):
            with patch("sys.stdin", StringIO(json.dumps(dict(data, self_check="changed")))):
                with self.assertRaisesRegex(ValueError, "预览版本"):
                    startup.command(self.args)
            proof = self.feature / "evidence/base.txt"
            proof.write_bytes(proof.read_bytes())
            with patch("sys.stdin", StringIO(json.dumps(data))):
                with self.assertRaisesRegex(ValueError, "预览版本"):
                    startup.command(self.args)
            data["revision"] = self.request("integrate", data, "01")["revision"]

            def change_evidence(landing):
                proof.write_bytes(proof.read_bytes())
                return Serial.review(self, landing)

            with patch.object(integration, "SERIAL_POLICY", change_evidence), patch(
                    "sys.stdin", StringIO(json.dumps(data))):
                with self.assertRaisesRegex(ValueError, "预检后现场变化"):
                    startup.command(self.args)
            data["revision"] = self.request("integrate", data, "01")["revision"]
            with patch("sys.stdin", StringIO(json.dumps(data))):
                self.assertIn("integrated", startup.command(self.args)["completed"])
        self.assertIn("integrated", self.request("integrate", data, "01")["completed"])

    def test_remaining_commands_report_gaps_without_advancing_ticket(self):
        self.apply(self.prepare)
        self.apply(self.start(self.main))
        stamp = self.ticket.stat().st_mtime_ns
        for name in ("integrate", "verify", "complete"):
            inputs = dict(run="r", workspace=str(self.main), base=self.base)
            if name == "verify":
                inputs.update(target="all", candidate=self.base)
            issue = ["01"] if name == "integrate" else []
            result = self.request(name, inputs, *issue)
            self.assertTrue(result["blockers"])
            self.request(name, inputs, *issue, "--apply", fail=True)
        self.assertEqual(stamp, self.ticket.stat().st_mtime_ns)

    def test_dirty_and_locked_prepare_leave_user_files_untouched(self):
        import fcntl
        plan = self.call(*self.prepare)
        user = self.main / "user"
        user.write_text("preserve")
        self.call(*self.prepare, fail=True)
        self.assertEqual(user.read_text(), "preserve")
        self.git(self.main, "add", "user")
        self.git(self.main, "-c", "user.name=T", "-c", "user.email=t@example.org",
                 "-c", "commit.gpgsign=false", "commit", "-qm", "user")
        self.prepare[7] = self.git(self.main, "rev-parse", "HEAD")
        with_lock = self.call(*self.prepare)
        self.assertNotEqual(with_lock["revision"], plan["revision"])
        fd = os.open(self.feature, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            self.call(*self.prepare, fail=True)
            self.call(*self.prepare, "--apply", "--authorized", "--host-confirmed",
                      "--revision", with_lock["revision"], fail=True)
        finally:
            os.close(fd)
        self.assertFalse((self.feature / ".sdd-owner").exists())

    def test_partial_commit_cannot_be_reassigned(self):
        self.apply(self.prepare)
        args = self.start(self.main)
        self.apply(args)
        self.git(self.main, "-c", "user.name=T", "-c", "user.email=t@example.org",
                 "-c", "commit.gpgsign=false", "commit", "--allow-empty", "-qm", "partial")
        head = self.git(self.main, "rev-parse", "HEAD")
        self.call(*args, fail=True)
        self.assertEqual(self.call("recover", self.feature, "01")["action"], "hold")
        self.assertNotEqual(self.call("recover", self.feature, "01", "--exited-worker", "w")["action"],
                            "reassign")
        self.assertEqual(self.git(self.main, "rev-parse", "HEAD"), head)

    def test_unknown_parallel_resources_block_before_second_tree(self):
        self.prepare[-1] = "parallel"
        self.apply(self.prepare)
        self.apply(self.start(self.root / "one", "--branch", "one"))
        test_ownership.Ownership.ticket(self, "02")
        args = ["start", self.feature, "02", "--worker", "two", "--run", "r",
                "--workspace", self.root / "two", "--branch", "two", "--base", self.base,
                "--evidence", "evidence/base.txt"]
        self.call(*args, fail=True)
        self.assertFalse((self.root / "two").exists())
        data = dict(run="r", workspace=str(self.root / "two"), branch="two", base=self.base,
                    worker="two", evidence="evidence/base.txt", authorized=True, host_confirmed=True,
                    resources={"01": ["db"], "02": ["db"]})
        self.request("start", data, "02", fail=True)
        from scripts.lib.dispatch import propose

        def keys(issue, tree, **options):
            item = dict(workspace=str(self.root / tree), **options)
            request = dict(resource_version=2, ready=[issue], active=[], serial_safe=True,
                           candidates={issue: item})
            return propose(request, preflight=True)["resources"][issue]

        legacy = dict(data, resources={"01": ["path:/a"], "02": ["path:/a/b"]})
        self.request("start", legacy, "02")
        self.request("start", dict(legacy, resource_version=1), "02")
        self.request("start", dict(legacy, resource_version=2), "02", fail=True)
        self.request("start", dict(legacy, resource_version=3), "02", fail=True)

        physical = dict(data, resource_version=2)
        one = keys("01", "one", exclusive=True)
        two = keys("02", "two", planned=True)
        self.request("start", dict(physical, resources={"01": one, "02": two}), "02", fail=True)
        self.assertFalse((self.root / "two").exists())
        cache = self.root / "cache"
        for left, right in ((cache, cache / "db"), (cache / "db", cache)):
            resources = {"01": keys("01", "one", shared=[str(left)]),
                         "02": keys("02", "two", planned=True, shared=[str(right)])}
            self.request("start", dict(physical, resources=resources), "02", fail=True)
        resources = {"01": keys("01", "one", shared=[str(cache)]),
                     "02": keys("02", "two", planned=True, shared=[str(self.root / "cache2")])}
        self.request("start", dict(physical, resources=resources), "02")
        data["resources"]["02"] = ["other"]
        plan = self.request("start", data, "02")
        data.update(plan["ticket_version"], revision=plan["revision"])
        self.request("start", data, "02", "--apply")
        self.assertEqual(self.git(self.root / "two", "rev-parse", "HEAD"), self.base)

    def test_parallel_claim_resumes_only_at_evidenced_peer_head(self):
        self.resume_after_peers(1)

    def test_parallel_claim_resumes_after_two_evidenced_advances(self):
        self.resume_after_peers(2)

    def test_parallel_claim_rejects_unknown_commit_between_evidenced_advances(self):
        self.resume_after_peers(2, gap=True)

    def resume_after_peers(self, count, *, gap=False):
        peers = [(f"{i:02}", test_ownership.Ownership.ticket(self, f"{i:02}"))
                 for i in range(2, count + 2)]
        self.prepare[-1] = "parallel"
        self.apply(self.prepare)
        work = self.root / "one"
        args = self.start(work, "--branch", "one")
        self.apply([*args, "--until", "claim"])
        original = test_ownership.version(self.ticket)
        resources = {"01": ["db"]}
        records = self.feature / "execution.yaml"
        commit = ["-c", "user.name=T", "-c", "user.email=t@example.org",
                  "-c", "commit.gpgsign=false", "commit", "--allow-empty", "-qm"]
        for key, peer in peers:
            if gap and key == "03":
                self.git(self.main, *commit, "unknown between peers")
            branch = f"peer-{key}"
            source = self.root / branch
            resources[key] = [branch]
            data = dict(run="r", workspace=str(source), branch=branch,
                        base=self.git(self.main, "rev-parse", "HEAD"), worker=branch,
                        evidence="evidence/base.txt", authorized=True,
                        host_confirmed=True, resources=resources)
            plan = self.request("start", data, key)
            data.update(plan["ticket_version"], revision=plan["revision"])
            self.request("start", data, key, "--apply")
            self.git(source, *commit, branch)
            self.git(self.main, "merge", "--ff-only", branch)
            self.call("update", self.feature, key, "--worker", branch, "--from", "claimed",
                      "--to", "implemented", *test_ownership.version(peer))
            retry = dict(data, workspace=str(work), worker="w", branch="one", base=self.base)
            before = test_ownership.version(records)
            self.request("start", retry, "01", fail=True)
            self.assertEqual(test_ownership.version(records), before)
            observed = self.call("recover", self.feature, key)
            RecoveryFixture.write(self, peer, dict(version=observed["head"], dirty="clean",
                                  environment="local", commands="test", requirements=observed["requirements"],
                                  inputs="product", results=["ok"], limitations="none",
                                  verdict="pass", baseline={}, failures={}, exceptions={}))
        if gap:
            self.request("start", retry, "01", fail=True)
            self.assertEqual(test_ownership.version(records), before)
            self.assertEqual(test_ownership.version(self.ticket), original)
            return
        plan = self.request("start", retry, "01")
        retry.update(plan["ticket_version"], revision=plan["revision"])
        result = self.request("start", retry, "01", "--apply")
        self.assertEqual(result["base"], self.base)
        self.assertEqual(result["completed"], ["worktree", "claim", "baseline"])
        saved = test_ownership.version(records)
        self.request("start", retry, "01")
        self.git(self.main, *commit, "unknown")
        self.request("start", retry, "01", fail=True)
        self.assertEqual(test_ownership.version(records), saved)
        self.assertEqual(test_ownership.version(self.ticket), original)
