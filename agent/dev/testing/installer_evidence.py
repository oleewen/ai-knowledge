"""Record installer node IDs in the existing Full log, once per pytest process."""
import json

_passed = []


def pytest_runtest_logreport(report):
    if report.when == "call" and report.passed:
        _passed.append(report.nodeid)


def pytest_sessionfinish(session):
    collected = [item.nodeid for item in session.items]
    print("\nINSTALLER_CASES " + json.dumps({"collected": collected, "passed": _passed}))
