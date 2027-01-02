import json
import os
import unittest
from unittest.mock import patch

from execution import test_single
from execution.test_ownership import version


class Session(unittest.TestCase):
    setUp = test_single.Single.setUp
    invoke = test_single.Single.invoke
    call = test_single.Single.call
    ticket = test_single.Single.ticket
    start = test_single.Single.start
    version = test_single.Single.version

    def test_unverified_host_is_manual_even_with_token(self):
        with patch.dict(os.environ, CODEX_THREAD_ID="fake", CODEX_SESSION_ID="r"):
            self.token = self.call(*self.acquire)["token"]
            pair = [self.feature / ".sdd-owner", self.root / ".sdd-writer"]
            before = list(map(version, pair))
            result = self.call("session", self.feature)
            self.assertEqual(result["action"], "continue")
            self.assertEqual(result["identity"], "unknown")
            self.assertEqual(result["credential"], "valid")
            self.assertEqual(result["options"], [])
            self.assertEqual(before, list(map(version, pair)))
            for path in pair:
                self.assertIsNone(json.loads(path.read_bytes())["session"])
                self.assertNotIn(self.token, path.read_text())

    def test_legacy_pair_and_conflict(self):
        self.assertEqual(self.call("session", self.feature)["action"], "unoccupied")
        self.token = self.call(*self.acquire)["token"]
        lease = self.feature / ".sdd-owner"
        writer = self.root / ".sdd-writer"
        legacy = json.loads(lease.read_bytes())
        del legacy["session"]
        lease.write_text(json.dumps(legacy))
        self.call("session", self.feature, fail=True)
        writer.write_bytes(lease.read_bytes())
        self.assertEqual(self.call("session", self.feature)["action"], "continue")
        self.call("release", self.feature)

    def test_verified_host_for_both_modes(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from scripts.lib.cli import main

        def run(identity, *args):
            output = StringIO()
            with patch("scripts.lib.recovery.session.verified_identity", return_value=identity), \
                    patch.dict(os.environ, SDD_TOKEN=self.token), redirect_stdout(output):
                self.assertEqual(main(list(map(str, args))), 0, output.getvalue())
            return json.loads(output.getvalue())

        original = dict(machine="local", host="editor", thread="one")
        for args in (self.acquire, self.start(self.ticket())):
            self.token = run(original, *args)["token"]
            lease = self.feature / ".sdd-owner"
            self.assertEqual(json.loads(lease.read_bytes())["session"], original)
            self.assertNotIn(self.token, lease.read_text())
            before = version(lease)
            result = run(original, "session", self.feature)
            self.assertEqual(result["action"], "continue")
            self.assertEqual(result["identity"], "same")
            self.assertEqual(result["credential"], "valid")
            self.assertEqual(result["options"], [])
            self.assertEqual(before, version(lease))
            other = dict(original, thread="two")
            result = run(other, "session", self.feature)
            self.assertEqual(result["action"], "continue")
            self.assertEqual(result["identity"], "different")
            self.assertEqual(result["credential"], "valid")
            self.assertEqual(result["options"], [])
            for identity, expected in ((None, "unknown"), (dict(original, machine="remote"), "different")):
                result = run(identity, "session", self.feature)
                self.assertEqual(result["action"], "continue")
                self.assertEqual(result["identity"], expected)
                self.assertEqual(result["credential"], "valid")
            self.token, saved = "", self.token
            result = run(original, "session", self.feature)
            self.assertEqual(result["action"], "manual")
            self.assertEqual(result["identity"], "same")
            self.assertEqual(result["credential"], "missing")
            self.assertEqual(result["options"], ["force_transfer"])
            result = run(other, "session", self.feature)
            self.assertEqual(result["options"], ["provide_token", "force_transfer"])
            self.token = "wrong"
            result = run(other, "session", self.feature)
            self.assertEqual(result["credential"], "invalid")
            self.assertEqual(result["options"], ["force_transfer"])
            self.token = saved
            self.assertEqual(before, version(lease))
            if args == self.acquire:
                self.call("release", self.feature)
