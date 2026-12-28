"""Resolution: deterministic dependency solving and exact locks.

Schema 2 consumers use resolution.v2. Legacy API below consumes Catalog snapshots. Versions compare as
year.month.day.serial (never as strings); ranges are left-closed/right-open.
A valid ``manifest.lock`` is reused when it still matches the snapshot; solving
searches from the highest version downwards. Unsolvable graphs raise
``PackageResolveError`` whose ``chain`` is the conflict/cycle path. Nothing is
written to any install target.
"""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

_PACKAGE_KINDS = frozenset({"module", "skill"})


class PackageResolveError(Exception):
    """Resolution failed. ``chain`` and the message are both an `A/B` style path."""

    def __init__(self, chain: str):
        super().__init__(chain)
        self.chain = chain


@dataclass(frozen=True)
class Package:
    kind: str
    name: str
    version: tuple[int, int, int, int]
    dependencies: dict[str, str]
    digest: str


def parse_version(value) -> tuple[int, int, int, int]:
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


def matches(version: tuple[int, int, int, int], constraint: str) -> bool:
    text = str(constraint).strip()
    if text in {"", "*"}:
        return True
    for part in text.split(","):
        item = part.strip()
        if not item:
            continue
        if item.startswith(">="):
            if version < parse_version(item[2:]):
                return False
        elif item.startswith("<="):
            if version > parse_version(item[2:]):
                return False
        elif item.startswith(">"):
            if version <= parse_version(item[1:]):
                return False
        elif item.startswith("<"):
            if version >= parse_version(item[1:]):
                return False
        elif item.startswith("=="):
            if version != parse_version(item[2:]):
                return False
        elif item.startswith("="):
            if version != parse_version(item[1:]):
                return False
        elif version != parse_version(item):
            return False
    return True


def satisfies(package: Package, constraints: list[str]) -> bool:
    return all(matches(package.version, constraint) for constraint in constraints)


def load_tree(root: Path) -> list[dict]:
    """Metadata-only manifest load with raw-byte digests (Catalog owns reading)."""
    from modules.platform.distribution import catalog

    return catalog.load_manifests(root)


def load_lock(path: Path):
    if not path.is_file():
        return None
    import yaml

    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if isinstance(data, list):
        return data
    packages = data.get("packages")
    return packages if isinstance(packages, list) else None


def parse_requests(requests, file_lock):
    lock = file_lock
    items = requests
    if isinstance(requests, dict):
        # preview_root is the caller's preview directory; resolution never writes it.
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
    return unique(roots), constraints, lock


def unique(names: list[str]) -> list[str]:
    result: list[str] = []
    for name in names:
        if name not in result:
            result.append(name)
    return result


