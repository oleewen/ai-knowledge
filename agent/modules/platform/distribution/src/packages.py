"""按 manifest.yaml 解析安装顺序，并精确选定每个包的一个版本。

版本按年、月、日、正整数流水号比较，不按字符串排序。依赖区间左闭右开。
有效 manifest.lock 优先复用；否则从高版本向低版本搜索满足全图的组合。
种类只接受 module 或 skill。同一名称与版本重复时在装载阶段拒绝。
这两类错误是 ValueError，文本不是依赖链。
无解时抛出 PackageResolveError，chain 为用 `/` 连接的包名。本函数不写预览树。
"""
from __future__ import annotations

import hashlib
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import yaml


_PACKAGE_KINDS = frozenset({"module", "skill"})


class PackageResolveError(Exception):
    """解析失败。chain 与异常文本同为 `A/B` 或 `A/B/A` 这种包名链。"""

    def __init__(self, chain: str):
        super().__init__(chain)
        self.chain = chain


@dataclass(frozen=True)
class _Package:
    kind: str
    name: str
    version: tuple[int, int, int, int]
    dependencies: dict[str, str]
    digest: str


def resolve_packages(requests, manifests) -> list[str]:
    """返回依赖在前的包名安装顺序。

    requests 为根包名序列，或含 roots / lock / preview_root 的映射。
    manifests 为清单映射序列，或含 manifest.yaml 的目录。
    preview_root 只作预览根标记，冲突和成功都不写入该目录或清单树。
    """
    return [item["name"] for item in _resolved_packages(requests, manifests)]


def _resolved_packages(requests, manifests) -> list[dict]:
    """与 resolve_packages 同一次选择，附带 kind、version、digest。"""
    roots, assignment = _resolve_assignment(requests, manifests)
    order = _install_order(assignment, roots)
    return [_selected_record(assignment[name]) for name in order]


def _selected_record(package: _Package) -> dict:
    version = ".".join(str(part) for part in package.version)
    return {
        "kind": package.kind,
        "name": package.name,
        "version": version,
        "digest": package.digest,
    }


def _resolve_assignment(requests, manifests):
    file_lock = None
    if isinstance(manifests, (str, Path)):
        root = Path(manifests)
        items = _load_tree(root)
        file_lock = _load_lock(root / "manifest.lock")
    else:
        items = list(manifests)
    roots, root_constraints, lock = _parse_requests(requests, file_lock)
    catalog = _catalog(items)
    if lock:
        locked = _reuse_lock(roots, root_constraints, lock, catalog)
        if locked is not None:
            return roots, locked
    return roots, _solve(roots, root_constraints, catalog)


def _parse_version(value) -> tuple[int, int, int, int]:
    text = str(value).strip().strip('"').strip("'")
    parts = text.split(".")
    if len(parts) != 4:
        raise ValueError(f"版本须为年.月.日.流水号: {value}")
    try:
        numbers = tuple(int(part) for part in parts)
    except ValueError as exc:
        raise ValueError(f"版本须为年.月.日.流水号: {value}") from exc
    if any(number < 1 for number in numbers):
        raise ValueError(f"版本各段须为正整数: {value}")
    return numbers  # type: ignore[return-value]


def _matches(version: tuple[int, int, int, int], constraint: str) -> bool:
    text = str(constraint).strip()
    if text in {"", "*"}:
        return True
    for part in text.split(","):
        item = part.strip()
        if not item:
            continue
        if item.startswith(">="):
            if version < _parse_version(item[2:]):
                return False
        elif item.startswith("<="):
            if version > _parse_version(item[2:]):
                return False
        elif item.startswith(">"):
            if version <= _parse_version(item[1:]):
                return False
        elif item.startswith("<"):
            if version >= _parse_version(item[1:]):
                return False
        elif item.startswith("=="):
            if version != _parse_version(item[2:]):
                return False
        elif item.startswith("="):
            if version != _parse_version(item[1:]):
                return False
        elif version != _parse_version(item):
            return False
    return True


