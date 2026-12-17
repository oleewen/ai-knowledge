"""增量任务 7：agent-publish 与按已发行组合锁复现。"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from support import bash5 as _shared_bash5, python as _shared_python

ROOT = Path(__file__).resolve().parents[3]
DIST = ROOT / "agent/modules/platform/distribution/src"
sys.path.insert(0, str(DIST))
from install_plan import build_install_plan, write_lock  # noqa: E402
from release import release_plan  # noqa: E402

SKILL = ROOT / "agent/skills/agent-publish"
INSTALLER = ROOT / "agent/skills/agent-install/scripts/agent-install.sh"


def bash5():
    return _shared_bash5()