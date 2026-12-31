"""Replay two isolated contributions and their joint acceptance."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Lock
import unittest

ROOT = Path(__file__).resolve().parents[2]


class Delivery(unittest.TestCase):
    def test_delivery_and_retro_are_reachable_from_stage_and_index(self):
        refs = ROOT / "references"
        index = (refs / "README.md").read_text()
        self.assertIn("](stages/delivery.md)", index)
        self.assertIn("](workflow.md#6-复盘改进)", index)
        self.assertIn("](../workflow.md#6-复盘改进)", (refs / "stages/delivery.md").read_text())

    def test_joint_acceptance(self):
        cases = json.loads((ROOT / "evals/implementation.json").read_text())["evals"]
        case = next(c for c in cases if c["id"] == "implement-spec-E02")["A07"]
        with TemporaryDirectory() as tmp, ThreadPoolExecutor(4) as pool:
            root = Path(tmp)
            start = Barrier(2, timeout=5)

            def prepare(name):
                folder = root / name
                folder.mkdir()
                start.wait()
                (folder / "policy").write_text(case["fix"][name])

            list(pool.map(prepare, ["identity", "delivery"]))
            policy = dict(identity="order", delivery="unsafe")
            inputs = case["events"]
            for owner in ["delivery", "identity", None]:
                seen, sent = set(), []
                gate = Barrier(len(inputs), timeout=5)
                lock = Lock()

                def notify(event):
                    key = event[policy["identity"]]
                    stale = key in seen
                    gate.wait()
                    with lock:
                        if (key in seen if policy["delivery"] == "atomic" else stale):
                            return
                        seen.add(key)
                        sent.append(event["parcel"])

                list(pool.map(notify, inputs))
                if owner is None:
                    self.assertCountEqual(sent, case["expected"])
                    break
                self.assertNotEqual(sorted(sent), case["expected"])
                self.assertEqual(len(sent), 3 if owner == "delivery" else 1)
                failure = root / owner / "failure.json"
                failure.write_text(json.dumps(dict(inputs=inputs, actual=sent, version=policy)))
                inputs = json.loads(failure.read_text())["inputs"]
                self.assertEqual(inputs, case["events"])
                policy[owner] = (root / owner / "policy").read_text()
