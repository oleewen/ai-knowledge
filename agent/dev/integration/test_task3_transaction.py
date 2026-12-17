"""增量任务 3：安装归属、平台发现入口与整批恢复。"""
from __future__ import annotations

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
from transaction import (  # noqa: E402
    begin_transaction, commit_transaction, rollback_transaction,
    transaction_paths, write_discovery, write_ownership,
)
from install_plan import build_install_plan  # noqa: E402

INSTALLER = ROOT / "agent/skills/agent-install/scripts/agent-install.sh"
APPLY_SH = ROOT / "agent/skills/docs-upgrade/scripts/lib/apply.sh"


def bash5():
    return _shared_bash5()