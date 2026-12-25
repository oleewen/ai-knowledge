"""Dynamic FSD ownership labels derived from registered APP/MS entities."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from test_validation import ROOT, v2_entity


class FunctionLabelsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="function-labels-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.repo = self.base / "repo"
        self.doc = self.repo / "docs"
        self.doc.mkdir(parents=True)
        (self.base / "agents").mkdir()
        (self.base / "agents/configs").write_text(f"WORK_SPACE={self.base}\n", encoding="utf-8")
        self.config()

    def config(self, layer: str = "system"):
        (self.repo / ".docsconfig").write_text(
            f"AGENT_ROOT={self.base}\nAGENT_DIR=agents\nREPO_DIR=repo\nDOC_DIR=docs\nKNOWLEDGE_TYPE={layer}\n",
            encoding="utf-8",
        )

    def put(self, relative: str, text: str):
        path = self.doc / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def put_app(self, app: str, ms: str | None = None, relations: str = ""):
        self.put(
            f"knowledge/application/SYS-A/{app}/{app}.md",
            v2_entity(app, "APP", "application", "system"),
        )
        if ms:
            full = f"{app}/{ms}"
            self.put(
                f"knowledge/application/SYS-A/{app}/{ms}/{ms}.md",
                v2_entity(full, "MS", "application", "system", relations or f"- implements_to: {app}"),
            )

    def run_labels(self, cwd: Path | None = None, cli=None):
        cli = cli or ROOT / "agent/dev/tooling/tools/function_labels.py"
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        if Path("/opt/homebrew/bin/bash").is_file():
            env["KNOWLEDGE_VALIDATION_BASH"] = "/opt/homebrew/bin/bash"
        result = subprocess.run(
            [os.environ.get("PYTHON", "python3"), "-B", str(cli), "--docs-dir", str(self.doc)],
            cwd=cwd or self.repo,
            text=True,
            capture_output=True,
            env=env,
        )
        return result

    def test_installed_legacy_command_requires_public_export(self):
        cli = self.base / "agents/scripts/tools/function_labels.py"
        cli.parent.mkdir(parents=True)
        shutil.copy(ROOT / "agent/dev/tooling/tools/function_labels.py", cli)
        result = self.run_labels(cli=cli)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("modules/sdx/architecture/labels.py", result.stderr)

    def test_shell_writes_same_labels_without_dev_or_legacy_tools(self):
        self.put_app("APP-SHOP", "MS-CART")
        expected = "shop\nshop-cart\n"
        legacy = self.run_labels()
        self.assertEqual(legacy.returncode, 0, legacy.stderr)
        self.assertEqual(legacy.stdout, expected)
        source = ROOT / "agent"
        installed = self.base / "agents"
        shutil.copytree(source / "modules", installed / "modules",
                        ignore=shutil.ignore_patterns("tests", "dev", "__pycache__"))
        for home in (installed, source):
            with self.subTest(home=home):
                output = self.base / (home.name + ".labels")
                result = subprocess.run(
                    [os.environ.get("KNOWLEDGE_VALIDATION_BASH", "bash"), "-c",
                     'source "$1/modules/core/foundation/scripts/lib/function_labels.sh" && '
                     'function_labels_write "$1" "$2" "$3"',
                     "labels", home, self.doc, output],
                    cwd=self.repo, text=True, capture_output=True,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(output.read_text(), expected)

    def test_derives_combined_and_deduplicated_labels(self):
        self.put_app("APP-SAMPLE-SERVICE", "MS-SAMPLE-ORDER")
        self.put_app("APP-SAMPLE-QUOTE", "MS-SAMPLE-QUOTE")
        self.put_app("APP-SAMPLE-APP", "MS-SAMPLE-MS")

        result = self.run_labels()
        self.assertEqual(result.returncode, 0, result.stderr)
        labels = set(result.stdout.splitlines())
        self.assertIn("sample-service-sample-order", labels)
        self.assertIn("sample-quote", labels)
        self.assertIn("sample-app-sample-ms", labels)

    def test_colliding_labels_fail_closed(self):
        self.put_app("APP-COLLIDE-A-B")
        self.put_app("APP-COLLIDE-A", "MS-B")

        result = self.run_labels()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("冲突", result.stderr)

    def test_invalid_docsconfig_fails_closed(self):
        self.put_app("APP-SAMPLE-APP", "MS-SAMPLE-MS")
        self.config()
        config = self.repo / ".docsconfig"
        config.write_text(config.read_text(encoding="utf-8").replace("AGENT_DIR=agents", "AGENT_DIR=missing"), encoding="utf-8")
        result = self.run_labels()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("未找到工作区文件", result.stderr)

    def test_standalone_docs_root_derives_labels_without_docsconfig(self):
        # 独立安装夹具可不写 .docsconfig，按已登记 APP/MS 实体派生标签。
        self.put_app("APP-SAMPLE-APP", "MS-SAMPLE-MS")
        (self.repo / ".docsconfig").unlink()
        result = self.run_labels()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("sample-app-sample-ms", result.stdout)


if __name__ == "__main__":
    unittest.main()
