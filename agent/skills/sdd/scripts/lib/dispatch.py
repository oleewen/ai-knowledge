"""Read-only batch proposal. Ownership and claims stay with SDD."""
import json
import os
import re
import stat
import subprocess
import sys
import unicodedata
from pathlib import Path


def string_keys(value):
    return isinstance(value, list) and all(
        isinstance(key, str) and key and key == key.strip() for key in value
    )


def git(root, *args):
    proc = subprocess.run(["git", "--no-replace-objects", "-C", root, *args],
                          capture_output=True)
    if proc.returncode:
        raise ValueError(f"Git {args[0]} 检查失败")
    return proc.stdout


SERIAL_ONLY = object()
MAX_DIRECTORY_ENTRIES = 1024


def resource_identities(explicit):
    """Bound the whole declaration. Never descend through links or Git roots."""
    identities = set()
    pending = []
    for path in explicit:
        if path.resolve() != path:
            return None
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue  # Future outputs still participate in path comparisons.
        identities.add((info.st_dev, info.st_ino))
        if stat.S_ISDIR(info.st_mode):
            pending.append(path)
        elif not stat.S_ISREG(info.st_mode):
            return None

    remaining = MAX_DIRECTORY_ENTRIES
    while pending:
        directory = pending.pop()
        try:
            (directory / ".git").lstat()
        except FileNotFoundError:
            pass
        else:
            return None
        with os.scandir(directory) as entries:
            for child in entries:
                remaining -= 1
                if remaining < 0:
                    return None
                info = child.stat(follow_symlinks=False)
                identities.add((info.st_dev, info.st_ino))
                if stat.S_ISDIR(info.st_mode):
                    pending.append(Path(child.path))
                elif not stat.S_ISREG(info.st_mode):
                    return None
    return identities


def declaration(item, *, accepting=False):
    if item is None:
        return None
    if not isinstance(item, dict) or item.keys() - {
            "workspace", "writes", "shared", "databases", "ports"}:
        raise ValueError("资源声明字段无效")
    workspace = item.get("workspace")
    if not string_keys([workspace]) or not Path(workspace).is_absolute():
        raise ValueError("workspace 必须为工作树绝对路径")
    root = Path(workspace).resolve(strict=True)
    if Path(git(root, "rev-parse", "--show-toplevel").decode().rstrip("\n")) != root:
        raise ValueError("workspace 须为 Git 工作树根")
    writes = item.get("writes")
    if writes is None:
        return None
    shared = item.get("shared", [])
    databases = item.get("databases", [])
    ports = item.get("ports", [])
    if not writes or not all(map(string_keys, (writes, shared, databases))):
        raise ValueError("writes 不能为空，路径和数据库须为字符串数组")
    if not isinstance(ports, list) or not all(type(n) is int and 0 < n < 65536 for n in ports):
        raise ValueError("ports 须为有效端口数组")
    paths = set()
    for name in shared:
        if not Path(name).is_absolute():
            raise ValueError("shared 须为绝对路径")
        paths.add(Path(name).resolve() if accepting else Path(name))
    scopes = set()
    for name in writes:
        path = Path(name)
        if ".." in path.parts:
            raise ValueError("writes 不允许上跳")
        relative = (path if path.is_absolute() else root / path).relative_to(root)
        if not relative.parts:
            raise ValueError("只声明工作树不能并行")
        scopes.add(relative)
    if accepting:
        return root, scopes
    paths.update(root / scope for scope in scopes)
    try:
        identities = resource_identities(paths)
    except (OSError, RuntimeError):
        return SERIAL_ONLY
    if identities is None:
        return SERIAL_ONLY
    paths.add(root)  # Workspace ownership only. Never enumerate it implicitly.
    return conflict_keys(paths), conflict_keys(scopes), identities, set(databases), set(ports)


def conflict_keys(paths):
    """Conservative preflight only. Git acceptance keeps exact path spelling."""
    return {Path(unicodedata.normalize("NFD", str(path)).casefold()) for path in paths}


def accept(data, approval):
    """The coordinator supplies the original claim snapshot independently of stdin."""
    if not isinstance(approval, dict) or set(approval) != {"declaration", "base"}:
        raise ValueError("原批准记录须包含 declaration、base")
    if not isinstance(data, dict) or set(data) != {"declaration", "base", "candidate"}:
        raise ValueError("接收须提供 declaration、base、candidate")
    approved = declaration(approval["declaration"], accepting=True)
    if approved is None:
        raise ValueError("写入范围未知，暂停接收")
    root, scopes = approved
    base, candidate = approval["base"], data["candidate"]
    for revision in (base, candidate):
        if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", revision):
            raise ValueError("须提供完整提交号")
        if git(root, "rev-parse", "--verify", revision + "^{commit}").decode().strip() != revision:
            raise ValueError("提交号不匹配")
    git(root, "merge-base", "--is-ancestor", base, candidate)
    raw = git(root, "diff", "--name-only", "--no-renames", "--no-ext-diff",
              "--ignore-submodules=none", "-z", base, candidate, "--")
    changed = raw.decode().split("\0")[:-1]
    outside = [name for name in changed
               if not any(Path(name).is_relative_to(scope) for scope in scopes)]
    result = dict(base=base, candidate=candidate, changed=changed, outside=outside)
    if any(data[key] != approval[key] for key in approval):
        result["error"] = "声明或基线与原批准记录不符，暂停相关集成，保留原认领"
    elif outside:
        result["error"] = "提交越界，暂停相关集成，保留原认领"
    return result


