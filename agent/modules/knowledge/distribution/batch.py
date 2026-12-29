"""Run shell scaffold transformations on a copy and commit one verified batch."""
import json
import os
from pathlib import Path
import shutil
import sys

from modules.core.foundation.common.filesystem import transaction as tx
from .library import config
from .upgrade import _plan


def run(action, root, source, version, commit, stage, target_version, target_commit, mode):
    cfg = config(root)
    if (Path(cfg["SOURCE"]).resolve() != Path(source).resolve()
            or cfg.get("BASELINE_VERSION") != version or cfg.get("BASELINE_COMMIT") != commit
            or os.path.lexists(root / ".kb-upgrade-pending.json")):
        raise ValueError("基线来源、版本、完整提交或验收状态不符")
    if action == "check":
        return
    doc = cfg["DOC_DIR"]
    stage = Path(stage)
    plan, candidates = _plan(root, Path(source).resolve(), target_version, target_commit, mode)
    if plan["conflicts"]:
        raise ValueError(f"受管模板存在未决冲突: {plan['conflicts']}")
    guards = plan["guards"]
    if action == "prepare":
        shutil.copytree(root / doc, stage / "docs", symlinks=True)
        (stage / "guards").write_text(json.dumps(plan))
        return
    if action != "commit" or plan != json.loads((stage / "guards").read_text()):
        raise ValueError("批次基线已变化")
    changes = {}
    for target, value in candidates.items():
        name = str(Path(target).relative_to(doc))
        path = tx.checked(stage / "docs", name)
        if path.is_symlink() or not path.is_file():
            continue
        data = path.read_bytes()
        if guards[target] and (root / target).read_bytes() == data:
            continue
        changes[target] = value if name == "DESIGN.md" else tx.File(data, value.mode)
    tx.commit(root, changes, guards)


if __name__ == "__main__":
    run(sys.argv[1], Path(sys.argv[2]), *sys.argv[3:])