def _satisfies(package: _Package, constraints: list[str]) -> bool:
    return all(_matches(package.version, constraint) for constraint in constraints)


def _load_tree(root: Path) -> list[dict]:
    items = []
    for path in sorted(root.rglob("manifest.yaml")):
        if not path.is_file():
            continue
        raw = path.read_bytes()
        data = yaml.safe_load(raw.decode("utf-8")) or {}
        item = dict(data)
        item["digest"] = hashlib.sha256(raw).hexdigest()
        items.append(item)
    return items


def _load_lock(path: Path):
    if not path.is_file():
        return None
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if isinstance(data, list):
        return data
    packages = data.get("packages")
    return packages if isinstance(packages, list) else None


def _parse_requests(requests, file_lock):
    lock = file_lock
    items = requests
    if isinstance(requests, dict):
        # preview_root 是调用方的预览目录。解析阶段不打开它来写。
        _ = requests.get("preview_root")
        if "lock" in requests:
            lock = requests.get("lock")
        items = requests.get("roots") or []
    elif isinstance(requests, (str, Path)):
        items = [str(requests)]
    roots: list[str] = []
    constraints: list[tuple[str, str]] = []
    for item in items:
        if isinstance(item, str):
            roots.append(item)
            continue
        name = str(item["name"])
        roots.append(name)
        constraint = item.get("constraint")
        if constraint:
            constraints.append((name, str(constraint)))
    return _unique(roots), constraints, lock


def _unique(names: list[str]) -> list[str]:
    result: list[str] = []
    for name in names:
        if name not in result:
            result.append(name)
    return result


def _catalog(items: list[dict]) -> dict[str, list[_Package]]:
    catalog: dict[str, list[_Package]] = defaultdict(list)
    seen: set[tuple[str, tuple[int, int, int, int]]] = set()
    for item in items:
        kind = str(item.get("kind") or "").strip()
        if kind not in _PACKAGE_KINDS:
            raise ValueError(f"非法种类: {kind}")
        name = str(item["name"])
        version = _parse_version(item["version"])
        identity = (name, version)
        if identity in seen:
            text = ".".join(str(part) for part in version)
            raise ValueError(f"重复身份: {name} {text}")
        seen.add(identity)
        dependencies = item.get("dependencies") or {}
        catalog[name].append(
            _Package(
                kind=kind,
                name=name,
                version=version,
                dependencies={str(dep): str(constraint) for dep, constraint in dependencies.items()},
                digest=str(item.get("digest") or ""),
            )
        )
    for versions in catalog.values():
        versions.sort(key=lambda package: package.version, reverse=True)
    return catalog


