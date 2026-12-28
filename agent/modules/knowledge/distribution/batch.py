"""Run shell scaffold transformations on a copy and commit one verified batch."""
import json
import os
from pathlib import Path
import shutil
import sys

from modules.core.foundation.common.filesystem import transaction as tx
from .library import config, federation, instance_snapshot


def run(action, root, source, version, commit, stage):
    cfg = config(root)
    if (Path(cfg["SOURCE"]).resolve() != Path(source).resolve()
            or cfg.get("BASELINE_VERSION") != version or cfg.get("BASELINE_COMMIT") != commit
            or os.path.lexists(root / ".kb-upgrade-pending.json")):
        raise ValueError("基线来源、版本、完整提交或验收状态不符")
    if action == "check":
        return
    doc = cfg["DOC_DIR"]
    stage = Path(stage)
    guards = instance_snapshot(root, doc, [])
    if action == "prepare":
        shutil.copytree(root / doc, stage / "docs", symlinks=True)
        (stage / "guards").write_text(json.dumps(guards))
        return
    if action != "commit" or guards != json.loads((stage / "guards").read_text()):
        raise ValueError("批次基线已变化")
    changes = {}
    for path in (stage / "docs").rglob("*"):
        if not path.is_symlink() and not path.is_file():
            continue
        name = str(path.relative_to(stage / "docs"))
        if federation(name) or Path(name).parts[0] in ("knowledge", ".git", ".agent-install", "manifest.lock"):
            continue
        target = f"{doc}/{name}"
        previous = guards.setdefault(target, None)
        if path.is_symlink():
            if name != ".agents" or previous and previous.get("target") == os.readlink(path):
                continue
            changes[target] = tx.Link(os.readlink(path))
        else:
            data = path.read_bytes()
            if previous and (root / target).read_bytes() == data:
                continue
            changes[target] = tx.File(data, path.stat().st_mode & 0o777)
    tx.commit(root, changes, guards)


if __name__ == "__main__":
    run(sys.argv[1], Path(sys.argv[2]), *sys.argv[3:])
