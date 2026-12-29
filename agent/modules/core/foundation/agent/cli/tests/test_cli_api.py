import json
import tempfile
import unittest
from pathlib import Path
from modules.core.foundation.agent import cli as api


class Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def provider(self, name):
        p = self.root / "modules" / name
        p.mkdir(parents=True)
        (p / "manifest.yaml").write_text(
            f"name: {name}\nkind: module\nversion: '2026.1219.1'\nschema: 2\ncontract: 1.0.0\n"
            "distribution: {include: [commands.json, run.py]}\n"
            "exports: {commands: commands.json, run: run.py}\n")
        (p / "commands.json").write_text(json.dumps({
            "contract_version": "1.0", "commands": [
                {"name": name, "aliases": ["old"], "entry": "run"}]}))
        (p / "run.py").write_text("def main(args): return 3 if args == ['--help'] else 2\n")
        return p

    def test_conflict(self):
        self.provider("one")
        p = self.provider("two")
        with self.assertRaisesRegex(ValueError, "REGISTRATION_CONFLICT"):
            api.run(self.root, ["old"])
        self.assertEqual(api.run(self.root, ["one", "--help"]), 3)
        (p / "manifest.yaml").rename(p / "off")
        self.assertEqual(api.run(self.root, ["old"]), 2)
        self.assertIn("one", api.help_text(self.root))
        self.assertNotIn("two", api.help_text(self.root))

    def test_empty(self):
        self.assertIsInstance(api.help_text(self.root), str)
        with self.assertRaisesRegex(ValueError, "command_not_declared"):
            api.run(self.root, ["absent"])

    def test_lazy(self):
        p = self.provider("demo")
        (p / "run.py").write_text("raise RuntimeError('loaded')")
        self.assertIn("demo", api.help_text(self.root))
        (p / "commands.json").rename(self.root / "out")
        (p / "commands.json").symlink_to(self.root / "out")
        with self.assertRaisesRegex(ValueError, "ESCAPE"):
            api.run(self.root, ["demo"])

    def test_optional_providers(self):
        for name in ("one", "two"):
            self.provider(name)
        for name in ("one", "two"):
            path = self.root / "modules" / name / "manifest.yaml"
            hidden = path.with_suffix(".disabled")
            path.rename(hidden)
            try:
                text = api.help_text(self.root)
                self.assertNotIn("module:" + name, text)
                self.assertEqual(api.run(self.root, ["old"]), 2)
            finally:
                hidden.rename(path)

    def test_private_entry(self):
        path = self.provider("demo") / "manifest.yaml"
        path.write_text(path.read_text().replace("run.py", "src/run.py"))
        with self.assertRaisesRegex(ValueError, "ENTRY_ESCAPE"):
            api.run(self.root, ["demo"])
