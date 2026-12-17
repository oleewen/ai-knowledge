"""增量任务 6：Bootstrap 包选择、预览与知识库失败接续。"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from support import bash5 as _shared_bash5, python as _shared_python

ROOT = Path(__file__).resolve().parents[3]
BOOTSTRAP = ROOT / "bootstrap.sh"


def bash5():
    return _shared_bash5()