"""在回归前用任务起点和完成日定版。重试复用同一起点与完成日。"""
import ast
import hashlib
import json
from pathlib import Path

import yaml

from modules.core.development import packaging as pkg


def digest(root):
    """包语义和实际分发文件。忽略自身发行号、注释、排版与研发资源。"""
    root = Path(root)
    data = pkg.load_v2(root)
    del data["version"]
    dist = data["distribution"]
    dist.pop("dev", None)
    dist["include"] = sorted({str(Path(item)) for item in dist["include"]})
    files = {}
    for item in dist["include"]:
        path = root / item
        for file in path.rglob("*") if path.is_dir() else [path]:
            if file.is_file():
                name = file.relative_to(root).as_posix()
                content = b"" if name == "manifest.yaml" else file.read_bytes()
                files[name] = file.stat().st_mode & 0o111, hashlib.sha256(content).hexdigest()
    return hashlib.sha256(json.dumps([data, files], sort_keys=True).encode()).hexdigest()


def _stamp(path):
    return path.stat().st_mtime_ns, hashlib.sha256(path.read_bytes()).digest()


def _catalog(root):
    result = {}
    for top in ("modules", "skills"):
        for path in sorted((Path(root).resolve() / top).rglob("manifest.yaml")):
            if path.resolve() != path:
                raise ValueError(f"redirected manifest: {path}")
            stamp = _stamp(path)
            data = pkg.load_v2(path.parent)
            key = data["kind"], data["name"]
            if key in result:
                raise ValueError(f"duplicate package: {key}")
            result[key] = path, data, stamp
    return result


def _bump(value, changes):
    major, minor, patch = pkg.contract(value)
    levels = ("internal", "patch", "minor", "major")
    level = max([0] + [levels.index(change) for change in changes])
    return (value, f"{major}.{minor}.{patch+1}", f"{major}.{minor+1}.0", f"{major+1}.0.0")[level]


def _public(root, data):
    result = set()
    for name, entry in data["exports"].items():
        result.add((name, entry))
        path = root / entry
        if path.suffix == ".py" and path.is_file():
            for node in ast.parse(path.read_bytes(), filename=str(path)).body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    if not node.name.startswith("_"):
                        result.add((name, entry, node.name))
    return result


def _consumers(catalog, key):
    return sorted(owner for owner, (_, item, _) in catalog.items()
                  for _, deps in pkg.dependency_groups(item)
                  if key[0] == "module" and key[1] in deps)


def finalize(base, work, day, impacts, *, approved=()):
    """按 (kind, name) 接收公开影响列表。起点为只读的任务前 agent 树。"""
    before, after = _catalog(base), _catalog(work)
    if before.keys() != after.keys() or impacts.keys() - after.keys():
        raise ValueError("unmatched package identities")
    plan = {}
    for key, (path, data, _) in after.items():
        source, old, _ = before[key]
        if digest(source.parent) == digest(path.parent):
            continue
        previous, serial = pkg.release(old["version"])
        if day < previous:
            raise ValueError(f"release date moved backward: {key}")
        version = f"{day:%Y.%m%d}.{serial+1 if day == previous else 1}"
        prior, current = _public(source.parent, old), _public(path.parent, data)
        changes = list(impacts.get(key, ()))
        if prior - current:
            changes.append("major")
        if current - prior:
            changes.append("minor")
        if "major" in changes and key not in approved:
            raise ValueError(f"{key} 删除或破坏 {sorted(prior-current)}，消费者 {_consumers(before, key)}，"
                             f"须确认迁移到新接口及回退到 {old['version']} 的影响")
        contract = _bump(old["contract"], changes)
        if (data["version"], data["contract"]) != (version, contract):
            plan[path] = dict(data, version=version, contract=contract)
    for path, _, stamp in after.values():
        if _stamp(path) != stamp:
            raise ValueError(f"manifest changed: {path}")
    for path, data in plan.items():
        path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return list(plan)
