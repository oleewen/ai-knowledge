from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import sys
import unittest

from scripts.lib import config


class ProjectPreferences(unittest.TestCase):
    def test_process_improvement_requires_boolean(self):
        with TemporaryDirectory() as folder:
            for enabled in (False, True):
                config.save_preferences(folder, {"process_improvement": enabled}, confirmed=True)
                config.save_preferences(folder, {"framework": "tospec"}, confirmed=True)
                self.assertIs(config.load_preferences(folder)["process_improvement"], enabled)
            path = Path(folder) / ".sdd/config.yaml"
            for value in ('"true"', '1', '0', 'null', 'true\nprocess_improvement: false'):
                with self.subTest(value=value):
                    path.write_text("process_improvement: " + value)
                    with self.assertRaises(ValueError):
                        config.load_preferences(folder)

    def test_selection_and_confirmed_update(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / ".sdd/config.yaml"
            self.assertEqual(config.select_framework(folder), "tospec")
            with self.assertRaises(PermissionError):
                config.save_preferences(folder, {"framework": "openspec"})
            self.assertFalse(path.parent.exists())
            config.save_preferences(folder, {"framework": "openspec", "target_branch": "release/v1"},
                                    confirmed=True)
            self.assertEqual(config.select_framework(folder), "openspec")
            self.assertEqual(config.select_framework(folder, requested="speckit"), "speckit")
            self.assertEqual(config.select_framework(folder, current="speckit"), "speckit")
            before = path.read_bytes()
            with self.assertRaises(ValueError):
                config.select_framework(folder, current="speckit", requested="tospec")
            self.assertEqual(path.read_bytes(), before)
            for source in ("requested", "current"):
                with self.assertRaises(ValueError):
                    config.select_framework(folder, **{source: "custom"})
            with self.assertRaises(ValueError):
                config.save_preferences(folder, {"framework": "custom"}, confirmed=True)
            self.assertEqual(path.read_bytes(), before)
            path.write_text("framework: custom")
            with self.assertRaises(ValueError):
                config.select_framework(folder)
            with self.assertRaises(ValueError):
                config.save_preferences(folder, {"target_branch": "main"}, confirmed=True)
            self.assertEqual(path.read_text(), "framework: custom")

    def test_invalid_preferences_stop_without_overwrite(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / ".sdd/config.yaml"
            path.parent.mkdir()
            for raw in ("[]", "framework: unknown", "framework: [custom]", "merge: true",
                        "target_branch: main..next", "target_branch: -f", "framework: [",
                        "framework: custom\nframework: tospec"):
                with self.subTest(raw=raw):
                    path.write_text(raw)
                    with self.assertRaises(ValueError):
                        config.save_preferences(folder, {"framework": "tospec"}, confirmed=True)
                    self.assertEqual(path.read_text(), raw)
            with self.assertRaises(ValueError):
                config.select_framework(folder, requested="unknown")
            path.write_text("{}")
            with self.assertRaises(ValueError):
                config.save_preferences(folder, {"approved": True}, confirmed=True)

    def test_concurrent_creation_and_update_preserve_external_version(self):
        import os
        from unittest.mock import patch

        for existing in (False, True):
            with self.subTest(existing=existing), TemporaryDirectory() as folder:
                path = Path(folder) / ".sdd/config.yaml"
                path.parent.mkdir()
                other = path.with_name("external")
                other.write_text("framework: openspec")
                if existing:
                    path.write_bytes(other.read_bytes())
                    stamp = path.stat().st_mtime_ns
                    os.utime(other, ns=(stamp, stamp))
                identity = other.stat().st_ino
                run = subprocess.run

                def race(*args, **kwargs):
                    other.replace(path)
                    return run(*args, **kwargs)

                with patch("subprocess.run", race):
                    with self.assertRaises((ValueError, OSError)):
                        config.save_preferences(folder, {"target_branch": "main"}, confirmed=True)
                self.assertEqual(path.stat().st_ino, identity)
                self.assertEqual(path.read_text(), "framework: openspec")

    def test_isolated_query(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / ".sdd/config.yaml"
            path.parent.mkdir()
            path.write_text("target_branch: 发布/v1")
            subprocess.run([sys.executable, "-c", """
import sys
commands = []
def audit(event, args):
    if event == 'subprocess.Popen':
        commands.append(args[1])
sys.addaudithook(audit)
from scripts.lib.config import load_preferences
assert load_preferences(sys.argv[1]) == {'target_branch': '发布/v1'}
assert len(commands) == 1 and 'check-ref-format' in commands[0], commands
assert not {name for name in sys.modules if name.startswith(
    ('scripts.lib.tickets', 'scripts.lib.acceptance', 'scripts.lib.ownership',
     'scripts.lib.evidence_core', 'scripts.lib.workspace'))}
""", folder], cwd=Path(__file__).resolve().parents[2], check=True)

    def test_save_without_execution_modules(self):
        with TemporaryDirectory() as folder:
            subprocess.run([sys.executable, "-c", """
import sys
from scripts.lib.config import save_preferences
save_preferences(sys.argv[1], {'target_branch': '发布/v1', 'framework': 'tospec'}, confirmed=True)
assert 'scripts.lib.ownership' not in sys.modules
""", folder], cwd=Path(__file__).resolve().parents[2], check=True)
            self.assertEqual((Path(folder) / ".sdd/config.yaml").read_bytes(),
                             "framework: tospec\ntarget_branch: 发布/v1\n".encode())

    def test_nested_duplicate_and_missing_yaml_are_explicit(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / ".sdd/config.yaml"
            path.parent.mkdir()
            raw = b"framework: {name: a, name: b}\r\n"
            path.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, "duplicate_key"):
                config.save_preferences(folder, {"framework": "tospec"}, confirmed=True)
            subprocess.run([sys.executable, "-S", "-c", """
import sys
sys.modules['yaml'] = None
from scripts.lib.config import select_framework
try:
    select_framework(sys.argv[1])
except ValueError as error:
    assert 'PyYAML' in str(error)
else:
    raise AssertionError('missing dependency ignored')
""", folder], cwd=Path(__file__).resolve().parents[2], check=True)
            self.assertEqual(path.read_bytes(), raw)

    def test_linked_workspace_cannot_create_preferences(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            link = root / "link"
            link.symlink_to(root)
            with self.assertRaises((ValueError, OSError)):
                config.save_preferences(link, {"framework": "tospec"}, confirmed=True)
            self.assertFalse((root / ".sdd").exists())
