"""Run one isolated cold/warm pair. See MEASUREMENT.md for the experiment."""
import json
import os
import sys
import tempfile
import time
from pathlib import Path
import unittest

from .measurement import diagnose
from .regression import Gate
from .tests.test_regression import TinyCheckout


def _sample(mode, phase, operation):
    steps = {}
    start = time.perf_counter()
    result = diagnose(steps.update, operation) if mode == "on" else operation()
    elapsed = time.perf_counter() - start
    return result, dict(phase=phase, mode=mode, seconds=round(elapsed, 6),
                        load=round(os.getloadavg()[0], 2),
                        steps={k: [n, round(t, 6)] for k, (n, t) in steps.items()})


class _Checkout(TinyCheckout, unittest.TestCase):
    pass


def gate_samples(mode):
    checkout = _Checkout()
    try:
        checkout.setUp()
        gate = Gate(checkout.repo)
        first, row = _sample(mode, "first", gate.ensure)
        yield row
        batch = gate.root / first["round_id"]
        full = batch / "full/report.json"
        before = full.stat().st_mtime_ns
        reused, row = _sample(mode, "reuse", Gate(checkout.repo).ensure)
        if first != reused:
            raise ValueError("round changed")
        yield row
        (batch / "integration").rename(batch / "held")
        repaired, row = _sample(mode, "repair", Gate(checkout.repo).ensure)
        if repaired["round_id"] != first["round_id"] or full.stat().st_mtime_ns != before:
            raise ValueError("full rerun")
        yield row
    finally:
        checkout.doCleanups()


CASES = {
    "model": "test_model_version_01.ModelVersionTests.test_write",
    "supply": "test_platform_supply_12.SupplyTests.test_portfolio",
    "release": "agent.dev.testing.tests.test_release_profile.ReleaseProfile.test_release_profile_ignores_model_reports",
}


def case_sample(mode, phase, name):
    suite = unittest.TestLoader().loadTestsFromName(name)
    result, row = _sample(mode, phase, lambda: suite(unittest.TestResult()))
    if not result.wasSuccessful() or result.testsRun != 1 or result.skipped:
        raise AssertionError((result.errors, result.failures, result.skipped))
    return dict(row, case=name)


def install_samples(mode):
    from agent.dev.integration.support import copy_meta_tree, isolated_install

    with tempfile.TemporaryDirectory() as root:
        home = Path(root) / "home"
        home.mkdir()
        source = Path(root) / "source"
        copy_meta_tree(Path(__file__).resolve().parents[3], source)

        def install():
            return isolated_install(source, home, "kn-build,kn-distill,kn-archive")

        for phase in ("install", "reinstall"):
            result, row = _sample(mode, phase, install)
            result.check_returncode()
            for name in ("kn-build", "kn-distill", "kn-archive"):
                if not (home / ".agents" / "skills" / name / "SKILL.md").is_file():
                    raise ValueError(name)
            yield row


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode not in ("on", "off"):
        raise SystemExit("expected on or off")
    for temperature in ("cold", "warm"):
        for sample in gate_samples(mode):
            print(json.dumps(dict(sample, temperature=temperature)), flush=True)
        for phase, name in CASES.items():
            sample = case_sample(mode, phase, name)
            print(json.dumps(dict(sample, temperature=temperature)), flush=True)
        for sample in install_samples(mode):
            print(json.dumps(dict(sample, temperature=temperature)), flush=True)
