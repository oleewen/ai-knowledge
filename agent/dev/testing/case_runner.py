"""Run unittest discovery in a fresh interpreter and retain per-process evidence."""
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest


def case_ids(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from case_ids(test)
        else:
            yield test.id()


class TimedResult(unittest.TextTestResult):
    def startTest(self, test):
        super().startTest(test)
        self.started = time.perf_counter()
        self.passed = False
        self.passed_subtests = 0

    def addSuccess(self, test):
        self.passed = True
        super().addSuccess(test)

    def addSubTest(self, test, subtest, err):
        if err is None:
            self.passed_subtests += 1
        super().addSubTest(test, subtest, err)

    def stopTest(self, test):
        elapsed = time.perf_counter() - self.started
        self.timings.append(dict(id=test.id(), duration_ms=round(elapsed * 1000, 3),
                                 passed=self.passed, passed_subtests=self.passed_subtests))
        super().stopTest(test)


class Runner(unittest.TextTestRunner):
    resultclass = TimedResult

    def _makeResult(self):
        result = super()._makeResult()
        result.timings = []
        return result

    def run(self, test):
        collected = list(case_ids(test))
        result = super().run(test)
        result.collected = collected
        return result


if __name__ == "__main__":
    directory = Path(sys.argv.pop(1))
    sys.path[0] = os.getcwd()
    program = unittest.main(module=None, testRunner=Runner, exit=False)
    result = program.result
    code = 1 if not result.wasSuccessful() else (5 if not result.testsRun and not result.skipped else 0)
    directory.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=directory, delete=False) as stream:
        json.dump(dict(pid=os.getpid(), exit_code=code, collected=result.collected,
                       skipped=[t.id() for t, _ in result.skipped], timings=result.timings), stream)
    sys.exit(code)
