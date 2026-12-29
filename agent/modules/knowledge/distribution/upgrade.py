"""Apply a managed batch and advance its baseline only after acceptance."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile

from modules.core.foundation.common.filesystem import transaction as tx
from .library import MANAGED, check_worktree, config, instance_snapshot, template
from .publishing import (design_version, history, library_approval_digest,
                         list_library_publish_points, verify_layers, with_design_version)

PENDING = ".kb-upgrade-pending.json"


def _version(file, version):
    return tx.File(with_design_version(file.data, version), file.mode)


def _plan(root, source, version, commit, mode):
    cfg = config(root)
    doc = cfg["DOC_DIR"]
    if not source.is_dir() or Path(cfg["SOURCE"]).resolve() != source or mode not in {"full", "incremental"}:
        raise ValueError("来源或升级模式不符")
    if (root / PENDING).exists() or (root / PENDING).is_symlink():
        raise ValueError("存在待验收升级")
    check_worktree(source)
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
    before = template(source, baseline, layer, historical_names=names)
    scope = [f"{doc}/{name}" for name in MANAGED & new.keys()]
    check_worktree(root, [*scope, ".docsconfig"])
    guards = instance_snapshot(root, doc, scope)
    changes = {}
    retained_local = []
    conflicts = []
    for name in sorted(MANAGED & new.keys()):
        if mode == "incremental" and name != "DESIGN.md" and new[name] == before.get(name):
            continue
        path = f"{doc}/{name}"
        state = guards[path]
        local = None
        if state:
            if "target" in state:
                raise ValueError(f"受管路径为链接: {path}")
            local = tx.File((root / path).read_bytes(), state["mode"])
        value = new[name]
        if name == "DESIGN.md":
            value = _version(value, current)
        if local and local != before.get(name) and local != value:
            if value != before.get(name):
                conflicts.append(name)
            else:
                retained_local.append(name)
            continue
        if value != local:
            changes[path] = value
    return dict(target, operation="upgrade_library", library=str(root), mode=mode,
                identity=cfg["LIBRARY_ID"], layer=layer, doc=doc, baseline_version=current,
                baseline_commit=baseline, migration=known[0] in old, guards=guards,
                retained_removed=sorted(before.keys() - new.keys()), retained_local=retained_local,
                conflicts=conflicts, changes=list(changes), writes=False, baseline_updated=False,
                protect=["knowledge-body", "federation"]), changes


def preview_library_upgrade(library, *, source, version, commit="", mode):
    return _plan(Path(library).absolute(), Path(source).resolve(), version, commit, mode)[0]


def _backup(root, plan):
    backup = Path(tempfile.mkdtemp(prefix=".kb-backup-", dir=root.parent))
    shutil.copy2(root / ".docsconfig", backup / ".docsconfig")
    doc = plan["doc"]
    shutil.copytree(root / doc, backup / doc, symlinks=True)
    if instance_snapshot(backup, doc, plan["guards"]) != plan["guards"]:
        raise ValueError("备份核验失败")
    return backup


def apply_library_upgrade(library, *, source, version, commit="", mode, approve):
    root = Path(library).absolute()
    plan, changes = _plan(root, Path(source).resolve(), version, commit, mode)
    if library_approval_digest(plan) != approve:
        raise ValueError("计划已变化或未批准")
    if plan["conflicts"]:
        raise ValueError(f"受管模板存在未决冲突: {plan['conflicts']}")
    backup = _backup(root, plan)
    after = {name: dict(sha256=hashlib.sha256(value.data).hexdigest(), mode=value.mode)
             for name, value in changes.items()}
    pending = dict(plan, backup=str(backup), after=after)
    changes[PENDING] = tx.File(json.dumps(pending, sort_keys=True).encode(), 0o600)
    tx.commit(root, changes, plan["guards"])
    return dict(plan, writes=True, backup=str(backup), accept_digest=library_approval_digest(pending))


def _rollback(root, plan, state, external):
    backup = Path(plan["backup"])
    if instance_snapshot(backup, plan["doc"], plan["guards"]) != plan["guards"]:
        raise ValueError("备份漂移，保留现场")
    changes = {}
    for name in plan["changes"]:
        if name in external:
            continue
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
    external = {name for name, expected in plan["after"].items()
                if not actual[name] or any(actual[name].get(k) != v for k, v in expected.items())}
    try:
        if external:
            raise ValueError(f"受管文件外改，保留现场: {sorted(external)}")
        check_worktree(root, [*plan["changes"], ".docsconfig", f"{doc}/DESIGN.md"],
                       allowed=[*plan["changes"], PENDING])
        check_worktree(plan["source"])
        protected = (actual.keys() | plan["guards"].keys()) - plan["after"].keys() - {PENDING}
        if any(actual.get(name) != plan["guards"].get(name) for name in protected):
            raise ValueError("身份、正文或联邦关系变化")
        if not any(p["commit"] == plan["commit"] and p["version"] == plan["version"]
                   for p in list_library_publish_points(plan["source"])):
            raise ValueError("目标发布点已变化")
        cfg = (root / ".docsconfig").read_bytes()
        for key in ("version", "commit"):
            field = b"BASELINE_" + key.upper().encode()
            pattern = rb"(?m)^([ \t]*" + field + rb"[ \t]*=[ \t]*)[^ \t\r\n]+"
            value = plan[key].encode()
            cfg, count = re.subn(pattern, lambda m: m[1] + value, cfg)
            if not count:
                newline = b"\r\n" if b"\r\n" in cfg else b"\n"
                if not cfg.endswith(b"\n"):
                    cfg += newline
                cfg += field + b"=" + value + newline
        design = f"{doc}/DESIGN.md"
        data = _version(tx.File((root / design).read_bytes(), actual[design]["mode"]), plan["version"])
    except Exception:
        _rollback(root, plan, actual, external)
        raise
    tx.commit(root, {design: data, ".docsconfig": tx.File(cfg, actual[".docsconfig"]["mode"]),
                     PENDING: None}, actual)
    return dict(baseline_updated=True, version=plan["version"], commit=plan["commit"])
