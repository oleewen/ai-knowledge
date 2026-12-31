"""U01 rehearsal only. Never restore paths in a live checkout."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import unittest
from zipfile import ZipFile

from modules.platform.distribution.resolution import dump_lock

DATA = json.loads(Path(__file__).with_name("baseline.json").read_bytes())
BASE = DATA["base"]
MANIFEST = "agent/skills/sdd/manifest.yaml"
LOCK = "manifest.lock"


def restore(copy, original, version, owner):
    if version != BASE or owner != "u01":
        raise ValueError("版本或归属不符")
    if copy.get(MANIFEST) != b"candidate manifest" or copy.get(LOCK) != b"candidate lock":
        raise ValueError("候选内容漂移")
    copy.update({MANIFEST: original[MANIFEST], LOCK: original[LOCK]})


class Restore(unittest.TestCase):
    def test_restore_owned_pair_only(self):
        archive = subprocess.check_output([
            "git", "archive", "--format=zip", BASE, "agent/skills/sdd",
            "agent/modules/core/foundation/common/markdown", "AGENTS.md",
        ])
        with ZipFile(BytesIO(archive)) as source:
            original = {name: source.read(name) for name in DATA["files"]}
            original["AGENTS.md"] = source.read("AGENTS.md")
        for name, digest in DATA["files"].items():
            self.assertEqual(sha256(original[name]).hexdigest(), digest, name)
        original[LOCK] = dump_lock(DATA["lock"])
        expected = original.copy()
        for name in ("AGENTS.md", "agent/skills/sdd/references/contracts/workspace.md"):
            expected[name] += b"\nlocal edit\n"
        expected["independent"] = b"other unit"
        candidate = expected.copy()
        candidate.update({MANIFEST: b"candidate manifest", LOCK: b"candidate lock"})
        for version, owner, lock in ((BASE, "u02", candidate[LOCK]),
                                     ("old", "u01", candidate[LOCK]),
                                     (BASE, "u01", b"external edit")):
            with self.subTest(version=version, owner=owner, lock=lock):
                copy = dict(candidate, **{LOCK: lock})
                before = copy.copy()
                with self.assertRaises(ValueError):
                    restore(copy, original, version, owner)
                self.assertEqual(copy, before)
        restore(candidate, original, BASE, "u01")
        self.assertEqual(candidate.keys(), expected.keys())
        for name, content in expected.items():
            self.assertEqual(candidate[name], content, name)
