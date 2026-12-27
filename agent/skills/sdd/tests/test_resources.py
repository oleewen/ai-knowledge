"""Run dispatch.py --preflight before claiming, --accept before integration.

Keep the approved declaration unchanged. Supply active declarations from all
running tickets. Use absolute paths for shared directories and stable service
IDs for databases. Unknown scope is null. No mode grants or releases ownership.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/dispatch.py"


class Resources(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.a = self.root / "a"
        self.b = self.root / "b"
        self.a.mkdir()
        self.git("init", "-q")
        (self.a / "schema").mkdir()
        (self.a / "schema/model").write_text("base")
        self.base = self.commit()
        self.git("worktree", "add", "--detach", str(self.b))

    def git(self, *args):
        return subprocess.check_output(["git", "-C", self.a, *args], text=True).strip()

    def commit(self):
        self.git("add", "-A")
        self.git("-c", "user.name=test", "-c", "user.email=test@example.org",
                 "commit", "-qm", "fixture")
        return self.git("rev-parse", "HEAD")

    def check(self, mode, code=0, **payload):
        proc = subprocess.run([sys.executable, SCRIPT, mode], input=json.dumps(payload),
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, code, proc.stderr or proc.stdout)
        return json.loads(proc.stdout)

    def test_cross_tree(self):
        (self.b / "alias").symlink_to("schema")
        first = dict(workspace=str(self.a), writes=["schema/model"],
                     shared=[str(self.root / "cache")], databases=["test"], ports=[8080])
        for overlap in (dict(writes=["schema/model"]), dict(writes=["alias"]),
                        dict(shared=[str(self.root / "cache/sub")]),
                        dict(databases=["test"]), dict(ports=[8080])):
            peer = dict(workspace=str(self.b), writes=["schema2"])
            data = dict(ready=["1", "2"], active=[], candidates={"1": first, "2": peer})
            self.assertEqual(self.check("--preflight", **data)["batch"], ["1", "2"])
            peer.update(overlap)
            self.assertEqual(self.check("--preflight", **data)["batch"], ["1"])
            self.assertEqual(self.check("--preflight", ready=["2"], active=[first],
                                        candidates={"2": peer})["batch"], [])
        for unknown in (None, dict(workspace=str(self.b))):
            data["candidates"]["2"] = unknown
            self.assertEqual(self.check("--preflight", 1, **data)["batch"], [])
            self.assertEqual(self.check("--preflight", serial_safe=True, **data)["batch"], ["1"])

    def test_accept_checks_both_sides_of_rename_and_keeps_evidence(self):
        scope = dict(workspace=str(self.a), writes=["schema"])
        (self.a / "schema/model").write_text("changed")
        data = dict(declaration=scope, base=self.base, candidate=self.commit())
        self.assertEqual(self.check("--accept", **data)["changed"], ["schema/model"])
        (self.a / "schema/model").rename(self.a / "schema2")
        data["candidate"] = self.commit()
        result = self.check("--accept", 1, **data)
        self.assertEqual(result["changed"], ["schema/model", "schema2"])
        self.assertEqual(result["outside"], ["schema2"])
        self.assertEqual(self.git("rev-parse", "HEAD"), data["candidate"])
        self.assertEqual(self.git("status", "--porcelain"), "")
        scope["writes"] = ["schema2"]
        self.assertEqual(self.check("--accept", 1, **data)["outside"], ["schema/model"])
        data["base"] = "HEAD"
        self.assertIn("error", self.check("--accept", 1, **data))