def overlaps(left, right):
    return any(a.is_relative_to(b) or b.is_relative_to(a) for a in left for b in right)


def conflicts(left, right):
    if left is SERIAL_ONLY or right is SERIAL_ONLY:
        return True
    paths, scopes, identities, databases, ports = left
    other_paths, other_scopes, other_ids, other_databases, other_ports = right
    return (overlaps(paths, other_paths) or overlaps(scopes, other_scopes)
            or bool(identities & other_ids or databases & other_databases or ports & other_ports))


def propose(data, *, preflight=False, limit=None):
    if not isinstance(data, dict):
        return dict(batch=[], error="调度输入必须为对象")
    unknown = data.keys() - {"ready", "active", "candidates", "serial_safe", "dependencies"}
    if unknown:
        return dict(batch=[], error=f"未知字段 {sorted(unknown)}")
    ready = data.get("ready")
    active = data.get("active")
    tasks = data.get("candidates")
    if not string_keys(ready) or len(set(ready)) != len(ready):
        return dict(batch=[], error="ready 必须为无重复的编号数组")
    if not isinstance(active, list) or (not preflight and not string_keys(active)):
        return dict(batch=[], error="active 必须为资源键数组")
    if not isinstance(tasks, dict):
        return dict(batch=[], error="candidates 必须为对象")
    if not isinstance(data.get("serial_safe", False), bool):
        return dict(batch=[], error="serial_safe 必须为布尔值")
    for key in ready:
        if key not in tasks:
            return dict(batch=[], error=f"缺少 candidates.{key}")
    for key, resources in tasks.items():
        if not string_keys([key]) or (not preflight and resources is not None and
                                     (not resources or not string_keys(resources))):
            return dict(batch=[], error=f"candidates.{key} 需要有效票号及非空资源键数组或 null")
    if limit is not None and limit < 0:
        raise ValueError("剩余名额不能为负")
    if "dependencies" in data:
        from .schedule import priorities
        graph = data["dependencies"]
        if (not isinstance(graph, dict) or not set(ready) <= graph.keys()
                or not string_keys(list(graph))
                or any(not string_keys(deps) or not set(deps) <= graph.keys()
                       or len(set(deps)) != len(deps) for deps in graph.values())):
            raise ValueError("dependencies 须覆盖就绪票和所有依赖")
        ready = sorted(ready, key=priorities(graph))
    if preflight:
        busy = [declaration(item) for item in active]
        if None in busy:
            raise ValueError("活动范围未知，暂停并行")
        tasks = {key: declaration(item) for key, item in tasks.items()}
    else:
        busy = set(active)
    if any(tasks[key] is None for key in ready):
        if data.get("serial_safe") is not True:
            return dict(batch=[], error="candidates 含 null，须确认独占并设置 serial_safe")
        return dict(batch=[] if busy or limit == 0 else ready[:1])
    batch = []
    for key in ready:
        if len(batch) == limit:
            break
        resources = tasks[key]
        if preflight:
            if any(conflicts(resources, other) for other in busy):
                continue
            busy.append(resources)
            batch.append(key)
        elif busy.isdisjoint(resources):
            busy.update(resources)
            batch.append(key)
    return dict(batch=batch)


def unique_fields(pairs):
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError(f"重复字段或票号 {key}")
        fields[key] = value
    return fields


def execute(data, *, preflight=False, approval=None, limit=None):
    if approval == "":
        raise ValueError("--accept 须由协调者指定原批准记录路径")
    if approval is not None:
        with open(approval, encoding="utf-8") as source:
            return accept(data, json.load(source, object_pairs_hook=unique_fields))
    return propose(data, preflight=preflight, limit=limit)


def command(args, graph):
    try:
        data = json.load(sys.stdin, object_pairs_hook=unique_fields)
        if args.feature is not None:
            if args.accept is not None or args.limit is None:
                raise ValueError("现场排程须提供剩余名额且不能混用 --accept")
            if not isinstance(data, dict) or {"ready", "dependencies", "tickets"} & data.keys():
                raise ValueError("现场排程从 Feature 读取就绪票与依赖")
            if graph.get("publication_blocker"):
                raise ValueError(graph["publication_blocker"])
            if not graph["ok"] or "dependencies" not in graph:
                raise ValueError("活动工单图检查未通过")
            required = {key for key, status in graph["statuses"].items()
                        if status in ("claimed", "implemented")}
            active = data.get("active")
            if required or isinstance(active, dict):
                if not isinstance(active, dict) or not required <= active.keys():
                    raise ValueError(f"active 须按票号声明全部在途资源 {sorted(required)}")
                if args.preflight:
                    data["active"] = list(active.values())
                else:
                    if any(not keys or not string_keys(keys) for keys in active.values()):
                        raise ValueError("每张在途票须声明非空资源键数组")
                    data["active"] = [key for keys in active.values() for key in keys]
            data.update(ready=graph["ready"], dependencies=graph["dependencies"])
        if args.preview and not args.preflight and isinstance(data, dict) and "tickets" in data:
            from .schedule import analyze
            if data.keys() - {"tickets", "suggestions"}:
                raise ValueError("静态排程不能混用现场资源")
            return dict(ok=True, **analyze(data, args.limit))
        result = execute(data, preflight=args.preflight, approval=args.accept, limit=args.limit)
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
        result = dict(batch=[], error=str(exc))
    if "error" in result:
        return dict(result, ok=False, errors=[dict(code="input", message=result["error"])])
    return dict(result, ok=True)
