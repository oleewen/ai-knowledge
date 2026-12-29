"""版本、清单及已选版本闭包的只读契约。求解与安装由分发方负责。"""
from datetime import date
from graphlib import CycleError, TopologicalSorter
import operator
from pathlib import Path, PurePosixPath
import re

import yaml

__all__ = [
    "identity", "version", "matches", "validate", "load", "closure",
    "release", "contract", "interval", "satisfies", "require_schema",
    "validate_v2", "load_v2", "parse_manifest", "dependency_groups",
]

_OPS = {"": operator.eq, "=": operator.eq, "==": operator.eq, ">": operator.gt,
        ">=": operator.ge, "<": operator.lt, "<=": operator.le}


def identity(kind, name):
    if kind not in ("module", "skill") or not isinstance(name, str):
        raise ValueError(f"invalid identity: {kind}, {name}")
    if kind == "skill" and "/" in name:
        raise ValueError(f"invalid skill: {name}")
    if not all(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", part) for part in name.split("/")):
        raise ValueError(f"invalid package: {name}")
    return kind, name


def version(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}\.[0-9]{2}\.[0-9]{2}\.[1-9][0-9]*", value):
        raise ValueError(f"invalid version: {value}")
    year, month, day, serial = map(int, value.split("."))
    return date(year, month, day), serial


def _conditions(spec):
    if spec == "*":
        return []
    if not isinstance(spec, str):
        raise ValueError(f"invalid range: {spec}")
    result = []
    for clause in spec.split(","):
        match = re.fullmatch(r"(>=|<=|==|>|<|=)?\s*(.+)", clause.strip())
        if not match:
            raise ValueError(f"invalid range: {spec}")
        result.append((_OPS[match[1] or ""], version(match[2])))
    return result


def matches(value, spec):
    actual = version(value)
    return all(compare(actual, bound) for compare, bound in _conditions(spec))


def _mapping(value, field):
    if not isinstance(value, dict) or not all(isinstance(k, str) and k.strip() for k in value):
        raise ValueError(f"invalid mapping: {field}")
    return value


def _resource(path, root):
    if (not isinstance(path, str) or not path or "\\" in path or ":" in path
            or path.startswith("/") or any(x in ("", ".", "..") for x in path.rstrip("/").split("/"))):
        raise ValueError(f"invalid resource: {path}")
    rel = PurePosixPath(path)
    if root is not None:
        target = root / rel
        if not target.exists() or target.resolve() != target:
            raise ValueError(f"missing or redirected resource: {path}")
    return rel


def validate(data, root=None):
    """校验版本 1 清单。提供包根时，额外验证运行资源在包内且存在。"""
    _mapping(data, "manifest")
    if type(data.get("schema_version")) is not int or data["schema_version"] != 1:
        raise ValueError("unsupported schema_version")
    key = identity(data.get("kind"), data.get("name"))
    version(data.get("version"))
    if "contract_version" in data and not re.fullmatch(r"[1-9][0-9]*\.[0-9]+", str(data["contract_version"])):
        raise ValueError("invalid contract_version")
    groups = [data.get("dependencies", {}), data.get("dev_dependencies", {})]
    groups.extend(_mapping(data.get("capabilities", {}), "capabilities").values())
    for deps in groups:
        for name, spec in _mapping(deps, "dependencies").items():
            identity("module", name)
            _conditions(spec)
    _resources(data, root, directories=False)
    return key


def _resources(data, root, *, directories):
    dist = _mapping(data.get("distribution"), "distribution")
    paths = dist.get("include")
    if not isinstance(paths, list) or not paths or not isinstance(dist.get("dev", []), list):
        raise ValueError("invalid distribution")
    root = Path(root).resolve() if root is not None else None
    included = [_resource(p, root) for p in paths]
    dev = [_resource(p, None) for p in dist.get("dev", [])]
    for p in included:
        if any(p.is_relative_to(x) or x.is_relative_to(p) for x in dev):
            raise ValueError(f"development resource: {p}")
        resources = [p]
        if root and (root / p).is_dir():
            resources.extend(child.relative_to(root) for child in (root / p).rglob("*"))
        for resource in resources:
            if set(resource.parts) & {"dev", "tests", "evals", "__pycache__", ".env", "evidence"}:
                raise ValueError(f"development resource: {resource}")
            if root and (root / resource).is_symlink():
                raise ValueError(f"redirected resource: {resource}")
    exports = _mapping(data.get("exports"), "exports")
    if not exports:
        raise ValueError("empty exports")
    for value in exports.values():
        rel = _resource(value, root)
        if not any(rel.is_relative_to(p) for p in included) or (root and not directories and not (root / rel).is_file()):
            raise ValueError(f"unpublished export: {value}")


def load(root):
    return _load(root, validate)


def _load(root, validator):
    root = Path(root)
    path = root / "manifest.yaml"
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"missing manifest: {path}")
    data = parse_manifest(path.read_text(encoding="utf-8"))
    validator(data, root)
    return data


