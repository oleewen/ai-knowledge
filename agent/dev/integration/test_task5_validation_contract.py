"""增量任务 5：统一校验入口的退出码、场景、范围和只读写入边界。"""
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
KNOWLEDGE_CLI = ROOT / "agent/dev/tooling/tools/validate-knowledge.sh"
ONTOLOGY_CLI = ROOT / "agent/skills/docs-ontology/scripts/knowledge_ontology.py"
VALIDATE_PY = ROOT / "agent/skills/docs-ontology/scripts/validate.py"
GENERATE_PY = ROOT / "agent/skills/docs-ontology/scripts/generate.py"


def bash5():
    return _shared_bash5()