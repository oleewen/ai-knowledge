"""Apply a managed batch and advance its baseline only after acceptance."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile

from modules.core.foundation.common.filesystem import transaction as tx
from .library import config, federation, instance_snapshot, template
from .publishing import (design_version, history, library_approval_digest,
                         list_library_publish_points, verify_layers)

PENDING = ".kb-upgrade-pending.json"


def _plan(root, source, version, commit, mode):
    cfg = config(root)
    doc = cfg["DOC_DIR"]
    if not source.is_dir() or Path(cfg["SOURCE"]).resolve() != source or mode not in {"full", "incremental"}:
        raise ValueError("来源或升级模式不符")
    if (root / PENDING).exists() or (root / PENDING).is_symlink():
        raise ValueError("存在待验收升级")
    old, points = history(source)
    matches = [p for p in points if p["version"] == version and (not commit or p["commit"] == commit)]
    if len(matches) != 1:
        raise ValueError("发布点不能唯一确定")
    target = matches[0]
    baseline = cfg.get("BASELINE_COMMIT", "")
    design = root / doc / "DESIGN.md"
    if design.is_symlink():
        raise ValueError("拒绝链接版本文件")
    current = design_version(design.read_text())
    known = [p for p in old + points if p["commit"] == baseline and p["version"] == current]
    if len(known) != 1 or current != cfg.get("BASELINE_VERSION", current):
        raise ValueError("旧基线须匹配原来源、版本及完整提交")
    names = verify_layers(source, baseline, current, legacy=known[0] in old)
    if known[0] in points and points.index(known[0]) < points.index(target):
        raise ValueError("拒绝降级")
    if mode == "incremental" and baseline == target["commit"]:
        raise ValueError("同版本仅允许全量")
    layer = cfg["KNOWLEDGE_TYPE"]
    new = template(source, target["commit"], layer)
    before = template(source, baseline, layer, historical_names=names) if mode == "incremental" else {}
    changes = {}
    for name in sorted(new.keys() | before.keys()):
        if federation(name) or Path(name).parts[0] == "knowledge":
            continue
        if name != "DESIGN.md" and new.get(name) == before.get(name):
            continue
        changes[f"{doc}/{name}"] = new.get(name)
    guards = instance_snapshot(root, doc, changes)
    return dict(target, operation="upgrade_library", library=str(root), mode=mode,
                identity=cfg["LIBRARY_ID"], layer=layer, doc=doc, baseline_version=current,
                baseline_commit=baseline, migration=known[0] in old, guards=guards,
                changes=list(changes), writes=False, baseline_updated=False,
                protect=["knowledge-body", "federation"]), changes


def preview_library_upgrade(library, *, source, version, commit="", mode):
    return _plan(Path(library).absolute(), Path(source).resolve(), version, commit, mode)[0]


def _backup(root, plan):
    backup = Path(tempfile.mkdtemp(prefix=".kb-backup-", dir=root.parent))
    shutil.copy2(root / ".docsconfig", backup / ".docsconfig")
    doc = plan["doc"]
    shutil.copytree(root / doc, backup / doc, symlinks=True)
    if instance_snapshot(backup, doc, plan["changes"]) != plan["guards"]:
        raise ValueError("备份核验失败")
    return backup


def apply_library_upgrade(library, *, source, version, commit="", mode, approve):
    root = Path(library).absolute()
    plan, changes = _plan(root, Path(source).resolve(), version, commit, mode)
    if library_approval_digest(plan) != approve:
        raise ValueError("计划已变化或未批准")
    backup = _backup(root, plan)
    design = f"{plan['doc']}/DESIGN.md"
    data = changes[design].data
    changes[design] = tx.File(re.sub(rb"(?m)^version:.*$",
                                    f"version: {plan['baseline_version']}".encode(), data))
    after = {name: hashlib.sha256(value.data).hexdigest() if value else None
             for name, value in changes.items()}
    pending = dict(plan, backup=str(backup), after=after)
    changes[PENDING] = tx.File(json.dumps(pending, sort_keys=True).encode(), 0o600)
    tx.commit(root, changes, plan["guards"])
    return dict(plan, writes=True, backup=str(backup), accept_digest=library_approval_digest(pending))


def _rollback(root, plan, state):
    backup = Path(plan["backup"])
    if instance_snapshot(backup, plan["doc"], plan["changes"]) != plan["guards"]:
        raise ValueError("备份漂移，保留现场")
    changes = {}
    for name in plan["changes"]:
        before = plan["guards"][name]
        if not before:
            changes[name] = None
        elif "target" in before:
            changes[name] = tx.Link(before["target"])
        else:
            changes[name] = tx.File((backup / name).read_bytes(), before["mode"])
    changes[PENDING] = None
    tx.commit(root, changes, state)


def accept_library_upgrade(library, *, approve):
    root = Path(library).absolute()
    state = tx.snapshot(root, [PENDING])
    plan = json.loads((root / PENDING).read_bytes())
    if library_approval_digest(plan) != approve or plan["library"] != str(root):
        raise ValueError("验收摘要或目标不匹配")
    doc = plan["doc"]
    actual = instance_snapshot(root, doc, plan["changes"])
    if state[PENDING] != actual[PENDING]:
        raise ValueError("验收记录变化")
    for name, digest in plan["after"].items():
        row = actual[name]
        if (row is None) != (digest is None) or row and row.get("sha256") != digest:
            raise ValueError("受管文件外改，保留现场")
    try:
        protected = (actual.keys() | plan["guards"].keys()) - plan["after"].keys() - {PENDING}
        if any(actual.get(name) != plan["guards"].get(name) for name in protected):
            raise ValueError("身份、正文或联邦关系变化")
        if not any(p["commit"] == plan["commit"] and p["version"] == plan["version"]
                   for p in list_library_publish_points(plan["source"])):
            raise ValueError("目标发布点已变化")
        cfg = (root / ".docsconfig").read_text()
        cfg = re.sub(r"(?m)^\s*BASELINE_(VERSION|COMMIT)\s*=.*$", "", cfg).rstrip()
        cfg += f"\nBASELINE_VERSION={plan['version']}\nBASELINE_COMMIT={plan['commit']}\n"
        design = f"{doc}/DESIGN.md"
        data = template(plan["source"], plan["commit"], plan["layer"])["DESIGN.md"]
    except Exception:
        _rollback(root, plan, actual)
        raise
    tx.commit(root, {design: data, ".docsconfig": tx.File(cfg.encode(), actual[".docsconfig"]["mode"]),
                     PENDING: None}, actual)
    return dict(baseline_updated=True, version=plan["version"], commit=plan["commit"])
