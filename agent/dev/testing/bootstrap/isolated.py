"""Run bootstrap against a throwaway HOME, with a non-recursive install gate."""
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from unittest.mock import patch

home = Path.home().resolve()
if (home.parent != Path(tempfile.gettempdir()).resolve()
        or not home.name.startswith("docs-bootstrap-tests.") or sys.argv[1] != "-IB"):
    raise RuntimeError("expected a temporary bootstrap test home")
entry = Path(sys.argv[2]).resolve()
sys.path.insert(0, str(entry.parent))
from dev.testing.regression import Gate, fingerprint
from modules.platform.distribution.installation import Install

real_run = subprocess.run


def isolated(command, **kwargs):
    if command[:4] != [sys.executable, "-IB", entry.parent / "skills/agent-install/scripts/install.py", "apply"]:
        return real_run(command, **kwargs)
    target = Path(command[command.index("--home") + 1])
    if target != home:
        raise ValueError("unexpected installation target")
    repo = Path(command[command.index("--meta") + 1])
    request = Install(target, meta=repo)
    approval = request.preview()["approval"]
    binding = Gate(repo).bind(approval)
    if command[command.index("--approve") + 1] != binding["approval"]:
        raise ValueError("bootstrap approval mismatch")
    with patch.dict(os.environ, HOME=str(home.parent)):
        request.apply(approval, gate=fingerprint)
    return subprocess.CompletedProcess(command, 0, "{}", "")


sys.argv = sys.argv[2:]
with patch.object(subprocess, "run", isolated):
    runpy.run_path(str(entry), run_name="__main__")