def build_catalog(items: Sequence[Mapping[str, Any]]) -> dict[str, list[Package]]:
    catalog: dict[str, list[Package]] = defaultdict(list)
    seen: set[tuple[str, tuple[int, int, int, int]]] = set()
    for item in items:
        kind = str(item.get("kind") or "").strip()
        if kind not in _PACKAGE_KINDS:
            raise ValueError(f"非法种类: {kind}")
        name = str(item["name"])
        version = parse_version(item["version"])
        identity = (name, version)
        if identity in seen:
            text = ".".join(str(part) for part in version)
            raise ValueError(f"重复身份: {name} {text}")
        seen.add(identity)
        dependencies = item.get("dependencies") or {}
        catalog[name].append(
            Package(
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


def install_order(assignment: dict[str, Package], roots: list[str]) -> list[str]:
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


def reuse_lock(roots, root_constraints, lock, catalog) -> dict[str, Package] | None:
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
    assignment: dict[str, Package] = {}

    def take(name: str, stack: list[str]) -> bool:
        if name in assignment:
            return name not in stack
        entry = selected.get(name)
        if entry is None or name in stack:
            return False
        try:
            version = parse_version(entry["version"])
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
        if not satisfies(package, constraints.get(name, [])):
            return None
    try:
        install_order(assignment, roots)
    except PackageResolveError:
        return None
    return assignment


def solve(roots: list[str], root_constraints: list[tuple[str, str]], catalog,
          pins: Mapping[str, tuple[int, int, int, int]] | None = None) -> dict[str, Package]:
    if not roots:
        return {}
    assignment: dict[str, Package] = {}
    constraints: dict[str, list[str]] = defaultdict(list)
    for name, constraint in root_constraints:
        constraints[name].append(constraint)
    pinned = dict(pins or {})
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

    def do_solve(frame: list[str]) -> bool:
        for index in range(len(frame) - 1, -1, -1):
            name = frame[index]
            package = assignment.get(name)
            if package is None:
                continue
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
        viable = [item for item in catalog.get(name, []) if satisfies(item, constraints[name])]
        if name in pinned:
            viable = [item for item in viable if item.version == pinned[name]]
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
                if satisfies(assignment[dep], constraints[dep]):
                    continue
                failures.append(("conflict", "/".join(frame + [dep])))
                blocked = True
                break
            if not blocked:
                for dep in sorted(package.dependencies):
                    if dep not in assignment and not choose(dep, frame):
                        blocked = True
                        break
            if not blocked and do_solve(frame):
                return True
            rollback(mark)
        return False

    if do_solve([]):
        return assignment
    cycles = [chain for kind, chain in failures if kind == "cycle"]
    if cycles:
        raise PackageResolveError(cycles[0])
    conflicts = [chain for kind, chain in failures if kind == "conflict"]
    if conflicts:
        raise PackageResolveError(conflicts[0])
    raise PackageResolveError("/".join(roots))


def resolve_assignment(requests, manifests, pins=None):
    file_lock = None
    if isinstance(manifests, (str, Path)):
        root = Path(manifests)
        items = load_tree(root)
        file_lock = load_lock(root / "manifest.lock")
    else:
        items = list(manifests)
    roots, root_constraints, lock = parse_requests(requests, file_lock)
    catalog = build_catalog(items)
    if lock and not pins:
        locked = reuse_lock(roots, root_constraints, lock, catalog)
        if locked is not None:
            return roots, locked
    return roots, solve(roots, root_constraints, catalog, pins)


def selected_record(package: Package) -> dict:
    version = ".".join(str(part) for part in package.version)
    return {
        "kind": package.kind,
        "name": package.name,
        "version": version,
        "digest": package.digest,
    }


def resolved_packages(requests, manifests, pins=None) -> list[dict]:
    """Same selection as ``resolve_packages`` plus kind, version and digest."""
    roots, assignment = resolve_assignment(requests, manifests, pins)
    order = install_order(assignment, roots)
    return [selected_record(assignment[name]) for name in order]


def resolve_packages(requests, manifests, pins=None) -> list[str]:
    """Return the install order with dependencies first.

    ``pins`` maps a package name to an exact version tuple that must be kept.
    """
    return [item["name"] for item in resolved_packages(requests, manifests, pins)]


def build_lock(
    requests,
    manifests,
    *,
    strategy: str = "fresh",
    environment: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build an exact lock. The fingerprint excludes paths, time and itself.

    The same inputs always produce the same lock bytes, so two runs can be
    compared by fingerprint alone.
    """
    roots, assignment = resolve_assignment(requests, manifests)
    order = install_order(assignment, roots)
    packages = []
    for name in order:
        package = assignment[name]
        packages.append({
            "kind": package.kind,
            "name": package.name,
            "version": ".".join(str(part) for part in package.version),
            "digest": package.digest,
            "dependencies": dict(sorted(package.dependencies.items())),
        })
    payload = {
        "format": "1",
        "roots": sorted(roots),
        "strategy": strategy,
        "environment": dict(sorted((environment or {}).items())),
        "packages": packages,
    }
    fingerprint = hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return {**payload, "fingerprint": fingerprint}


__all__ = [
    "Package",
    "PackageResolveError",
    "build_catalog",
    "build_lock",
    "install_order",
    "load_lock",
    "load_tree",
    "matches",
    "parse_requests",
    "parse_version",
    "resolve_assignment",
    "resolve_packages",
    "resolved_packages",
    "reuse_lock",
    "satisfies",
    "selected_record",
    "solve",
    "unique",
]
