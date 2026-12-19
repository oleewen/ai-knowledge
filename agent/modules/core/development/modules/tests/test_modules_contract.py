from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from modules.core.development.modules import check_module


class ModuleTests(TestCase):
    def test_layout(self):
        source = Path(__file__).resolve().parents[1]
        self.assertEqual(check_module(source), ("module","core/development/modules"))
        with TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                check_module(Path(tmp))
