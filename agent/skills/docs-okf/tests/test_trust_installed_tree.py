"""docs-okf must fail with a diagnostic when the shared tools tree is missing."""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parents[3]
OKF_INDEX = REPO_ROOT / "agent/skills/docs-okf/scripts/okf_index"
TOOLS = REPO_ROOT / "agent/scripts/tools"

IMPORT_SCRIPT = "import sys\nsys.path.insert(0, %r)\nimport okf_index.trust\nprint('imported')\n"


class InstalledTreeTrustTests(unittest.TestCase):
    def _installed_tree(self, root: Path, *, with_shared_tools: bool) -> Path:
        target = root / "agent/skills/docs-okf/scripts/okf_index"
        target.parent.mkdir(parents=True)
        shutil.copytree(OKF_INDEX, target, ignore=shutil.ignore_patterns("__pycache__"))
        if with_shared_tools:
            shutil.copytree(
                TOOLS,
                root / "agent/scripts/tools",
                ignore=shutil.ignore_patterns("__pycache__"),
            )
        return target.parent

    def _import(self, root: Path, scripts: Path) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-S", "-B", "-c", IMPORT_SCRIPT % str(scripts)],
            cwd=str(root),
            capture_output=True,
            text=True,
            env={"PYTHONPATH": "", "PYTHONDONTWRITEBYTECODE": "1"},
        )

    def test_missing_shared_tools_tree_raises_diagnostic_import_error(self):
        with tempfile.TemporaryDirectory(prefix="okf-installed-tree-") as tmp:
            root = Path(tmp)
            scripts = self._installed_tree(root, with_shared_tools=False)
            result = self._import(root, scripts)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("ImportError", result.stderr)
        self.assertIn("knowledge_validation/trust_v2.py", result.stderr)
        self.assertIn("共享工具树", result.stderr)

    def test_incompatible_shared_tree_version_raises_diagnostic_import_error(self):
        with tempfile.TemporaryDirectory(prefix="okf-installed-tree-version-") as tmp:
            root = Path(tmp)
            scripts = self._installed_tree(root, with_shared_tools=True)
            stub = root / "agent/scripts/tools/knowledge_validation/trust_v2.py"
            exported = (
                "AGGREGATE_PRIORITY",
                "FRESHNESS_WEIGHT",
                "MEDIUM_SCORE_CAP",
                "STATUSES",
                "TrustScore",
                "WEIGHTS",
                "_AGGREGATE_PRIORITY",
                "_FRESHNESS_WEIGHT",
                "_MEDIUM_SCORE_CAP",
                "_STATUSES",
                "_WEIGHTS",
                "_clamp",
                "_freshness",
                "_label_for",
                "_parse_timestamp",
                "_percentage",
                "_resolve_now",
                "_round_half_up",
                "_status_factor",
                "aggregate_status",
                "score_entity",
            )
            stub.write_text(
                'FORMULA = "ai-knowledge/trust-v1"\n'
                + "".join(f"{name} = object()\n" for name in exported),
                encoding="utf-8",
            )
            result = self._import(root, scripts)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("ImportError", result.stderr)
        self.assertIn("ai-knowledge/trust-v2", result.stderr)
        self.assertIn("版本不兼容", result.stderr)

    def test_synced_shared_tools_tree_imports(self):
        with tempfile.TemporaryDirectory(prefix="okf-installed-tree-ok-") as tmp:
            root = Path(tmp)
            scripts = self._installed_tree(root, with_shared_tools=True)
            result = self._import(root, scripts)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("imported", result.stdout)


if __name__ == "__main__":
    unittest.main()
