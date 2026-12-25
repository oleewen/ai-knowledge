"""Shell runner must not leak enclosing Git repository state to test cases."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

TESTING = Path(__file__).resolve().parents[1]
TEST_CORE = TESTING / "test-core.sh"


def _clean_env():
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env["GIT_CONFIG_GLOBAL"] = os.devnull
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    return env


class GitRunnerIsolationTests(unittest.TestCase):
    def test_test_core_invocation_does_not_expose_parent_git_repository(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            case = root / "probe.sh"
            case.write_text(
                "#!/usr/bin/env bash\n"
                "set -euo pipefail\n"
                "for name in GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_CONFIG_COUNT "
                "GIT_CONFIG_KEY_0 GIT_CONFIG_VALUE_0 GIT_AUTHOR_NAME "
                "GIT_CONFIG_PARAMETERS GIT_PREFIX; do\n"
                "  [[ -z \"${!name:-}\" ]] || { echo \"leaked $name\"; exit 1; }\n"
                "done\n"
                "[[ \"${GIT_REPO_URL:-}\" == local/repo ]] || { echo \"dropped GIT_REPO_URL\"; exit 1; }\n"
                "[[ \"${GIT_REF:-}\" == HEAD ]] || { echo \"dropped GIT_REF\"; exit 1; }\n"
                "echo isolated\n",
                encoding="utf-8",
            )
            env = dict(os.environ)
            env.update(
                GIT_DIR="/tmp/outer/.git",
                GIT_WORK_TREE="/tmp/outer",
                GIT_INDEX_FILE="/tmp/outer/.git/index",
                GIT_CONFIG_COUNT="1",
                GIT_CONFIG_KEY_0="user.name",
                GIT_CONFIG_VALUE_0="outer",
                GIT_AUTHOR_NAME="outer",
                GIT_CONFIG_PARAMETERS="'user.email'='outer@example.com'",
                GIT_PREFIX="outer/",
                GIT_REPO_URL="local/repo",
                GIT_REF="HEAD",
            )
            bash5 = os.environ.get("BASH5") or "/opt/homebrew/bin/bash"
            result = subprocess.run(
                [bash5, "-c",
                 'source "$1"; TEST_JOBS=1; test_run_case_suite "隔离" "$BASH" "$2"',
                 "bash", str(TEST_CORE), str(case)],
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("isolated", result.stdout)


if __name__ == "__main__":
    unittest.main()
