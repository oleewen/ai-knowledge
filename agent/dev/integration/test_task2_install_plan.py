"""增量任务 2：缺清单预检、不可变预览计划与锁一致性。"""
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
from install_plan import (  # noqa: E402
    InstallPlanError, build_install_plan, load_lock, serialize_plan,
    validate_lock, validate_plan_source, write_lock,
)

INSTALLER = ROOT / "agent/skills/agent-install/scripts/agent-install.sh"


def bash5():
    return _shared_bash5()