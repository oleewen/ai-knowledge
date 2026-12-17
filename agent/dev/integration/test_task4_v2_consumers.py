"""增量任务 4：隔离安装树内所有 v2 消费者同批验收。"""
from __future__ import annotations

import hashlib
import importlib.util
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
MODEL = ROOT / "agent/modules/knowledge/ontology/model/schemas/schema.json"
TEMPLATE = ROOT / "agent/modules/knowledge/ontology/model/templates/schema-template.json"
GENERATED = ROOT / "agent/modules/knowledge/ontology/model/generated/profile.schema.json"
V1 = ROOT / "agent/dev/migrations/ontology-v1/fixtures/schema.json"
TOOLS = ROOT / "agent/dev/tooling/tools"
INSTALL = ROOT / "agent/skills/agent-install/scripts/agent-install.sh"
DOCS_INSTALL = ROOT / "agent/skills/docs-install/scripts/docs-install.sh"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bash5():
    return _shared_bash5()