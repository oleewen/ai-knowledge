"""Render a legacy standalone shell library to stdout or check all generated sections."""
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2] / "modules/core/foundation"
LIB = ROOT / "scripts/lib"
SECTIONS = {
    "bash.sh": "runtime/bash.sh",
    "git-remote.sh": "git/remote.sh",
    "logging.sh": "logging/logging.sh",
    "path.sh": "filesystem/path.sh",
    "backup.sh": "filesystem/backup.sh",
    "file-io.sh": "filesystem/copy.sh",
}


def render(name):
    source = SECTIONS[name]
    body = (ROOT / "common" / source).read_text().removeprefix("#!/usr/bin/env bash\n")
    pattern = r"(?ms)(^# BEGIN generated: " + re.escape(source) + r"\n).*?(^# END generated: " + re.escape(source) + r"$)"
    original = (LIB / name).read_text()
    result, count = re.subn(pattern, lambda m: m[1] + body + m[2], original)
    if count != 1:
        raise ValueError(f"missing or duplicate boundary: {name}")
    return result


if __name__ == "__main__":
    if len(sys.argv) == 2:
        sys.stdout.write(render(sys.argv[1]))
    else:
        for name in SECTIONS:
            if render(name) != (LIB / name).read_text():
                raise SystemExit(f"stale shell copy: {name}")
