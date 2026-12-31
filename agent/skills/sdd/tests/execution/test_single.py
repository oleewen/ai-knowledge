import hashlib
import json
import os
import subprocess
import unittest
from unittest.mock import patch

import yaml

from execution import test_ownership
from tickets import test_tickets


class Single(unittest.TestCase):
    setUp = test_ownership.Ownership.setUp
    call = test_ownership.Ownership.call
    invoke = test_ownership.Ownership.invoke
    fault = test_ownership.Ownership.fault
    ticket = test_ownership.Ownership.ticket

    def version(self, path):
        return ["--mtime-ns", str(path.stat().st_mtime_ns),
                "--sha256", hashlib.sha256(path.read_bytes()).hexdigest()]

    def start(self, path):
        return ["single-claim", self.feature, "01", *self.acquire[2:],
                "--worker", "w", "--base", "abc", *self.version(path)]

    def update(self, path, previous, target):
        return ["single-update", self.feature, "01", "--worker", "w",
                "--from", previous, "--to", target, *self.version(path)]

    def test_public_preflight_matches_single_resolution(self):
        from scripts.api import acceptance_errors, requirements_digest

        ticket = self.ticket()
        self.token = self.call(*self.start(ticket))["token"]
        context = dict(version="abc", dirty="clean", commands="test", environment="local")
        record = dict(**context, format_version=1, verdict="pass", results=["works"],
                      requirements=requirements_digest(self.feature, "01"))
        with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(context)):
            for missing in ("standards", "behavior"):
                incomplete = dict(record, standards="pass", behavior="pass")
                del incomplete[missing]
                test_tickets.Tickets.write(self, ticket, incomplete)
                errors = acceptance_errors(self.feature, "01", context=context)
                rejected = self.call(*self.update(ticket, "claimed", "resolved"), fail=True)
                self.assertEqual(errors, [rejected["errors"][0]["message"]])
                self.assertIn(missing, errors[0])

    def test_independent_integration_uses_only_inline_evidence(self):
        from scripts.api import acceptance_errors, requirements_digest

        ticket = self.ticket()
        self.token = self.call(*self.start(ticket))["token"]
        self.call(*self.update(ticket, "claimed", "implemented"))
        context = dict(version="integrated", dirty="clean", commands="check", environment="ci")
        record = dict(**context, format_version=1, verdict="pass", results=["integrated"],
                      requirements=requirements_digest(self.feature, "01"),
                      standards="pass", behavior="pass")
        test_tickets.Tickets.write(self, ticket, record)
        with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(dict(context, published_issues=["01"]))):
            self.assertEqual(acceptance_errors(self.feature, "01", context=context), [])
            self.call(*self.update(ticket, "implemented", "resolved"))
            self.assertEqual(self.call("status", self.feature)["state"], "completed")
        self.assertFalse((self.feature / "evidence/acceptance.md").exists())

    def test_cross_repository_acceptance(self):
        from scripts.api import current_context, requirements_digest

        docs = self.root / "docs"
        docs.mkdir()
        self.feature = self.feature.rename(docs / self.feature.name)
        code = self.root / "code"
        code.mkdir()

        def git(root, *args):
            return subprocess.check_output(["git", "-C", root, *args], text=True).strip()

        for repo in (docs, code):
            git(repo, "init", "-q")
            git(repo, "-c", "user.name=test", "-c", "user.email=test@example.org",
                "commit", "--allow-empty", "--no-gpg-sign", "-qm", repo.name)
        ticket = self.ticket()
        ctx = {"commands": "check"}
        head = git(code, "rev-parse", "HEAD")
        self.assertEqual(current_context(self.feature, ctx)["version"], git(docs, "rev-parse", "HEAD"))
        self.assertEqual(current_context(self.feature, dict(ctx, workspace=str(code)))["version"], head)
        self.token = self.call("single-claim", self.feature, "--workspace", code,
                               "--worker", "w", *self.version(ticket))["token"]
        for wrong in (docs, self.root / "missing"):
            with self.assertRaises((ValueError, OSError)):
                current_context(self.feature, dict(ctx, workspace=str(wrong)))
        writer = code / ".sdd-writer"
        original = writer.read_bytes()
        writer.write_text("null")
        with self.assertRaisesRegex(ValueError, "归属冲突"):
            current_context(self.feature, ctx)
        writer.write_bytes(original)
        context = current_context(self.feature, ctx)
        self.assertEqual((context["version"], context["dirty"]), (head, "clean"))
        record = dict(**context, format_version=1, verdict="pass", results=["integrated"],
                      requirements=requirements_digest(self.feature, "01"),
                      standards="pass", behavior="pass")
        test_tickets.Tickets.write(self, ticket, record)
        with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(dict(context, published_issues=["01"]))):
            self.call(*self.update(ticket, "claimed", "resolved"))
            self.assertEqual(self.call("status", self.feature)["state"], "completed")
            (code / "product").write_text("changed")
            self.assertEqual(self.call("status", self.feature)["state"], "verifying")
        with self.assertRaises((ValueError, OSError)):
            current_context(self.feature, dict(ctx, workspace=str(self.root / "missing")))

    def test_acceptance_and_release(self):
        self.finish(False)

    def test_add_ticket_during_single_claim(self):
        self.finish(True)

    def test_dispatch_claim_cannot_use_single_release(self):
        path = self.ticket()
        self.token = self.call(*self.acquire)["token"]
        self.call("claim", self.feature, "01", "--worker", "w", "--base", "abc", *self.version(path))
        self.call(*self.update(path, "claimed", "pending"), "--reason", "exit", fail=True)
        self.call("release", self.feature, fail=True)

    def test_single_lease_survives_plain_update_to_pending(self):
        path = self.ticket()
        self.token = self.call(*self.start(path))["token"]
        added = self.ticket("02")
        self.call("update", *self.update(path, "claimed", "pending")[1:], "--reason", "exit")
        claim = ["claim", self.feature, "02", "--worker", "w", "--base", "abc",
                 *self.version(added)]
        files = (path, added, self.feature / ".sdd-owner", self.root / ".sdd-writer")
        before = list(map(self.version, files))
        self.assertIn("单票", str(self.call(*claim, fail=True)["errors"]))
        self.assertEqual(list(map(self.version, files)), before)
        self.call("release", self.feature)
        self.token = self.call(*self.acquire)["token"]
        self.assertEqual(self.call(*claim)["status"], "claimed")

    def test_single_cannot_reopen_or_unblock_other_ticket(self):
        self.token = self.call(*self.start(self.ticket()))["token"]
        other = self.ticket("02")
        body = other.read_text()
        for old in ("resolved", "blocked"):
            other.write_text(body.replace("status: pending", f"status: {old}\nreason: hold\nunblock_when: ok"))
            before = self.version(other)
            self.call("update", self.feature, "02", "--worker", "w", "--from", old,
                      "--to", "pending", "--reason", "restart", *before, fail=True)
            self.assertEqual(before, self.version(other))

    def finish(self, append):
        path = self.ticket()
        rev = self.call(*self.start(path))
        self.assertEqual(rev["status"], "claimed")
        self.token = rev["token"]
        if append:
            added = self.ticket("02")
            self.call("claim", self.feature, "02", "--worker", "other", "--base", "abc",
                      *self.version(added), fail=True)
        self.call(*self.update(path, "claimed", "resolved"), fail=True)
        self.call(*self.update(path, "claimed", "implemented"))
        self.call(*self.acquire, fail=True)
        self.call("release", self.feature, fail=True)
        claim = next(yaml.safe_load_all(path.read_text()))["claim"]
        context = dict(version="abc", dirty="clean", commands="test", environment="local")
        record = dict(**context, requirements=claim["requirements_digest"], results=["works"],
                      inputs="case", limitations="none", verdict="pass", baseline={},
                      failures={}, exceptions={}, scope="one", standards="pass", behavior="pass")
        context["published_issues"] = ["01", "02"] if append else ["01"]
        with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(context)):
            incomplete = record.copy()
            incomplete.pop("standards")
            test_tickets.Tickets.write(self, path, incomplete)
            from scripts.api import acceptance_errors
            self.assertTrue(acceptance_errors(self.feature, "01", context=context))
            self.call(*self.update(path, "implemented", "resolved"), fail=True)
            self.call("update", *self.update(path, "implemented", "resolved")[1:], fail=True)
            test_tickets.Tickets.write(self, path, record)
            self.call(*self.update(path, "implemented", "resolved"))
            self.assertEqual(self.call("status", self.feature)["state"], "implementing" if append else "completed")
        self.assertFalse((self.feature / "execution.yaml").exists())
        self.call(*self.acquire)

    def test_confirmed_restoration_releases_only_new_lease(self):
        path = self.ticket()
        self.fault(self.start(path), """
    if dst.suffix == '.md' and b'status: pending' in dst.read_bytes():
        dst.write_bytes(b'external')
    move(src,dst,exchange)
""")
        self.assertEqual(path.read_bytes(), b"external")
        for item in (self.feature / ".sdd-owner", self.root / ".sdd-writer"):
            self.assertIsNone(json.loads(item.read_bytes()))

    def test_repeated_external_edits_preserve_uncertain_ownership(self):
        path = self.ticket()
        self.fault(self.start(path), """
    if dst.suffix == '.md':
        dst.write_bytes(b'external')
    move(src,dst,exchange)
""")
        self.assertEqual(path.read_bytes(), b"external")
        lease = json.loads((self.feature / ".sdd-owner").read_bytes())
        self.assertIsNotNone(lease)
        self.assertEqual(lease, json.loads((self.root / ".sdd-writer").read_bytes()))

    def test_edit_during_last_verification_leaves_no_lease(self):
        path = self.ticket()
        self.fault(self.start(path), """
    move(src, dst, exchange)
    if dst.name == '.sdd-owner':
        check = ownership.verify
        def inject_check(file, expected):
            if file.suffix == '.md':
                file.write_text('external')
            check(file, expected)
        ownership.verify = inject_check
""")
        self.assertEqual(path.read_text(), "external")
        for item in (self.feature / ".sdd-owner", self.root / ".sdd-writer"):
            self.assertIsNone(json.loads(item.read_bytes()))

    def test_interleaved_edit_does_not_strand_single_claim(self):
        path = self.ticket()
        start = self.start(path)
        self.fault(start, """
    move(src,dst,exchange)
    if dst.name == '.sdd-owner':
        (dst.parent / 'execution.yaml').write_text('other: {format_version: 1}')
""")
        self.assertEqual(start, self.start(path))
        self.call(*start, fail=True)
        record = self.feature / 'execution.yaml'
        self.assertEqual(record.read_text(), 'other: {format_version: 1}')
        record.rename(self.root / 'quarantined.yaml')
        self.call(*start)

    def test_failure_before_ticket_publish_releases_only_new_reservation(self):
        path = self.ticket()
        start = self.start(path)
        self.fault(start, """
    if dst.suffix == '.md':
        raise OSError('disk full')
    move(src,dst,exchange)
""")
        self.assertEqual(start, self.start(path))
        self.call(*start)

    def test_invalid_snapshot_or_multiple_tickets_do_not_reserve(self):
        path = self.ticket()
        start = self.start(path)
        self.call(*start[:-1], "wrong", fail=True)
        self.ticket("02")
        self.call(*start, fail=True)
        self.assertFalse((self.feature / ".sdd-owner").exists())
        self.assertFalse((self.root / ".sdd-writer").exists())

    def test_competing_workers_and_dispatch(self):
        path = self.ticket()
        start = self.start(path)
        winner = self.call(*start, race=True)
        held = [path, self.feature / ".sdd-owner", self.root / ".sdd-writer"]
        before = [self.version(p) for p in held]
        self.call(*start, fail=True)
        self.call(*self.update(path, "claimed", "implemented"), fail=True)
        self.call("release", self.feature, fail=True)
        self.call("acquire", self.other, *self.acquire[2:], fail=True)
        self.assertEqual(before, [self.version(p) for p in held])
        self.token = winner["token"]
        self.call(*self.update(path, "claimed", "pending"), "--reason", "verified exit")
        jobs = [self.invoke(self.start(path)), self.invoke(self.acquire)]
        for job in jobs:
            job.stdin.write("\n")
            job.stdin.flush()
        results = [json.loads(job.communicate(timeout=10)[0]) for job in jobs]
        self.assertEqual(sorted(job.returncode for job in jobs), [0, 1])
        self.assertEqual(results[0]["ok"], "status: claimed" in path.read_text())
        self.assertNotIn("token", results[0] if not results[0]["ok"] else results[1])

    def test_infer_git_base_issue_and_run(self):
        path = self.ticket()
        def git(*args):
            return subprocess.check_output(["git", "-C", self.root, *args], text=True).strip()
        git("init", "-q")
        git("-c", "user.name=test", "-c", "user.email=test@example.com", "commit", "--no-gpg-sign",
            "--allow-empty", "-m", "base")
        self.call("single-claim", self.feature, "--workspace", self.root, "--worker", "w",
                  *self.version(path), race=True)
        claim = yaml.safe_load(path.read_text().split("---")[1])["claim"]
        self.assertEqual(claim["base"], git("rev-parse", "HEAD"))
        self.assertTrue(claim["run"])
