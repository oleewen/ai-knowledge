import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


class QualityReplay(unittest.TestCase):
    def test_capability_handoffs_resolve(self):
        directory = ROOT / "references/capabilities"
        for name in ("testing", "review", "impact-analysis"):
            page = directory / f"{name}.md"
            links = re.findall(r"\]\(([^)#]+)", page.read_text())
            self.assertTrue(links, name)
            for link in links:
                self.assertTrue((directory / link).is_file(), link)