def _install_order(assignment: dict[str, _Package], roots: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []

    def walk(name: str, stack: list[str]) -> None:
        if name in seen:
            return
        if name in stack:
            start = stack.index(name)
            raise PackageResolveError("/".join(stack[start:] + [name]))
        stack.append(name)
        for dep in sorted(assignment[name].dependencies):
            walk(dep, stack)
        stack.pop()
        seen.add(name)
        ordered.append(name)

    for root in roots:
        walk(root, [])
    return ordered


def _reuse_lock(roots, root_constraints, lock, catalog) -> dict[str, _Package] | None:
    if not isinstance(lock, list):
        return None
    selected: dict[str, dict] = {}
    for entry in lock:
        if not isinstance(entry, dict) or "name" not in entry or "version" not in entry:
            return None
        name = str(entry["name"])
        if name in selected:
            return None
        selected[name] = entry
    assignment: dict[str, _Package] = {}

    def take(name: str, stack: list[str]) -> bool:
        if name in assignment:
            return name not in stack
        entry = selected.get(name)
        if entry is None or name in stack:
            return False
        try:
            version = _parse_version(entry["version"])
        except ValueError:
            return False
        package = next((item for item in catalog.get(name, []) if item.version == version), None)
        if package is None:
            return False
        kind = entry.get("kind")
        if kind and package.kind and str(kind) != package.kind:
            return False
        digest = str(entry.get("digest") or "").strip().lower()
        if not digest or digest != package.digest.lower():
            return False
        assignment[name] = package
        stack.append(name)
        for dep in package.dependencies:
            if not take(dep, stack):
                return False
        stack.pop()
        return True

    for root in roots:
        if not take(root, []):
            return None
    constraints: dict[str, list[str]] = defaultdict(list)
    for name, constraint in root_constraints:
        constraints[name].append(constraint)
    for package in assignment.values():
        for dep, constraint in package.dependencies.items():
            if dep not in assignment:
                return None
            constraints[dep].append(constraint)
    for name, package in assignment.items():
        if not _satisfies(package, constraints.get(name, [])):
            return None
    try:
        _install_order(assignment, roots)
    except PackageResolveError:
        return None
    return assignment


def _solve(roots: list[str], root_constraints: list[tuple[str, str]], catalog) -> dict[str, _Package]:
    if not roots:
        return {}
    assignment: dict[str, _Package] = {}
    constraints: dict[str, list[str]] = defaultdict(list)
    for name, constraint in root_constraints:
        constraints[name].append(constraint)
    constraint_log: list[str] = []
    failures: list[tuple[str, str]] = []

    def checkpoint():
        return len(constraint_log), tuple(assignment)

    def rollback(mark) -> None:
        log_len, assigned = mark
        while len(constraint_log) > log_len:
            dep = constraint_log.pop()
            constraints[dep].pop()
        for name in list(assignment):
            if name not in assigned:
                del assignment[name]

    def solve(frame: list[str]) -> bool:
        for index in range(len(frame) - 1, -1, -1):
            name = frame[index]
            package = assignment.get(name)
            if package is None:
                continue
            # 环检测只用到达当前包的祖先。已选中的兄弟依赖不是这条路径上的环。
            ancestors = frame[: index + 1]
            for dep in sorted(package.dependencies):
                if dep not in assignment:
                    return choose(dep, ancestors)
        for name in roots:
            if name not in assignment:
                return choose(name, [])
        return True

    def choose(name: str, ancestors: list[str]) -> bool:
        if name in ancestors:
            start = ancestors.index(name)
            failures.append(("cycle", "/".join(ancestors[start:] + [name])))
            return False
        frame = ancestors + [name]
        viable = [item for item in catalog.get(name, []) if _satisfies(item, constraints[name])]
        if not viable:
            failures.append(("conflict", "/".join(frame)))
            return False
        for package in viable:
            mark = checkpoint()
            assignment[name] = package
            blocked = False
            for dep in sorted(package.dependencies):
                constraints[dep].append(package.dependencies[dep])
                constraint_log.append(dep)
                if dep in frame:
                    start = frame.index(dep)
                    failures.append(("cycle", "/".join(frame[start:] + [dep])))
                    blocked = True
                    break
                if dep not in assignment:
                    continue
                if _satisfies(assignment[dep], constraints[dep]):
                    continue
                failures.append(("conflict", "/".join(frame + [dep])))
                blocked = True
                break
            if not blocked:
                for dep in sorted(package.dependencies):
                    if dep not in assignment and not choose(dep, frame):
                        blocked = True
                        break
            if not blocked and solve(frame):
                return True
            rollback(mark)
        return False

    if solve([]):
        return assignment
    cycles = [chain for kind, chain in failures if kind == "cycle"]
    if cycles:
        raise PackageResolveError(cycles[0])
    conflicts = [chain for kind, chain in failures if kind == "conflict"]
    if conflicts:
        raise PackageResolveError(conflicts[0])
    raise PackageResolveError("/".join(roots))
