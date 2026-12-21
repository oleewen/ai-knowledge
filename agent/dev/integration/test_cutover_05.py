"""任务 5：语义引擎。领域扩展摘要错误时两个校验入口都失败，validate 不改目录。"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

AGENT = Path(__file__).resolve().parents[2]
REPO = AGENT.parent
ENGINE_MAIN = AGENT / "modules" / "knowledge" / "ontology" / "engine" / "cli" / "main.py"
ENGINE_ROOT = ENGINE_MAIN.parents[1]
SKILL_VALIDATE = AGENT / "modules" / "knowledge" / "ontology" / "cli" / "scripts" / "validate.py"
SHELL = AGENT / "dev" / "tooling" / "tools" / "validate-ontology.sh"
META_SCHEMA = AGENT / "modules" / "knowledge" / "ontology" / "model" / "schemas" / "schema.json"
INSTANCE_IMPORT = re.compile(
    r"(?m)^(?:from\s+identity\s+import|import\s+identity\b|.*knowledge[/.]instance)"
)


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ModuleNotFoundError(path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _tree_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*"), key=lambda item: item.relative_to(root).as_posix()):
        rel = path.relative_to(root).as_posix().encode()
        digest.update(rel)
        digest.update(b"\0")
        if path.is_symlink():
            digest.update(b"L")
            digest.update(os.readlink(path).encode())
        elif path.is_file():
            digest.update(b"F")
            digest.update(path.read_bytes())
        else:
            digest.update(b"D")
    return digest.hexdigest()


def _run_main(main, argv: list[str]) -> tuple[int, str]:
    stdout, stderr = StringIO(), StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = main(argv)
    return code, stdout.getvalue() + stderr.getvalue()


def _domain_document(digest: str) -> dict:
    return {
        "version": "2.0.0",
        "ontology_id": "ai-knowledge/domain/cutover-05",
        "namespace": "urn:ai-knowledge:domain:cutover-05:",
        "extends": {
            "id": "ai-knowledge/meta-ontology",
            "version": "2.0.0",
            "sha256": digest,
        },
        "classes": {},
        "properties": {"meta": {}, "data": {}, "relations": {}},
        "relations": {},
        "constraints": {},
        "cardinality": {},
        "profiles": {},
        "behaviors": {},
        "axioms": {},
        "build": {},
    }


class Cutover05Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="cutover-05-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.library = self.root / "library"
        (self.library / "ontology").mkdir(parents=True)
        (self.library / "knowledge").mkdir()
        document = _domain_document("f" * 64)
        (self.library / "ontology" / "schema.json").write_text(
            json.dumps(document, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    def test_wrong_domain_digest_fails_both_entries_without_writes(self):
        before = _tree_hash(self.library)
        meta_before = META_SCHEMA.read_bytes()
        engine = _load(ENGINE_MAIN, "ontology_engine_main_cutover_05")
        skill = _load(SKILL_VALIDATE, "docs_ontology_validate_cutover_05")
        argv = ["--docs-dir", str(self.library), "--skip-examples"]

        engine_code, engine_output = _run_main(engine.main, ["validate", *argv])
        skill_code, skill_output = _run_main(skill.main, argv)

        self.assertEqual(engine_code, 1, engine_output)
        self.assertEqual(skill_code, 1, skill_output)
        self.assertIn("digest mismatch", engine_output)
        self.assertIn("digest mismatch", skill_output)
        self.assertEqual(_tree_hash(self.library), before)
        self.assertEqual(META_SCHEMA.read_bytes(), meta_before)

    def test_generate_writes_only_on_generate_branch(self):
        engine = _load(ENGINE_MAIN, "ontology_engine_main_generate_05")
        output = self.root / "generated"
        before = _tree_hash(self.library)
        validate_code, validate_output = _run_main(
            engine.main,
            ["validate", "--docs-dir", str(self.library), "--skip-examples"],
        )
        self.assertEqual(validate_code, 1, validate_output)
        self.assertFalse(output.exists())
        self.assertEqual(_tree_hash(self.library), before)

        code, output_text = _run_main(
            engine.main,
            ["generate", "--output", str(output), "--schema", str(META_SCHEMA)],
        )
        self.assertEqual(code, 0, output_text)
        self.assertTrue((output / "vocabulary.ttl").is_file())
        self.assertEqual(_tree_hash(self.library), before)
        self.assertEqual(
            hashlib.sha256(META_SCHEMA.read_bytes()).hexdigest(),
            "c230932cd1346646012439ce1d5fbe0af336e665f836ceb4ec32a39c32d69cb3",
        )

    def test_shell_generate_is_not_on_validate_branch(self):
        with tempfile.TemporaryDirectory(prefix="validate-ontology-branch-") as tmp:
            root = Path(tmp)
            tools = root / "agent/scripts/tools"
            scripts = root / "agent/modules/knowledge/ontology/cli/scripts"
            tools.mkdir(parents=True)
            scripts.mkdir(parents=True)
            shutil.copy2(SHELL, tools / "validate-ontology.sh")
            shutil.copy2(AGENT / "modules/knowledge/ontology/cli/scripts/validate-ontology.sh", scripts)
            (scripts / "generate.py").write_text(
                "#!/usr/bin/env python3\nfrom pathlib import Path\n"
                "Path(__file__).with_name('generated.marker').write_text('wrote\\n', encoding='utf-8')\n",
                encoding="utf-8",
            )
            (scripts / "validate.py").write_text(
                "#!/usr/bin/env python3\nimport sys\nsys.exit(0)\n",
                encoding="utf-8",
            )
            wrapper = root / "python-wrapper"
            wrapper.write_text(
                "#!/bin/sh\ncase \"$*\" in\n  *\"import rdflib\"*) exit 0 ;;\nesac\nexec \"%s\" \"$@\"\n"
                % sys.executable,
                encoding="utf-8",
            )
            wrapper.chmod(0o755)
            env = dict(os.environ)
            env["KNOWLEDGE_PYTHON"] = str(wrapper)
            shell = tools / "validate-ontology.sh"
            validate = subprocess.run(
                [shutil.which("bash") or "bash", str(shell)],
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(validate.returncode, 0, validate.stdout + validate.stderr)
            self.assertFalse((scripts / "generated.marker").exists())
            generate = subprocess.run(
                [shutil.which("bash") or "bash", str(shell), "generate"],
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(generate.returncode, 0, generate.stdout + generate.stderr)
            self.assertTrue((scripts / "generated.marker").is_file())

    def test_skill_only_scripts_print_usage_and_reject_bad_digest(self):
        """只复制技能 scripts/。去掉无引擎回退时，用法和摘要失配都会失败。"""
        install = self.root / "skill-only"
        dest_scripts = install / "cli" / "scripts"
        shutil.copytree(
            SKILL_VALIDATE.parent,
            dest_scripts,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        copied = dest_scripts / "validate.py"
        self.assertTrue((dest_scripts / "model_loader.py").is_file())
        self.assertFalse((install / "modules").exists())
        self.assertFalse((self.root / "agent" / "modules").exists())

        saved_path = list(sys.path)
        try:
            module = _load(copied, "skill_only_validate_cutover_05")
            self.assertIsNone(module._engine_cli_path())
        finally:
            sys.path[:] = saved_path

        before = _tree_hash(self.library)
        scripts_before = _tree_hash(dest_scripts)
        meta = self.root / "meta.json"
        meta.write_bytes(b'{"ok": true}\n')

        help_run = subprocess.run(
            [sys.executable, "-B", str(copied), "--help"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(help_run.returncode, 0, help_run.stdout + help_run.stderr)
        self.assertIn("usage:", help_run.stdout.lower())

        usage_run = subprocess.run(
            [sys.executable, "-B", str(copied), "--definitely-not-a-flag"],
            capture_output=True,
            text=True,
        )
        usage_text = usage_run.stdout + usage_run.stderr
        self.assertEqual(usage_run.returncode, 3, usage_text)
        self.assertIn("usage:", usage_text.lower())

        mismatch = subprocess.run(
            [
                sys.executable,
                "-B",
                str(copied),
                "--docs-dir",
                str(self.library),
                "--schema",
                str(meta),
                "--skip-examples",
            ],
            capture_output=True,
            text=True,
        )
        combined = mismatch.stdout + mismatch.stderr
        self.assertEqual(mismatch.returncode, 1, combined)
        self.assertIn("digest mismatch", combined)
        self.assertEqual(_tree_hash(self.library), before)
        self.assertEqual(_tree_hash(dest_scripts), scripts_before)
        self.assertEqual(meta.read_bytes(), b'{"ok": true}\n')
        self.assertFalse((self.library / ".knowledge-index").exists())

    def test_engine_does_not_import_instance(self):
        files = [path for path in ENGINE_ROOT.rglob("*.py") if path.is_file()]
        self.assertTrue(files)
        for path in files:
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(INSTANCE_IMPORT.search(text), path)


if __name__ == "__main__":
    unittest.main()
