from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.lib import config


class ProjectPreferences(unittest.TestCase):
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
            self.assertEqual(config.select_framework(folder, current="custom"), "custom")
            before = path.read_bytes()
            with self.assertRaises(ValueError):
                config.select_framework(folder, current="custom", requested="tospec")
            self.assertEqual(path.read_bytes(), before)
            config.save_preferences(folder, {"framework": "custom"}, confirmed=True)
            self.assertEqual(config.load_preferences(folder), {"framework": "custom", "target_branch": "release/v1"})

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
        from unittest.mock import patch
        from scripts.lib import ownership

        for existing in (False, True):
            with self.subTest(existing=existing), TemporaryDirectory() as folder:
                path = Path(folder) / ".sdd/config.yaml"
                path.parent.mkdir()
                if existing:
                    path.write_text("framework: custom")
                move = ownership.atomic_move

                def race(source, target, exchange):
                    if target == path and not raced:
                        raced.append(True)
                        path.write_text("framework: openspec")
                    return move(source, target, exchange)

                raced = []
                with patch.object(ownership, "atomic_move", race):
                    with self.assertRaises((ValueError, OSError)):
                        config.save_preferences(folder, {"framework": "tospec"}, confirmed=True)
                self.assertEqual(path.read_text(), "framework: openspec")
