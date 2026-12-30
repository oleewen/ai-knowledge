"""B41 · 只使用本次演练生成的四个临时 Git 库。"""
import json
import subprocess
import unittest

from federation_rehearsal_21 import Rehearsal


class Cutover(unittest.TestCase):
    def setUp(self):
        self.drill = Rehearsal()
        self.addCleanup(self.drill.close)
        self.plan = self.drill.plan(executor="演练员甲", acceptor="验收员乙")

    def test_named_people_and_approved_plan_required_before_pause(self):
        for field in ("executor", "acceptor"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.drill.plan(**{"executor": "甲", "acceptor": "乙", field: " "})
        other = self.drill.plan(executor="丙", acceptor="验收员乙")
        for approval in ("", other.digest):
            with self.subTest(approval=approval), self.assertRaisesRegex(ValueError, "批准"):
                self.drill.cutover(self.plan, approval, self.fail)
        self.assertFalse(self.drill.paused)

    def test_every_repo_must_be_reachable_at_its_full_pin(self):
        pins = dict(self.plan.pins)
        self.assertEqual(list(pins), ["enterprise", "business", "system", "application"])
        for pin in pins.values():
            self.assertRegex(pin, "^[a-f0-9]{40}$")
        app = self.drill.root / "application"
        offline = app.rename(self.drill.root / "offline")
        with self.assertRaisesRegex(ValueError, "UNVERIFIED.*application"):
            self.drill.cutover(self.plan, self.plan.digest, self.fail)
        self.assertFalse(self.drill.paused)
        offline.rename(app)
        subprocess.run(["git", "-C", app, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                        "commit", "-qm", "same files, stale approval", "--allow-empty"], check=True)
        with self.assertRaisesRegex(ValueError, "application"):
            self.drill.cutover(self.plan, self.plan.digest, self.fail)
        self.assertFalse(self.drill.paused)

    def assert_paused(self):
        self.assertTrue(self.drill.paused)
        for write in (False, True):
            with self.assertRaises(BlockingIOError), self.drill.access(write=write):
                self.fail("维护中不得读写")

    def indexes(self):
        return {layer: json.loads((self.drill.root / layer / "index.json").read_bytes())
                for layer, _ in self.plan.pins}

    def accept(self, version):
        self.assert_paused()
        self.assertEqual({row["model"] for row in self.indexes().values()}, {version})
        return {"acceptor": "验收员乙", "checks": "PASS", "identity": "PASS"}

    def test_single_window_switches_all_before_acceptance(self):
        old = self.indexes()
        self.assertEqual({row["model"] for row in old.values()}, {"definitions-1"})
        steps = []

        def observe(layer):
            self.assert_paused()
            steps.append(layer)

        self.assertEqual(self.drill.cutover(self.plan, self.plan.digest, self.accept, progress=observe),
                         "definitions-2")
        self.assertEqual(steps, ["enterprise", "business", "system", "application"])
        with self.drill.access(write=True):
            new = self.indexes()
        self.assertEqual(sum(len(row["entities"]) for row in new.values()), 31)
        for layer, pin in self.plan.pins:
            self.assertEqual(new[layer]["commit"], pin)
            self.assertEqual(new[layer]["model"], "definitions-2")
            self.assertEqual(new[layer]["runtime"], "UNVERIFIED")
            self.assertEqual(new[layer]["entities"].keys(), old[layer]["entities"].keys())
        self.assertIn(["object", "AGG-ORDER"], new["business"]["entities"]["BO-ORDER"]["incoming"])

    def snapshot(self):
        return {path.relative_to(self.drill.root): (path.read_bytes(), path.stat().st_mode,
                                                   path.stat().st_mtime_ns)
                for layer, _ in self.plan.pins for path in (self.drill.root / layer).rglob("*")
                if ".git" not in path.parts and path.is_file()}

    def test_interrupted_halfway_restores_exact_snapshot_then_rechecks(self):
        before = self.snapshot()
        reviews = []

        def interrupt(layer):
            if layer == "business":
                self.assert_paused()
                self.assertEqual([row["model"] for row in self.indexes().values()],
                                 ["definitions-2"] * 2 + ["definitions-1"] * 2)
                raise InterruptedError("模拟中断")

        def review(version):
            self.assertEqual(self.snapshot(), before)
            reviews.append(version)
            return self.accept(version)

        self.assertEqual(self.drill.cutover(self.plan, self.plan.digest, review, progress=interrupt),
                         "definitions-1")
        self.assertEqual(reviews, ["definitions-1"])
        self.assertIn("模拟中断", self.drill.failure)
        with self.drill.access():
            self.assertEqual(self.snapshot(), before)

    def test_external_edits_survive_and_block_resume(self):
        root = self.drill.root
        controlled = root / "enterprise/index.json"
        unrelated = root / "system/field-note"
        before = (root / "business/index.json").read_bytes()

        def edit(layer):
            if layer == "business":
                controlled.write_bytes(b"external")
                unrelated.write_bytes(b"keep")

        with self.assertRaisesRegex(ValueError, "外改"):
            self.drill.cutover(self.plan, self.plan.digest, self.fail, progress=edit)
        self.assert_paused()
        self.assertEqual(controlled.read_bytes(), b"external")
        self.assertEqual(unrelated.read_bytes(), b"keep")
        self.assertEqual((root / "business/index.json").read_bytes(), before)

    def test_missing_evidence_failed_check_or_uncertain_identity_triggers_rollback(self):
        before = self.snapshot()
        for problem in (None, {"checks": "FAIL"}, {"identity": "UNVERIFIED"}):
            reviews = []

            def review(version):
                reviews.append(version)
                result = self.accept(version)
                if version == "definitions-1":
                    return result
                return None if problem is None else result | problem

            with self.subTest(problem=problem):
                self.assertEqual(self.drill.cutover(self.plan, self.plan.digest, review), "definitions-1")
                self.assertEqual(reviews, ["definitions-2", "definitions-1"])
                self.assertEqual(self.snapshot(), before)
                self.assertFalse(self.drill.paused)

    def test_restored_files_without_named_signoff_stay_paused(self):
        before = self.snapshot()

        def unsigned(version):
            return self.accept(version) | {"acceptor": "其他人"}

        with self.assertRaisesRegex(ValueError, "验收"):
            self.drill.cutover(self.plan, self.plan.digest, unsigned)
        self.assertEqual(self.snapshot(), before)
        self.assert_paused()

    def test_changed_pause_evidence_cannot_authorize_resume(self):
        record = self.drill.root / "paused"
        before = self.snapshot()

        def changed(version):
            result = self.accept(version)
            record.write_text("external")
            return result

        with self.assertRaisesRegex(ValueError, "暂停记录"):
            self.drill.cutover(self.plan, self.plan.digest, changed)
        self.assert_paused()
        self.assertEqual(record.read_text(), "external")
        self.assertEqual(self.snapshot(), before)