def closure(manifests, roots=None, *, enabled=None):
    """静态检查默认覆盖全部包。指定 roots 时仅遍历选择的安装闭包。"""
    catalog = {}
    for item in manifests:
        key = validate(item)
        if key in catalog:
            raise ValueError(f"duplicate identity: {key}")
        catalog[key] = item
    if enabled is None:
        enabled = {}
    if not isinstance(enabled, dict) or any(
            not isinstance(v, (list, tuple, set)) for v in enabled.values()):
        raise ValueError("invalid capabilities")
    graph = {}
    pending = sorted(catalog if roots is None else roots)
    while pending:
        key = pending.pop()
        if key in graph:
            continue
        if key not in catalog:
            raise ValueError(f"missing package: {key}")
        item = catalog[key]
        graph[key] = set()
        groups = [item.get("dependencies", {})]
        for feature in enabled.get(key, ()):
            if feature not in item.get("capabilities", {}):
                raise ValueError(f"missing capability: {key} {feature}")
            groups.append(item["capabilities"][feature])
        for deps in groups:
            for name, spec in sorted(deps.items()):
                dep = ("module", name)
                if dep not in catalog:
                    raise ValueError(f"missing dependency: {key} -> {dep}")
                if not matches(catalog[dep]["version"], spec):
                    raise ValueError(f"version mismatch: {key} -> {dep} {spec}")
                graph[key].add(dep)
                pending.append(dep)
    if not graph or set(enabled) - graph.keys():
        raise ValueError("empty closure or unreachable capability owner")
    try:
        return list(TopologicalSorter({k: sorted(graph[k]) for k in sorted(graph)}).static_order())
    except CycleError as exc:
        raise ValueError(f"cycle: {exc.args[1]}") from exc


# Schema 2 独立入口。旧调用方在整批切换前继续使用 version / matches。
def release(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}\.[0-9]{4}\.[1-9][0-9]*", value):
        raise ValueError(f"invalid release: {value}")
    year, md, serial = value.split(".")
    return date(int(year), int(md[:2]), int(md[2:])), int(serial)


def contract(value):
    number = r"(?:0|[1-9][0-9]*)"
    if not isinstance(value, str) or not re.fullmatch(rf"{number}\.{number}\.{number}", value):
        raise ValueError(f"invalid contract: {value}")
    return tuple(map(int, value.split(".")))


def interval(spec):
    if isinstance(spec, str) and spec.startswith("[") and spec.endswith(")") and spec.count(",") == 1:
        low, high = map(contract, spec[1:-1].replace(", ", ",").split(","))
        if low < high:
            return low, high
    raise ValueError(f"invalid interval: {spec}")


def satisfies(value, spec):
    low, high = interval(spec)
    return low <= contract(value) < high


def require_schema(kind, data):
    """只判别顶层文件代际。锁与环境的内容由各自读取者验证。"""
    supported = {"manifest": {2}, "lock": {2}, "environment": {2}}
    schema = _mapping(data, kind).get("schema")
    if type(schema) is not int or schema not in supported.get(kind, ()):
        raise ValueError(f"unsupported {kind} schema: {schema}")


def dependency_groups(data):
    """依次给出运行、研发、各能力的依赖表。"""
    yield "dependencies", _mapping(data.get("dependencies", {}), "dependencies")
    yield "dev_dependencies", _mapping(data.get("dev_dependencies", {}), "dev_dependencies")
    for feature, deps in _mapping(data.get("capabilities", {}), "capabilities").items():
        yield "capabilities." + feature, _mapping(deps, feature)


def validate_v2(data, root=None):
    require_schema("manifest", data)
    if {"schema_version", "contract_version", "optional_dependencies"} & data.keys():
        raise ValueError("legacy manifest fields")
    key = identity(data.get("kind"), data.get("name"))
    release(data.get("version"))
    contract(data.get("contract"))
    for _, deps in dependency_groups(data):
        for name, spec in deps.items():
            identity("module", name)
            interval(spec)
    _resources(data, root, directories=True)
    return key


class _ManifestLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        mapping = super().construct_mapping(node, deep=deep)
        if len(mapping) != len(node.value):
            raise ValueError("duplicate manifest key")
        return mapping


def parse_manifest(text):
    """两代清单共用的 YAML 读取入口，结构校验由各代调用者负责。"""
    return yaml.load(text, Loader=_ManifestLoader)


def load_v2(root):
    return _load(root, validate_v2)
