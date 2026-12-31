"""跨技能升级交接与失败回退。"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from modules.core.foundation.agent.resources import resolve_export
from support import bash5

AGENT = Path(__file__).resolve().parents[2]


class UpgradeEdgesTests(unittest.TestCase):
    def test_installed_upgrade_rolls_back_both_modules(self):
        script = Path(__file__).parent / "fixtures/installed_upgrade.sh"
        subprocess.run([bash5(), str(script)], check=True,
                       env=dict(os.environ, TEST_PYTHON=sys.executable))
