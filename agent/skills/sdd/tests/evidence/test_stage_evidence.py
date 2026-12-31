import hashlib
import tempfile

import yaml

from support.stage_support import DATA, EvidenceCase


class StageEvidence(EvidenceCase):
    def snapshot(self):
        return {p.relative_to(self.root): hashlib.sha256(p.read_bytes()).hexdigest()
                if p.is_file() else None for p in self.root.rglob("*")}

    def test_preview_append_reopen(self):
        new = ("evidence-append", "--new", "交付")
        self.call(*new, "--dry-run")
        self.assertEqual(self.snapshot(), {})
        task = self.call(*new)["task"]
        folder = self.root / ".sdd/evidence" / task
        first, = folder.glob("*.md")
        before = first.read_bytes()
        _, header, body = before.decode().split("---\n", 2)
        self.assertEqual(yaml.safe_load(header)["task"], task)
        self.assertIn(DATA["body"], body)
        self.call("evidence-append", "--task", task, data=dict(DATA, result="passed"))
        snapshot = self.snapshot()
        self.call("evidence-append", "--task", task, "--dry-run")
        records = self.call("evidence-read", "--task", task)["records"]
        self.assertEqual([r["result"] for r in records], ["blocked", "passed"])
        self.assertEqual([r["sequence"] for r in records], [1, 2])
        self.assertEqual(first.read_bytes(), before)
        self.assertEqual(self.snapshot(), snapshot)

    def test_only_coordinator_appends_and_same_names_stay_separate(self):
        new = ("evidence-append", "--new", "demo")
        a, b = [self.call(*new)["task"] for _ in range(2)]
        self.assertNotEqual(a, b)
        for worker in ("worker1", "worker2"):
            with tempfile.TemporaryDirectory(dir=self.root) as temp:
                self.call("evidence-append", "--task", a, cwd=temp, expected=1)
                self.call("evidence-append", "--task", a, data=dict(DATA, body=worker))
        records = self.call("evidence-read", "--task", a)["records"]
        self.assertEqual([r["body"] for r in records[1:]], ["worker1", "worker2"])
        self.assertEqual(len(self.call("evidence-read", "--task", b)["records"]), 1)

    def test_redirected_evidence_root_is_rejected(self):
        outside = self.root / "outside"
        outside.mkdir()
        (self.root / ".sdd").symlink_to(outside)
        self.call("evidence-append", "--new", "demo", expected=1)
        self.assertEqual(list(outside.iterdir()), [])
