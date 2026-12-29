"""在回归前用任务起点和完成日定版。重试复用同一起点与完成日。"""
import ast
import hashlib
import json
from pathlib import Path

import yaml

from modules.core.development import packaging as pkg
from modules.core.foundation.common import filesystem


def digest(root):
    """包语义和实际分发文件。忽略自身发行号、注释、排版与研发资源。"""
    root = Path(root)
    data = pkg.load_v2(root)
    del data["version"]
    for _, dependencies in pkg.dependency_groups(data):
        for name, span in dependencies.items():
            dependencies[name] = pkg.interval(span)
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
    return filesystem.snapshot(path.parent, path.name)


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


def _signature(node):
    args = node.args
    positional = args.posonlyargs + args.args
    required = len(positional) - len(args.defaults)
    params = {}
    for i, arg in enumerate(positional):
        key = i if i < len(args.posonlyargs) else arg.arg
        params[key] = (i, i < required)
    for arg, default in zip(args.kwonlyargs, args.kw_defaults):
        params[arg.arg] = (None, default is None)
    binding = tuple(ast.unparse(d) for d in node.decorator_list
                    if ast.unparse(d).split(".")[-1] in {"classmethod", "staticmethod", "property"})
    return (type(node), binding), bool(args.vararg), bool(args.kwarg), params


def _tightened(old, new):
    if old == new:
        return False
    kind, varargs, kwargs, before = old
    new_kind, new_args, new_kwargs, after = new
    if kind != new_kind or (varargs and not new_args) or (kwargs and not new_kwargs):
        return True
    for key, (index, _) in before.items():
        if key not in after or (index is not None and after[key][0] != index):
            return True
    return any(required and (key not in before or not before[key][1])
               for key, (_, required) in after.items())


def _reexport_signature(root, path, node, symbol, bodies, seen):
    """仅静态跟随包内显式相对导入，不执行被检查的代码。"""
    if not isinstance(node, ast.ImportFrom) or not node.level or not node.module:
        return None
    if node.level > len(path.relative_to(root).parts):
        return None
    module = path.parents[node.level - 1].joinpath(*node.module.split("."))
    target = module / "__init__.py"
    if not target.is_file():
        target = module.with_suffix(".py")
    if not target.is_file() or not target.resolve().is_relative_to(root.resolve()):
        return None
    if (target, symbol) in seen:
        return None
    seen.add((target, symbol))
    if target not in bodies:
        bodies[target] = ast.parse(target.read_bytes(), filename=str(target)).body
    for item in bodies[target]:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name == symbol:
            return _signature(item)
        if isinstance(item, ast.ImportFrom):
            for alias in item.names:
                if (alias.asname or alias.name) == symbol:
                    return _reexport_signature(root, target, item, alias.name, bodies, seen)
    return None


def _public(root, data):
    result = {}
    bodies = {}
    for name, entry in data["exports"].items():
        result[name, entry] = None
        path = root / entry
        if path.suffix == ".py" and path.is_file():
            body = ast.parse(path.read_bytes(), filename=str(path)).body
            explicit = None
            for node in body:
                if isinstance(node, (ast.Assign, ast.AnnAssign)):
                    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                    if any(isinstance(t, ast.Name) and t.id == "__all__" for t in targets):
                        if isinstance(node.value, (ast.Tuple, ast.List, ast.Set)):
                            explicit = set(ast.literal_eval(node.value))

            def public(symbol):
                return symbol in explicit if explicit is not None else not symbol.startswith("_")

            functions = (ast.FunctionDef, ast.AsyncFunctionDef)
            for node in body:
                if isinstance(node, (ast.ImportFrom, ast.Import)):
                    for alias in node.names:
                        symbol = alias.asname or alias.name.split(".")[0]
                        if public(symbol) and (explicit is not None or alias.asname or
                                               isinstance(node, ast.ImportFrom) and node.module != "__future__"):
                            result[name, entry, symbol] = _reexport_signature(
                                root, path, node, alias.name, bodies, set())
                elif isinstance(node, functions) and public(node.name):
                    result[name, entry, node.name] = _signature(node)
                elif isinstance(node, ast.ClassDef) and public(node.name):
                    result[name, entry, node.name] = None
                    for method in node.body:
                        if isinstance(method, functions):
                            if not method.name.startswith("_") or method.name == "__init__":
                                result[name, entry, f"{node.name}.{method.name}"] = _signature(method)
            if explicit is not None:
                for symbol in explicit:
                    result[name, entry, "__all__", symbol] = None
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
    for key, (path, data, stamp) in after.items():
        source, old, _ = before[key]
        if digest(source.parent) == digest(path.parent):
            continue
        previous, serial = pkg.release(old["version"])
        if day < previous:
            raise ValueError(f"release date moved backward: {key}")
        version = f"{day:%Y.%m%d}.{serial+1 if day == previous else 1}"
        prior, current = _public(source.parent, old), _public(path.parent, data)
        changes = list(impacts.get(key, ()))
        broken = prior.keys() - current.keys()
        for symbol in prior.keys() & current.keys():
            if prior[symbol] != current[symbol]:
                if None in (prior[symbol], current[symbol]) or _tightened(prior[symbol], current[symbol]):
                    broken.add(symbol)
                else:
                    changes.append("minor")
        if broken:
            changes.append("major")
        if current.keys() - prior.keys():
            changes.append("minor")
        if "major" in changes and key not in approved:
            raise ValueError(f"{key} 删除或破坏 {sorted(broken)}，消费者 {_consumers(before, key)}，"
                             f"须确认迁移到新接口及回退到 {old['version']} 的影响")
        contract = _bump(old["contract"], changes)
        if (data["version"], data["contract"]) != (version, contract):
            plan[path] = dict(data, version=version, contract=contract)
    write_batch(work, {path: stamp for path, _, stamp in after.values()}, plan)
    return list(plan)


def write_batch(root, expected, plan):
    """先准备完整批次。回滚仅使用本批成功替换返回的快照。"""
    root = Path(root).resolve()
    payload = {path: yaml.safe_dump(data, sort_keys=False, allow_unicode=True).encode()
               for path, data in plan.items()}
    originals = {}
    for path, stamp in expected.items():
        current, content = filesystem.read_snapshot(root, path.relative_to(root))
        if current != stamp:
            raise filesystem.Conflict(str(path))
        if path in payload:
            originals[path] = content

    written = {}
    try:
        for path, content in payload.items():
            written[path] = filesystem.replace(root, path.relative_to(root), expected[path], content)
        for path, stamp in expected.items():
            if filesystem.snapshot(root, path.relative_to(root)) != written.get(path, stamp):
                raise filesystem.Conflict(str(path))
    except BaseException as error:
        failures = []
        for path, stamp in reversed(written.items()):
            try:
                filesystem.replace(root, path.relative_to(root), stamp, originals[path])
            except (OSError, ValueError, filesystem.Conflict, filesystem.Unverified):
                failures.append(path)
        if failures:
            raise filesystem.Conflict(f"回滚未完成，须核对 {failures}") from error
        raise
