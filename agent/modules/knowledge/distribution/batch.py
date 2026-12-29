"""Read-only baseline validation for the legacy batch preview."""
import os
from pathlib import Path
import sys

from .library import config


def run(action, root, source, version, commit, *legacy_args):
    if action != "check":
        raise ValueError("旧批次入口只读，升级写入请使用 kb-upgrade")
    cfg = config(root)
    if (Path(cfg["SOURCE"]).resolve() != Path(source).resolve()
            or cfg.get("BASELINE_VERSION") != version or cfg.get("BASELINE_COMMIT") != commit
            or os.path.lexists(root / ".kb-upgrade-pending.json")):
        raise ValueError("基线来源、版本、完整提交或验收状态不符")


if __name__ == "__main__":
    run(sys.argv[1], Path(sys.argv[2]), *sys.argv[3:])
