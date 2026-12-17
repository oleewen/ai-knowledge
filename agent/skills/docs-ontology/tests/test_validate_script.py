"""validate-ontology.sh must aggregate exit codes FAIL-first, usage highest."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parents[3]
SCRIPT = REPO_ROOT / "agent/dev/tooling/tools/validate-ontology.sh"
PERSPECTIVES = ("business", "product", "application", "data", "technical")

STUB_GENERATE = "#!/usr/bin/env python3\nimport sys\nsys.exit(0)\n"
# The script gates on the RDF dependency stack before running any stub; the
# wrapper satisfies that gate so the aggregation test stays hermetic.
PYTHON_WRAPPER = """#!/bin/sh
case "$*" in
  *"import rdflib"*) exit 0 ;;
esac
exec "%s" "$@"
"""
STUB_VALIDATE = """#!/usr/bin/env python3
import sys

CODES = __CODES__
perspective = sys.argv[sys.argv.index("--perspective") + 1]
sys.exit(CODES[perspective])
"""


class ValidateOntologyAggregationTests(unittest.TestCase):
    def _run(self, codes: dict[str, int]) -> subprocess.CompletedProcess:
        with tempfile.TemporaryDirectory(prefix="validate-ontology-exit-") as tmp:
            root = Path(tmp)
            tools = root / "agent/dev/tooling/tools"
            tools.mkdir(parents=True)
            scripts = root / "agent/skills/docs-ontology/scripts"
            scripts.mkdir(parents=True)
            shutil.copy2(SCRIPT, tools / "validate-ontology.sh")
            (scripts / "generate.py").write_text(STUB_GENERATE, encoding="utf-8")
            (scripts / "validate.py").write_text(
                STUB_VALIDATE.replace("__CODES__", repr(codes)), encoding="utf-8"
            )
            wrapper = root / "python-wrapper"
            wrapper.write_text(PYTHON_WRAPPER % sys.executable, encoding="utf-8")
            wrapper.chmod(0o755)
            env = dict(os.environ)
            env["KNOWLEDGE_PYTHON"] = str(wrapper)
            return subprocess.run(
                [shutil.which("bash") or "bash", str(tools / "validate-ontology.sh")],
                capture_output=True,
                text=True,
                env=env,
            )

    def test_fail_dominates_unverified(self):
        codes = {name: 0 for name in PERSPECTIVES}
        codes["business"] = 1
        codes["data"] = 2
        result = self._run(codes)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)

    def test_unverified_alone_is_two(self):
        codes = {name: 0 for name in PERSPECTIVES}
        codes["product"] = 2
        result = self._run(codes)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)

    def test_usage_error_dominates_fail(self):
        codes = {name: 0 for name in PERSPECTIVES}
        codes["business"] = 1
        codes["technical"] = 3
        result = self._run(codes)
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)

    def test_all_pass_is_zero(self):
        result = self._run({name: 0 for name in PERSPECTIVES})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
