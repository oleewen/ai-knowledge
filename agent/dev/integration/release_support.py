"""release 回归共用夹具。"""
from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path
from support import bash5 as _shared_bash5

REPO = Path(__file__).resolve().parents[3]
SRC = REPO / "agent" / "modules" / "platform" / "distribution" / "src"
BOOTSTRAP = REPO / "bootstrap.sh"
VERSION_SH = REPO / "agent" / "modules" / "core" / "foundation" / "scripts" / "lib" / "version.sh"
SOURCE_SH = REPO / "agent" / "dev" / "tooling" / "upgrade-cli" / "lib" / "source.sh"
SPAN = ">=2026.12.01.1,<2027.01.01.1"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def _bash5() -> str:
    return _shared_bash5()


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _manifest(name: str, version: str, dependencies: dict[str, str] | None = None, kind: str = "module") -> str:
    lines = [f"kind: {kind}", f"name: {name}", f'version: "{version}"', "dependencies:"]
    if dependencies:
        for dep, constraint in dependencies.items():
            lines.append(f'  {dep}: "{constraint}"')
    return "\n".join(lines) + "\n"


def _snapshot(root: Path) -> dict[str, object]:
    files: dict[str, object] = {}
    dirs: list[str] = []
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.is_symlink():
            files[rel] = ("symlink", os.readlink(path))
        elif path.is_dir():
            dirs.append(rel)
        elif path.is_file():
            files[rel] = path.read_bytes()
    return {"dirs": dirs, "files": files}
