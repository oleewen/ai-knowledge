"""Apply a managed batch and advance its baseline only after acceptance."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from modules.core.foundation.common.filesystem import transaction as tx
from .model import build_plan, compare, verified_build
from .navigation import FILES, MANAGED, validate_links
from .library import check_worktree, config, instance_snapshot, template
from .publishing import (design_version, history, library_approval_digest,
                         list_library_publish_points, verify_layers, with_design_version)

PENDING = ".kb-upgrade-pending.json"


def _version(file, version):
    return tx.File(with_design_version(file.data, version), file.mode)


def _merge(base, local, target):
    if not base or local.mode != base.mode or target.mode != base.mode:
        return None
    with tempfile.TemporaryDirectory() as directory:
        for name, value in (("base", base), ("local", local), ("target", target)):
            (Path(directory) / name).write_bytes(value.data)
        result = subprocess.run(["git", "merge-file", "-p", "local", "base", "target"],
                                cwd=directory, capture_output=True)
        if result.returncode == 0:
            return tx.File(result.stdout, local.mode)
        return None


def _removed(source, layer, baseline, target, names):
    # Report removals of old examples too, without loading any of their blobs.
    def paths(commit, folder):
        data = subprocess.check_output(["git", "-C", source, "ls-tree", "-rz", "--name-only",
                                        commit, "--", folder])
        return {p.decode().split("/", 1)[1] for p in data.split(b"\0") if p}
    layer = "enterprise" if layer == "meta" else layer
    return sorted(paths(baseline, names.get(layer, layer)) - paths(target, layer))


def _reviewed(report, packet, files):
    if not isinstance(report, dict) or report.get("verdict") != "pass":
        return False
    if report.get("digest") != packet["digest"] or not all(
            isinstance(report.get(k), str) and report[k].strip() for k in ("reviewer", "reason")):
        return False
    rules = report.get("rules")
    return bool(isinstance(rules, dict) and rules and all(
        path in files and isinstance(quote, str) and quote.strip() and quote in files[path].data.decode()
        for path, quote in rules.items()))


def _plan(root, source, version, commit, mode, review, model_commit, output, upstream, repositories):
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
    if len(known) != 1 or current != cfg.get("BASELINE_VERSION"):
        raise ValueError("旧基线须匹配原来源、版本及完整提交")
    names = verify_layers(source, baseline, current, legacy=known[0] in old)
    if known[0] in points and points.index(known[0]) < points.index(target):
        raise ValueError("拒绝降级")
    model = compare(cfg, source, target["commit"], model_commit)
    layer = cfg["KNOWLEDGE_TYPE"]
    new = template(source, target["commit"], layer)
    before = template(source, baseline, layer, historical_names=names)
    scope = [f"{doc}/{name}" for name in MANAGED & new.keys()]
    check_worktree(root, [*scope, ".docsconfig"])
    guards = instance_snapshot(root, doc, scope)
    changes = {}
    retained_local = []
    conflicts = []
    merged = {}
    files = {}
    for path, state in guards.items():
        if path.startswith(doc + "/") and state and "target" not in state:
            name = path[len(doc) + 1:]
            if name in FILES:
                files[name] = tx.File((root / path).read_bytes(), state["mode"])
    for name in sorted(MANAGED & new.keys()):
        if mode == "incremental" and name != "DESIGN.md" and new[name] == before.get(name):
            continue
        path = f"{doc}/{name}"
        state = guards[path]
        if state and "target" in state:
            raise ValueError(f"受管路径为链接: {path}")
        local = files.get(name)
        value = new[name]
        if name == "DESIGN.md":
            value = _version(value, current)
        if local and local != before.get(name) and local != value:
            if value == before.get(name):
                retained_local.append(name)
                continue
            value = _merge(before.get(name), local, value)
            if value is None:
                conflicts.append(name)
                continue
            merged[name] = value.data.decode()
        if value != local:
            changes[path] = value
            files[name] = value
    validate_links(files, [path[len(doc) + 1:] for path in changes])
    plan = dict(target, operation="upgrade_library", library=str(root), mode=mode,
                identity=cfg["LIBRARY_ID"], layer=layer, doc=doc, baseline_version=current,
                baseline_commit=baseline, migration=known[0] in old, guards=guards,
                retained_removed=_removed(source, layer, baseline, target["commit"], names), retained_local=retained_local,
                conflicts=conflicts, changes=list(changes), writes=False, baseline_updated=False,
                protect=["knowledge-body", "federation"])
    plan["model_selection"] = model_commit
    plan["model"] = model
    route = model["route"]
    if route == "same":
        route = "templates" if changes or conflicts or baseline != target["commit"] else "noop"
    plan["route"] = route
    mentions = []
    if route == "compatible":
        plan["build_plan"] = build_plan(root, plan, output, upstream, repositories)
        plan["corrections"] = plan["build_plan"]["corrections"]
        mentions = plan["build_plan"]["mentions"]
        try:
            plan["build_report"] = verified_build(root, plan)
        except (ValueError, OSError, RuntimeError, KeyError, TypeError) as error:
            plan["build_error"] = str(error)
    if merged or mentions:
        packet = dict(merged=merged, mentions=mentions, digest=library_approval_digest(dict(plan, merged=merged)))
        plan["review_required"] = packet
        plan["review"] = review if _reviewed(review, packet, files) else None
    return plan, changes


def preview_library_upgrade(library, *, source, version, commit="", mode, review=None,
                            model_commit="", output=None, upstream=(), repositories=None):
    return _plan(Path(library).absolute(), Path(source).resolve(), version, commit, mode, review, model_commit,
                 output, upstream, repositories)[0]


def _backup(root, plan):
    backup = Path(tempfile.mkdtemp(prefix=".kb-backup-", dir=root.parent))
    shutil.copy2(root / ".docsconfig", backup / ".docsconfig")
    doc = plan["doc"]
    shutil.copytree(root / doc, backup / doc, symlinks=True)
    if instance_snapshot(backup, doc, plan["guards"]) != plan["guards"]:
        raise ValueError("备份核验失败")
    return backup


def apply_library_upgrade(library, *, source, version, commit="", mode, approve, review=None,
                          model_commit="", output=None, upstream=(), repositories=None):
    root = Path(library).absolute()
    plan, changes = _plan(root, Path(source).resolve(), version, commit, mode, review, model_commit,
                          output, upstream, repositories)
    if library_approval_digest(plan) != approve:
        raise ValueError("计划已变化或未批准")
    if plan["conflicts"]:
        raise ValueError(f"受管模板存在未决冲突: {plan['conflicts']}")
    if plan.get("corrections"):
        raise ValueError("请先核实并修正结构化旧称，再按新提交预览")
    if plan.get("review_required") and not plan["review"]:
        raise ValueError("缺少通过的 AI 语义复核及关联规则依据")
    if plan["route"] == "noop":
        return plan
    if plan["route"] == "compatible" and "build_error" in plan:
        raise ValueError("构建未通过: " + plan["build_error"])
    if plan["route"] not in {"compatible", "templates"}:
        raise ValueError(plan["model"].get("reason", "需核实单库构建计划"))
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
        if compare(config(root), plan["source"], plan["commit"], plan["model_selection"]) != plan["model"]:
            raise ValueError("模型来源或工具已变化")
        cfg = (root / ".docsconfig").read_bytes()
        fields = {}
        if plan["baseline_commit"] != plan["commit"]:
            fields.update(BASELINE_VERSION=plan["version"], BASELINE_COMMIT=plan["commit"])
        if plan["route"] == "compatible":
            head = subprocess.check_output(["git", "-C", root, "rev-parse", "HEAD"], text=True).strip()
            if head != plan["build_plan"]["commit"] or verified_build(root, plan) != plan["build_report"]:
                raise ValueError("构建依据变化")
            model = plan["model"]
            fields.update(MODEL_VERSION=model["target"], MODEL_COMMIT=model["commit"], MODEL_SHA256=model["sha256"])
        for key, replacement in fields.items():
            field = key.encode()
            pattern = rb"(?m)^([ \t]*" + field + rb"[ \t]*=[ \t]*)[^ \t\r\n]+"
            value = replacement.encode()
            cfg, count = re.subn(pattern, lambda m: m[1] + value, cfg)
            if not count:
                newline = b"\r\n" if b"\r\n" in cfg else b"\n"
                if not cfg.endswith(b"\n"):
                    cfg += newline
                cfg += field + b"=" + value + newline
        design = f"{doc}/DESIGN.md"
        accepted = {PENDING: None}
        if fields:
            accepted[".docsconfig"] = tx.File(cfg, actual[".docsconfig"]["mode"])
        if "BASELINE_VERSION" in fields:
            accepted[design] = _version(tx.File((root / design).read_bytes(), actual[design]["mode"]), plan["version"])
        # The filesystem transaction restores the pending state on failure.
        # Roll back the previously applied templates as well.
        tx.commit(root, accepted, actual)
    except Exception:
        _rollback(root, plan, actual, external)
        raise
    return dict(baseline_updated=bool(fields), version=plan["version"], commit=plan["commit"])
