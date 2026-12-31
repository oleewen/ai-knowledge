"""Layered distillation: application -> system -> business -> enterprise, offline.

Legacy libraries read Federation-declared attribution scope; unified
knowledge.yaml libraries discover only registered children, verify each
snapshot's ownership, and record the actual commit or explicit source.
Full comparison replaces only clearly attributed candidates in scope and
preserves other sources. Incomplete full coverage blocks conclusions; an
explicit partial scope reports gaps and updates only verified evidence.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass, field
from typing import Iterable, Mapping, Sequence

LAYERS = ("application", "system", "business", "enterprise")
EDGE = {"system": "application", "business": "system", "enterprise": "business"}


class DistillError(ValueError):
    """Layer edge, attribution scope or coverage input is invalid."""


@dataclass(frozen=True)
class DistillCandidate:
    key: str
    text: str
    source_layer: str
    owner: str = ""
    digest: str = ""

    def __post_init__(self):
        if not self.digest:
            object.__setattr__(self, "digest", hashlib.sha256(self.text.encode("utf-8")).hexdigest())


@dataclass(frozen=True)
class DistillPlan:
    target_layer: str
    source_layer: str
    scope: tuple[str, ...]
    replace_keys: tuple[str, ...]
    preserved_keys: tuple[str, ...]
    gaps: tuple[str, ...] = ()

    @property
    def writable(self) -> bool:
        return not self.gaps


def validate_edge(target_layer: str, source_layer: str) -> None:
    if target_layer not in EDGE:
        raise DistillError(f"仅支持 system/business/enterprise 蒸馏目标层: {target_layer!r}")
    if EDGE[target_layer] != source_layer:
        raise DistillError(f"层边只允许 {EDGE[target_layer]} -> {target_layer}")


def compare(
    target_layer: str,
    source_layer: str,
    candidates: Sequence[DistillCandidate],
    existing: Mapping[str, DistillCandidate],
    *,
    scope: set[str],
    readable: bool = True,
) -> DistillPlan:
    """Full comparison: replace only in-scope attributed candidates."""
    validate_edge(target_layer, source_layer)
    gaps: list[str] = []
    if not readable:
        gaps.append("归属范围不可读或覆盖不完整")
    replace_keys: list[str] = []
    preserved: list[str] = []
    for candidate in candidates:
        if candidate.source_layer != source_layer:
            raise DistillError(f"候选层 {candidate.source_layer} 与源层 {source_layer} 不符")
        if candidate.owner in scope:
            replace_keys.append(candidate.key)
        else:
            preserved.append(candidate.key)
    for key in existing:
        if key not in replace_keys:
            preserved.append(key)
    return DistillPlan(
        target_layer=target_layer,
        source_layer=source_layer,
        scope=tuple(sorted(scope)),
        replace_keys=tuple(sorted(set(replace_keys))),
        preserved_keys=tuple(sorted(set(preserved))),
        gaps=tuple(gaps),
    )


def distill_gaps(plan: DistillPlan) -> tuple[str, ...]:
    return plan.gaps


SOURCE_KEYS = frozenset(("id", "repository", "directory"))


def has_metadata(doc) -> bool:
    """Return whether the target library uses the unified knowledge.yaml."""
    return os.path.lexists(Path(doc) / "knowledge.yaml")


def _strict_children(metadata):
    refs = metadata.get("children", [])
    if not isinstance(refs, list):
        raise DistillError("children 须为列表")
    result = []
    seen = set()
    for index, ref in enumerate(refs):
        if not isinstance(ref, dict) or set(ref) != SOURCE_KEYS:
            raise DistillError(f"children[{index}] 仅允许 id、repository、directory")
        if ref["id"] in seen:
            raise DistillError("children 身份重复")
        seen.add(ref["id"])
        result.append(dict(ref))
    return result


def _repo_top(path):
    from modules.knowledge.distribution import resolution

    try:
        raw = resolution.run_git(Path(path), "rev-parse", "--show-toplevel")
        return Path(os.fsdecode(raw.rstrip(b"\n"))).resolve()
    except (ValueError, OSError):
        return None


def _parent_locator(root, repo_top, resolution):
    if repo_top is None:
        return ".", set()
    try:
        directory = root.resolve().relative_to(repo_top).as_posix() or "."
    except ValueError:
        directory = "."
    try:
        remotes = resolution.remote_urls(repo_top)
    except ValueError:
        remotes = set()
    return directory, remotes


def _backlink_status(parent_id, parent_dir, parent_remotes, ref, metadata, resolution):
    link = metadata.get("parent")
    if link is None:
        return "missing"
    if not isinstance(link, dict) or set(link) != SOURCE_KEYS:
        return "conflict"
    if link.get("id") != parent_id or link.get("directory") != parent_dir:
        return "conflict"
    repository = link.get("repository")
    if repository == "local":
        return "matched" if ref["repository"] == "local" else "conflict"
    canonical = resolution.canonical_remote(repository)
    if canonical is None:
        return "conflict"
    if not parent_remotes or canonical not in parent_remotes:
        return "conflict"
    return "matched"


def _read_remote(ref, revision, repo_root):
    from modules.knowledge.distribution import lifecycle, resolution

    remote = ref["repository"]
    if remote == "local":
        if repo_root is None:
            raise DistillError("同仓来源缺少 Git 仓库")
        remote = resolution.default_remote(repo_root)
    if revision is not None:
        if (not isinstance(revision, str) or not revision
                or not resolution.SOURCE_REF.fullmatch(revision)
                or ".." in revision):
            raise DistillError("快照来源无效")
    scratch = Path(tempfile.mkdtemp(prefix="kb-distill-"))
    try:
        clone = scratch / "repo"
        resolution.run_git(None, "clone", "--quiet", "--no-checkout", "--",
                            remote, str(clone))
        commit = resolution.resolve_commit(clone, revision)
        if not resolution.HEX_COMMIT.fullmatch(commit):
            raise DistillError("快照提交号无效")
        branch = None
        if revision is None:
            try:
                branch = os.fsdecode(resolution.run_git(
                    clone, "symbolic-ref", "--quiet", "--short", "HEAD").rstrip(b"\n"))
            except ValueError:
                branch = None
        files = scratch / "files"
        root = resolution.extract_tree(
            clone, commit, resolution.directory_path(ref["directory"]), files)
        metadata = lifecycle.read_metadata(root)
        return metadata, {
            "commit": commit,
            "branch": branch,
            "source": resolution.display_source(remote),
        }
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def _read_local(ref, parent_repo, workspace, explicit_path):
    from modules.knowledge.distribution import lifecycle, resolution

    if explicit_path is not None:
        root = Path(explicit_path).expanduser()
        if not root.is_absolute():
            root = Path.cwd() / root
        if root.is_symlink() or not root.is_dir():
            raise DistillError("显式工作副本不存在或不安全")
        root = root.resolve()
        if not os.path.lexists(root / "knowledge.yaml"):
            candidate = root / resolution.directory_path(ref["directory"])
            if os.path.lexists(candidate / "knowledge.yaml"):
                root = candidate
        if not os.path.lexists(root / "knowledge.yaml"):
            raise DistillError("显式工作副本缺少元数据")
        repo = Path(os.fsdecode(resolution.run_git(
            root, "rev-parse", "--show-toplevel").rstrip(b"\n"))).resolve()
        relative = root.relative_to(repo).as_posix() if root != repo else "."
        if relative != ref["directory"]:
            raise DistillError("显式工作副本目录不符")
        if ref["repository"] == "local":
            if parent_repo is None or repo != parent_repo:
                raise DistillError("显式工作副本仓库不符")
        else:
            canonical = resolution.canonical_remote(ref["repository"])
            try:
                remotes = resolution.remote_urls(repo)
            except ValueError as exc:
                raise DistillError("显式工作副本仓库无效") from exc
            if canonical is None or canonical not in remotes:
                raise DistillError("显式工作副本仓库不符")
    else:
        if ref["repository"] == "local":
            if parent_repo is None:
                raise DistillError("同仓来源缺少 Git 仓库")
            root = resolution.library_path(
                parent_repo, resolution.directory_path(ref["directory"]))
        else:
            root = resolution.resolve_library(
                ref, workspace, current_repo=parent_repo)
        repo = _repo_top(root)
        if repo is None:
            raise DistillError("子库工作副本不在 Git 仓库")
    metadata = lifecycle.read_metadata(root)
    head = None
    dirty = None
    try:
        head = os.fsdecode(resolution.run_git(
            repo, "rev-parse", "--verify", "HEAD").strip())
    except ValueError:
        head = None
    try:
        relative = root.resolve().relative_to(repo).as_posix() or "."
        dirty = bool(resolution.run_git(
            repo, "status", "--porcelain", "--", relative).strip())
    except (ValueError, OSError):
        dirty = None
    return metadata, {
        "commit": head,
        "branch": None,
        "source": "local",
        "worktree": True,
        "dirty": dirty,
    }


def _resolve_source_mode(override, formal):
    """Return mode, requested evidence, remote flag, revision and local path."""
    if override is None:
        if formal:
            return "remote-default", None, True, None, None
        return "local-default", None, False, None, None
    text = str(override).strip()
    if not text:
        raise DistillError("显式来源不能为空")
    if text in ("local", "worktree"):
        return "local-explicit", text, False, None, None
    if text.startswith("path:"):
        target = text[5:]
        if not target:
            raise DistillError("显式工作副本路径不能为空")
        return "local-explicit", text, False, None, target
    if text.startswith("revision:"):
        return "remote-explicit", text, True, text[9:], None
    if text.startswith("branch:"):
        return "remote-explicit", text, True, text[7:], None
    expanded = Path(os.path.expanduser(text))
    if (text.startswith(("./", "../", "~/")) or expanded.is_absolute()
            or (expanded.exists() and expanded.is_dir())):
        return "local-explicit", text, False, None, text
    return "remote-explicit", text, True, text, None


def _inspect_source(ref, override, *, formal, parent_meta, parent_repo,
                    parent_dir, parent_remotes, workspace, expected_layer):
    from modules.knowledge.distribution import resolution

    initial_source = ("local" if ref["repository"] == "local" and not formal
                      else (resolution.display_source(ref["repository"])
                            if ref["repository"] != "local" else "local"))
    record = {
        "id": ref["id"], "name": None, "layer": None,
        "repository": ref["repository"], "directory": ref["directory"],
        "status": "unavailable", "mode": None, "requested": None,
        "commit": None, "branch": None, "source": initial_source,
        "backlink": None, "reason": "",
    }
    try:
        mode, requested, remote, revision, explicit_path = _resolve_source_mode(
            override, formal)
        record.update(mode=mode, requested=requested)
        if remote:
            metadata, evidence = _read_remote(ref, revision, parent_repo)
        else:
            metadata, evidence = _read_local(
                ref, parent_repo, workspace, explicit_path)
    except Exception as exc:
        record["reason"] = str(exc) or exc.__class__.__name__
        return record
    record.update({
        "name": metadata.get("name"),
        "layer": metadata.get("layer"),
        "commit": evidence.get("commit"),
        "branch": evidence.get("branch"),
        "source": evidence.get("source"),
    })
    if "worktree" in evidence:
        record["worktree"] = evidence["worktree"]
    if "dirty" in evidence:
        record["dirty"] = evidence["dirty"]
    problems = []
    if metadata.get("id") != ref["id"]:
        problems.append("知识库 ID 不符")
    if metadata.get("layer") != expected_layer:
        problems.append(f"子库层级非相邻下层（期望 {expected_layer}）")
    backlink = _backlink_status(
        parent_meta["id"], parent_dir, parent_remotes, ref, metadata, resolution)
    record["backlink"] = backlink
    if backlink == "conflict":
        problems.append("子库父库声明冲突")
    if problems:
        record["status"] = "inconsistent"
        record["reason"] = "；".join(problems)
    else:
        record["status"] = "verified"
        record["reason"] = ""
    return record


def _failed_scope(exc, target_layer=None, source_layer=None):
    return {
        "owners": [], "readable": False, "gaps": [str(exc)],
        "warnings": [], "partial": False, "complete": False,
        "coverage": {
            "mode": "full", "registered": [], "selected": [],
            "verified": [], "missing": [], "uncovered": [], "complete": False,
        },
        "sources": [], "structure": "knowledge-v1",
        "target_layer": target_layer, "source_layer": source_layer,
        "owner_map": {},
    }


def _selectors(scope):
    if scope is None:
        return []
    items = [scope] if isinstance(scope, str) else list(scope)
    result = []
    for item in items:
        if not isinstance(item, str):
            raise DistillError("局部范围子库标识无效")
        for part in item.split(","):
            if part.strip():
                result.append(part.strip())
    return result


def _metadata_scope(root, *, receipt, formal, sources, scope, workspace):
    from modules.knowledge.distribution import lifecycle, resolution

    target_layer = None
    source_layer = None
    try:
        metadata = lifecycle.read_metadata(root)
        target_layer = metadata.get("layer")
        source_layer = EDGE.get(target_layer)
        if source_layer is None:
            raise DistillError(f"目标层 {target_layer!r} 不支持向下提炼")
        refs = _strict_children(metadata)
        selectors = _selectors(scope)
    except Exception as exc:
        return _failed_scope(exc, target_layer, source_layer)

    if sources is None:
        overrides = {}
    elif isinstance(sources, Mapping):
        overrides = {str(key): str(value) for key, value in sources.items()}
    else:
        return _failed_scope(DistillError("显式来源须为映射"), target_layer, source_layer)
    ids = {ref["id"] for ref in refs}
    resolved_overrides = {}
    name_overrides = {}
    for key, value in overrides.items():
        if key in ids:
            resolved_overrides[key] = value
        else:
            matched = [ref["id"] for ref in refs if ref["directory"] == key]
            if len(matched) == 1:
                resolved_overrides[matched[0]] = value
            elif len(matched) > 1:
                return _failed_scope(
                    DistillError(f"显式来源目录标识歧义: {key}"),
                    target_layer, source_layer)
            else:
                name_overrides[key] = value

    parent_repo = _repo_top(root)
    parent_dir, parent_remotes = _parent_locator(root, parent_repo, resolution)
    cache = {}

    def inspect(ref):
        if ref["id"] not in cache:
            override = resolved_overrides.get(ref["id"])
            cache[ref["id"]] = _inspect_source(
                ref, override, formal=formal, parent_meta=metadata,
                parent_repo=parent_repo, parent_dir=parent_dir,
                parent_remotes=parent_remotes, workspace=workspace,
                expected_layer=source_layer)
        return cache[ref["id"]]

    if name_overrides:
        for ref in refs:
            if ref["id"] not in resolved_overrides and ref["id"] not in cache:
                cache[ref["id"]] = _inspect_source(
                    ref, None, formal=formal, parent_meta=metadata,
                    parent_repo=parent_repo, parent_dir=parent_dir,
                    parent_remotes=parent_remotes, workspace=workspace,
                    expected_layer=source_layer)
        by_name = {}
        for ref in refs:
            name = cache.get(ref["id"], {}).get("name")
            if isinstance(name, str) and name:
                by_name.setdefault(name, []).append(ref["id"])
        for key, value in name_overrides.items():
            matched = by_name.get(key, [])
            if len(matched) > 1:
                return _failed_scope(
                    DistillError(f"显式来源子库名称歧义: {key}"),
                    target_layer, source_layer)
            if not matched:
                return _failed_scope(
                    DistillError(f"显式来源包含未登记或无法识别的子库: {key}"),
                    target_layer, source_layer)
            if matched[0] in resolved_overrides:
                return _failed_scope(
                    DistillError(f"显式来源重复指定子库: {key}"),
                    target_layer, source_layer)
            resolved_overrides[matched[0]] = value
            cache.pop(matched[0], None)

    partial = bool(selectors)
    selected = set()
    if partial:
        remaining = []
        for selector in selectors:
            matched = [ref["id"] for ref in refs
                       if selector == ref["id"] or selector == ref["directory"]]
            if len(matched) > 1:
                return _failed_scope(
                    DistillError(f"局部范围子库标识歧义: {selector}"),
                    target_layer, source_layer)
            if matched:
                selected.add(matched[0])
            else:
                remaining.append(selector)
        if remaining:
            names = {}
            for ref in refs:
                if ref["id"] in selected:
                    continue
                record = inspect(ref)
                name = record.get("name")
                if isinstance(name, str) and name:
                    names.setdefault(name, []).append(ref["id"])
            for selector in remaining:
                matched = names.get(selector, [])
                if len(matched) > 1:
                    return _failed_scope(
                        DistillError(f"局部范围子库标识歧义: {selector}"),
                        target_layer, source_layer)
                if matched:
                    selected.add(matched[0])
                else:
                    return _failed_scope(
                        DistillError(f"局部范围包含未登记或无法识别的子库: {selector}"),
                        target_layer, source_layer)

    records = []
    verified = []
    gaps = []
    warnings = []
    for ref in refs:
        if partial and ref["id"] not in selected:
            record = {
                "id": ref["id"], "name": None, "layer": None,
                "repository": ref["repository"], "directory": ref["directory"],
                "status": "uncovered", "mode": "not-read", "requested": None,
                "commit": None, "branch": None, "source": None,
                "backlink": None, "reason": "未纳入本次局部范围",
            }
            records.append(record)
            gaps.append(f"{ref['id']}: 未纳入本次局部范围")
            continue
        record = inspect(ref)
        records.append(record)
        if record["status"] == "verified":
            verified.append(record)
            if record.get("backlink") == "missing":
                warnings.append(
                    f"{record.get('name') or ref['id']}: 子库未声明父库")
        else:
            label = (f"{ref['id']}({record['name']})"
                     if record.get("name") else ref["id"])
            gaps.append(f"{label}: {record.get('reason') or '不可用'}")

    counts = {}
    for record in verified:
        if record.get("name"):
            counts[record["name"]] = counts.get(record["name"], 0) + 1
    owners = []
    owner_map = {}
    for record in verified:
        name = record.get("name")
        if not isinstance(name, str) or not name:
            continue
        if counts[name] == 1:
            if name not in owners:
                owners.append(name)
            owner_map[name] = name
        owner_map[record["id"]] = name
    if any(count > 1 for count in counts.values()):
        warnings.append("存在重名子库，按 ID 归属候选")

    registered = [ref["id"] for ref in refs]
    selected_ids = [ref["id"] for ref in refs if not partial or ref["id"] in selected]
    verified_ids = [record["id"] for record in verified]
    missing_ids = [record["id"] for record in records
                   if record["status"] in ("unavailable", "inconsistent")]
    uncovered_ids = [record["id"] for record in records
                     if record["status"] == "uncovered"]
    complete = (not partial and not gaps and len(verified) == len(refs))
    readable = bool(verified) if partial else complete
    if not partial and not complete:
        owners = []
    coverage = {
        "mode": "partial" if partial else "full",
        "registered": registered,
        "selected": selected_ids,
        "verified": verified_ids,
        "missing": missing_ids,
        "uncovered": uncovered_ids,
        "complete": complete,
    }
    result = {
        "owners": owners, "readable": readable, "gaps": gaps,
        "warnings": warnings, "partial": partial, "complete": complete,
        "coverage": coverage, "sources": records,
        "structure": "knowledge-v1", "target_layer": target_layer,
        "source_layer": source_layer, "owner_map": owner_map,
    }
    if receipt is not None:
        if target_layer != "system":
            raise DistillError("回执接收方须为系统库")
        matches = []
        verified_by_id = {record["id"]: record for record in verified}
        for ref in refs:
            try:
                if ref["repository"] == "local":
                    if parent_repo is None:
                        continue
                    local_root = resolution.library_path(
                        parent_repo, resolution.directory_path(ref["directory"]))
                else:
                    local_root = resolution.resolve_library(
                        ref, workspace, current_repo=parent_repo)
            except (ValueError, OSError, RuntimeError):
                continue
            if not Path(receipt).resolve().is_relative_to(local_root.resolve()):
                continue
            record = verified_by_id.get(ref["id"])
            if record is None:
                raise DistillError("回执来源快照未核实")
            matches.append(record["name"])
        if len(matches) != 1 or owners.count(matches[0]) != 1:
            raise DistillError("回执须唯一归属已登记应用")
        result["receipt_owner"] = matches[0]
    return result


def attribution_scope(doc, *, receipt=None, formal=True, sources=None,
                      scope=None, workspace=None) -> dict:
    """Read registered child sources; legacy slots are used only without metadata."""
    root = Path(doc)
    if has_metadata(root):
        return _metadata_scope(
            root, receipt=receipt, formal=formal, sources=sources,
            scope=scope, workspace=workspace)

    from modules.knowledge.federation.manifest import read as read_manifest

    path = root / "knowledge-links.yaml"
    try:
        entries = read_manifest(path)
    except (OSError, ValueError) as exc:
        return {"owners": [], "readable": False, "gaps": [str(exc)]}
    owners = [str(item.get("name")) for item in entries if item.get("type") == "child" and item.get("name")]
    scope_result = {"owners": owners, "readable": True, "gaps": []}
    if receipt is not None:
        from modules.knowledge.federation.links import resolve_link_path

        if [e.get("dir") for e in entries if e["type"] == "meta"] != ["system"]:
            raise DistillError("回执接收方须为系统库")
        matches = []
        for entry in entries:
            if entry["type"] != "child":
                continue
            base = resolve_link_path(root, entry["path"])
            child = (base / entry.get("dir", "")).resolve()
            child.relative_to(base)
            if receipt.resolve().is_relative_to(child):
                matches.append(entry["name"])
        if len(matches) != 1 or owners.count(matches[0]) != 1:
            raise DistillError("回执须唯一归属已登记应用")
        scope_result["receipt_owner"] = matches[0]
    return scope_result


def _instant(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise DistillError("规则与申请时间须含时区")
    return stamp


def _review_threshold(row, rule):
    if row["clause"] != rule["clause"] or not rule["source"]:
        raise DistillError("规则依据与回执条款不匹配")
    row["rule"] = rule
    if row["identity"] not in rule["identities"] or row["entry"] not in rule["entries"]:
        return "不适用"
    if row.get("matched", True) is not True:
        row["gaps"].append("未匹配分发条件")
        return "待核实"
    threshold = rule["new" if _instant(row["at"]) >= _instant(rule["effective"]) else "old"]
    if type(row.get("amount")) is not int or row["amount"] < 0:
        raise DistillError("金额与门槛须为非负整数元")
    row["threshold"] = threshold
    if type(row.get("reviewed")) is not bool:
        row["gaps"].append("缺复核行为")
        return "待核实"
    return "符合" if row["reviewed"] == (row["amount"] >= threshold) else "偏差"


def review_receipts(rows, scope, rule=None):
    """Keep each contribution tied to its owner, clause and observed scope."""
    if not scope.get("receipt_owner") or not isinstance(rows, list) or not rows:
        raise DistillError("须由系统库接收非空应用回执列表")
    if rule is not None:
        for field in ("identities", "entries"):
            values = rule.get(field)
            if not isinstance(values, list) or not values or not all(isinstance(v, str) and v.strip() for v in values):
                raise DistillError(f"缺少规则范围 {field}")
        if any(type(rule.get(k)) is not int or rule[k] < 0 for k in ("old", "new")):
            raise DistillError("门槛须为非负整数元")
        _instant(rule["effective"])
    candidates = {}
    reports, gaps = [], []
    fields = ("owner", "kind", "operation", "clause", "identity", "entry", "environment", "version")
    for row in rows:
        if row["owner"] != scope["receipt_owner"] or row["kind"] not in {"能力", "条款", "协作", "数据", "偏差"}:
            raise DistillError("回执归属或类别无效")
        for field in (*fields, "behavior", "impact"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                raise DistillError(f"缺少回执字段 {field}")
        if not isinstance(row.get("gaps"), list):
            raise DistillError("须列出缺口")
        if {"threshold", "result", "rule"}.intersection(row):
            raise DistillError("核对结论由系统生成")
        row = dict(row, gaps=list(row["gaps"]))
        row["result"] = _review_threshold(row, rule) if rule else "候选"
        evidence = row.get("evidence")
        if not isinstance(evidence, str) or not evidence.strip():
            row["gaps"].append("缺应用证据")
        if row["kind"] == "协作":
            consumer = row.get("consumer_evidence")
            if not isinstance(consumer, str) or not consumer.strip() or consumer.strip() == str(evidence).strip():
                row["gaps"].append("缺独立消费者证据")
        reports.append(row)
        if row["gaps"]:
            row["result"] = "待核实"
            gaps.append({"entry": row["entry"], "reasons": row["gaps"]})
        if row["result"] in ("不适用", "待核实"):
            continue
        identity = [row[f] for f in fields] + [row.get("at"), row.get("amount")]
        key = "receipt:" + hashlib.sha256(json.dumps(identity).encode()).hexdigest()
        text = json.dumps(row, ensure_ascii=False, sort_keys=True)
        if "|" in text or key in candidates:
            raise DistillError("回执含表格分隔符或范围冲突")
        candidates[key] = DistillCandidate(key, text, "application", owner=row["owner"])
    if rule:
        covered = {r["entry"] for r in reports if r["result"] in ("符合", "偏差")}
        for entry in sorted(set(rule["entries"]) - covered):
            gaps.append({"entry": entry, "reasons": ["缺适用入口证据"]})
    return list(candidates.values()), reports, gaps


__all__ = [
    "review_receipts",
    "DistillCandidate",
    "DistillError",
    "DistillPlan",
    "EDGE",
    "LAYERS",
    "attribution_scope",
    "has_metadata",
    "compare",
    "distill_gaps",
    "validate_edge",
]
