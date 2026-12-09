"""Local docs-okf and official OKF validator adapter tests."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shlex
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from okf_index.config import IndexConfig, resolve_config  # noqa: E402
from okf_index.validate import (  # noqa: E402
    ValidationReport,
    run_local,
    run_official,
    validate,
)


def _write_config(repo: Path, lines: list[str]) -> None:
    (repo / ".docsconfig").write_text("\n".join(lines) + "\n", encoding="utf-8")


class ValidationAdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = Path(self._tmp.name) / "repo"
        self.repo.mkdir()
        self.agent_root = self.repo / "agent-root"
        self.agent_root.mkdir()
        _write_config(self.repo, [
            "AGENT_ROOT=%s" % self.agent_root,
            "AGENT_DIR=.agents",
            "REPO_DIR=%s" % self.repo.name,
            "DOC_DIR=application",
            "KNOWLEDGE_TYPE=application",
        ])
        self.config = resolve_config(self.repo)
        self.assertIsInstance(self.config, IndexConfig)
        self._old_official = os.environ.pop("OKF_VALIDATE_PY", None)
        self.addCleanup(self._restore_official_env)

    def _restore_official_env(self) -> None:
        if self._old_official is None:
            os.environ.pop("OKF_VALIDATE_PY", None)
        else:
            os.environ["OKF_VALIDATE_PY"] = self._old_official

    def _local_script(self) -> Path:
        return (
            self.config.doc_root
            / self.config.agent_tree.name
            / "skills"
            / "docs-okf"
            / "scripts"
            / "okf-validate.sh"
        )

    def _write_local(self, body: str) -> Path:
        path = self._local_script()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
        path.chmod(0o755)
        return path

    def _write_validator(self, relative: str, payload: dict, exit_code: int = 0) -> Path:
        path = self.config.agent_tree / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            "import json, sys\n"
            "print(json.dumps(%r))\n"
            "raise SystemExit(%d)\n" % (payload, exit_code),
            encoding="utf-8",
        )
        return path

    def _write_bash(self, name: str, version: str, *, invoke: bool) -> Path:
        path = self.repo / name
        if invoke:
            runner = 'exec /bin/sh "$@"\n'
        else:
            runner = "exit 0\n"
        path.write_text(
            "#!/bin/sh\n"
            "if [ \"$1\" = \"-c\" ]; then\n"
            "  printf '%s'\n"
            "  exit 0\n"
            "fi\n"
            "%s" % (version, runner),
            encoding="utf-8",
        )
        path.chmod(0o755)
        return path

    def test_local_nonzero_is_failure(self) -> None:
        args_file = self.repo / "local-args.txt"
        self._write_local(
            "#!/usr/bin/env bash\n"
            "printf '%%s\\n' \"$@\" > %s\n"
            "echo local-failed >&2\n"
            "exit 4\n" % shlex.quote(str(args_file))
        )

        result = run_local(self.config)

        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["exit_code"], 4)
        self.assertTrue(result["errors"])
        self.assertIn("local-failed", "\n".join(result["errors"]) + result["message"])
        recorded = args_file.read_text(encoding="utf-8").splitlines()
        self.assertEqual(recorded, ["--knowledge", "application/knowledge"])

    def test_local_forwards_consumer_roots(self) -> None:
        args_file = self.repo / "consumer-args.txt"
        self._write_local(
            "#!/usr/bin/env bash\n"
            "printf '%%s\n' \"$@\" > %s\n"
            "exit 0\n" % shlex.quote(str(args_file))
        )

        result = run_local(self.config, consumer_roots=["consumer-a", "consumer-b"])

        self.assertTrue(result["ok"], result)
        self.assertEqual(
            args_file.read_text(encoding="utf-8").splitlines(),
            [
                "--knowledge", "application/knowledge",
                "--consumer-root", "consumer-a",
                "--consumer-root", "consumer-b",
            ],
        )

    def test_local_zero_stays_success(self) -> None:
        self._write_local("#!/usr/bin/env bash\nprintf 'warning: ignored\\n'\nexit 0\n")

        result = run_local(self.config)

        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["exit_code"], 0)
        self.assertEqual(result["errors"], [])

    def test_bash32_does_not_invoke_docs_okf(self) -> None:
        marker = self.repo / "docs-okf-invoked"
        self._write_local("#!/usr/bin/env bash\ntouch %s\nexit 0\n" % shlex.quote(str(marker)))
        fake = self._write_bash("bash32", "3.2.57(1)-release", invoke=True)
        with patch.dict(
            os.environ,
            {"BASH": str(fake), "KNOWLEDGE_VALIDATION_BASH": str(fake)},
            clear=False,
        ):
            with patch("okf_index.validate.shutil.which", return_value=str(fake)):
                with patch("okf_index.validate._BASH_FALLBACKS", ()):
                    result = run_local(self.config)

        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "FAIL")
        self.assertNotEqual(result["exit_code"], 0)
        self.assertIn("Bash 5", result["message"])
        self.assertIn("3.2", result["message"])
        self.assertFalse(marker.exists())

    def test_no_bash5_does_not_invoke_docs_okf(self) -> None:
        marker = self.repo / "docs-okf-invoked"
        self._write_local("#!/usr/bin/env bash\ntouch %s\nexit 0\n" % shlex.quote(str(marker)))
        with patch.dict(os.environ, {"BASH": "", "KNOWLEDGE_VALIDATION_BASH": ""}, clear=False):
            with patch("okf_index.validate.shutil.which", return_value=None):
                with patch("okf_index.validate._BASH_FALLBACKS", ()):
                    result = run_local(self.config)

        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("Bash 5", result["message"])
        self.assertFalse(marker.exists())

    def test_bash32_is_skipped_when_later_candidate_is_bash5(self) -> None:
        marker = self.repo / "docs-okf-invoked"
        self._write_local("#!/usr/bin/env bash\ntouch %s\nexit 0\n" % shlex.quote(str(marker)))
        old = self._write_bash("bash32", "3.2.57(1)-release", invoke=False)
        newer = self._write_bash("bash5", "5.2.0(1)-release", invoke=True)
        with patch.dict(
            os.environ,
            {"KNOWLEDGE_VALIDATION_BASH": str(old), "BASH": str(old)},
            clear=False,
        ):
            with patch("okf_index.validate.shutil.which", return_value=str(newer)):
                with patch("okf_index.validate._BASH_FALLBACKS", ()):
                    result = run_local(self.config)

        self.assertTrue(result["ok"])
        self.assertTrue(marker.exists())

    def test_official_errors_fail(self) -> None:
        self._write_validator(
            "skills/okf-generate/scripts/validate.py",
            {"errors": 1, "warnings": 0, "codes": ["E100"]},
            exit_code=1,
        )

        result = run_official(self.config)

        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["errors"], 1)
        self.assertIn("E100", result["codes"])

    def test_official_warning_count_passes(self) -> None:
        self._write_validator(
            "skills/okf-generate/scripts/validate.py",
            {"errors": 0, "warnings": 1},
            exit_code=0,
        )

        result = run_official(self.config)

        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["errors"], 0)
        self.assertEqual(result["warnings"], 1)

    def test_official_w120_w125_are_non_blocking(self) -> None:
        seen = self.repo / "official-argv.json"
        path = self.config.agent_tree / "skills" / "okf-generate" / "scripts" / "validate.py"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            "import json, sys\n"
            "open(%r, 'w', encoding='utf-8').write(json.dumps(sys.argv[1:]))\n"
            "print(json.dumps({'errors': 0, 'warnings': ["
            "{'code': 'W120'}, {'code': 'W125'}], 'codes': ['W120', 'W125']}))\n"
            "raise SystemExit(0)\n" % str(seen),
            encoding="utf-8",
        )

        result = run_official(self.config)

        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["exit_code"], 0)
        self.assertEqual(result["errors"], 0)
        self.assertEqual(result["codes"], ["W120", "W125"])
        argv = json.loads(seen.read_text(encoding="utf-8"))
        self.assertEqual(argv, [str(self.config.knowledge_root), "--json"])

    def test_official_error_list_fails_even_on_zero_exit(self) -> None:
        self._write_validator(
            "skills/okf-generate/scripts/validate.py",
            {"errors": [{"code": "E9", "message": "bad"}], "warnings": [{"code": "W120"}]},
            exit_code=0,
        )

        result = run_official(self.config)

        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(len(result["errors"]), 1)
        self.assertIn("W120", result["codes"])

    def test_missing_official_validator_is_not_run(self) -> None:
        result = run_official(self.config)

        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "NOT_RUN")
        self.assertEqual(result["exit_code"], 2)
        self.assertIn("validator", result["message"].lower())

    def test_explicit_missing_validator_does_not_fall_through(self) -> None:
        self._write_validator(
            "skills/okf-generate/scripts/validate.py",
            {"errors": 0, "warnings": 0},
        )
        missing = self.repo / "missing-validate.py"

        result = run_official(self.config, missing)

        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "NOT_RUN")
        self.assertEqual(result["exit_code"], 2)

    def test_official_resolution_order(self) -> None:
        generate = self._write_validator(
            "skills/okf-generate/scripts/validate.py",
            {"errors": 0, "warnings": 0, "codes": ["GENERATE"]},
        )
        legacy = self._write_validator(
            "skills/okf/scripts/validate.py",
            {"errors": 0, "warnings": 0, "codes": ["LEGACY"]},
        )
        env_path = self._write_validator(
            "env-validate.py",
            {"errors": 0, "warnings": 0, "codes": ["ENV"]},
        )
        explicit = self._write_validator(
            "explicit-validate.py",
            {"errors": 0, "warnings": 0, "codes": ["EXPLICIT"]},
        )

        self.assertEqual(run_official(self.config)["codes"], ["GENERATE"])
        generate.unlink()
        self.assertEqual(run_official(self.config)["codes"], ["LEGACY"])

        os.environ["OKF_VALIDATE_PY"] = str(env_path)
        self.assertEqual(run_official(self.config)["codes"], ["ENV"])
        self.assertEqual(run_official(self.config, explicit)["codes"], ["EXPLICIT"])
        self.assertTrue(legacy.is_file())

    def test_validate_keeps_local_failure_and_missing_official(self) -> None:
        self._write_local("#!/usr/bin/env bash\nexit 7\n")

        report = validate(self.config)

        self.assertIsInstance(report, ValidationReport)
        self.assertFalse(report.local["ok"])
        self.assertEqual(report.local["exit_code"], 7)
        self.assertEqual(report.local["status"], "FAIL")
        self.assertFalse(report.official["ok"])
        self.assertEqual(report.official["status"], "NOT_RUN")
        self.assertEqual(report.official["exit_code"], 2)
        self.assertIsNone(report.official_path)

    def test_validate_reports_official_path(self) -> None:
        path = self._write_validator(
            "skills/okf/scripts/validate.py",
            {"errors": 0, "warnings": 1, "codes": ["W125"]},
        )
        self._write_local("#!/usr/bin/env bash\nexit 0\n")

        report = validate(self.config)

        self.assertEqual(report.official_path, str(path))
        self.assertTrue(report.local["ok"])
        self.assertTrue(report.official["ok"])
        self.assertIn("W125", report.official["codes"])


if __name__ == "__main__":
    unittest.main()
