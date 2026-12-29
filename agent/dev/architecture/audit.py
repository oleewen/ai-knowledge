"""按 core/development 的依赖契约审计包图。

规则正文见 modules/core/development/contracts/dependencies.md。
本函数只读 root，返回全部违规，不按迁移基线删减。
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

import yaml


_KINDS = frozenset({"module", "skill"})
_DEV_HEADS = frozenset({"tests", "evals", "dev"})
_REF = re.compile(
    r"(?<![A-Za-z0-9_./-])((?:modules|skills|dev|scripts)/(?:[A-Za-z0-9_+-]+(?:\.[A-Za-z0-9_+-]+)*)(?:/(?:[A-Za-z0-9_+-]+(?:\.[A-Za-z0-9_+-]+)*))*)"
)
_MAX_BYTES = 1_000_000
_UNSUPPORTED = ("dynamic_paths", "dotted_imports", "outside_packages",
                "nested_packages", "dependency_versions", "file_symlinks")


@dataclass
class _Package:
    kind: str
    name: str
    directory: Path
    manifest: str
    root_rel: str
    dependencies: dict[str, str]
    capability_dependencies: set[str]
    exports: set[str]
    include: list[str]
    dev: list[str]
    derived: list[dict]


def blind_spots():
    return {"unsupported": list(_UNSUPPORTED), "skipped": {}}


def audit_graph(root, *, extra_rules=(), skipped=None) -> list[dict]:
    """返回架构违规。每条含 rule、source、target，路径相对 root。"""
    root_path = Path(root)
    skipped = {} if skipped is None else skipped
    packages = _load_packages(root_path, skipped)
    refs = _references(root_path, packages, skipped)
    findings = []
    for rule in ARCH_RULES + tuple(extra_rules):
        findings.extend(rule(root_path, packages, refs))
    return _finish(findings)


ARCH_RULES = (
    lambda root_path, packages, refs: _rule_module_depends_on_skill(packages, refs),
    lambda root_path, packages, refs: _rule_skill_private_import(packages, refs),
    lambda root_path, packages, refs: _rule_runtime_depends_on_dev(refs),
    lambda root_path, packages, refs: _rule_dependency_cycle(packages),
    lambda root_path, packages, refs: _rule_unexported_import(packages, refs),
    lambda root_path, packages, refs: _rule_missing_dependency(packages, refs),
    lambda root_path, packages, refs: _rule_live_legacy_path(root_path, refs),
    lambda root_path, packages, refs: _rule_derived_drift(packages),
    lambda root_path, packages, refs: _rule_undeclared_dev_resource(packages),
    lambda root_path, packages, refs: _rule_duplicate_identity(packages),
)


def _load_packages(root: Path, skipped) -> list[_Package]:
    packages: list[_Package] = []
    if not root.is_dir():
        return packages
    for manifest in sorted(root.rglob("manifest.yaml")):
        manifest_rel = manifest.relative_to(root).as_posix()
        if manifest.is_symlink():
            skipped[manifest_rel] = "file_symlink"
            continue
        if not manifest.is_file():
            skipped[manifest_rel] = "invalid_or_unsupported_manifest"
            continue
        try:
            data = yaml.safe_load(manifest.read_text(encoding="utf-8")) or {}
        except (OSError, UnicodeDecodeError, yaml.YAMLError):
            skipped[manifest_rel] = "invalid_or_unsupported_manifest"
            continue
        if not isinstance(data, dict):
            skipped[manifest_rel] = "invalid_or_unsupported_manifest"
            continue
        kind = str(data.get("kind") or "")
        name = str(data.get("name") or "")
        if kind not in _KINDS or not name:
            skipped[manifest_rel] = "invalid_or_unsupported_manifest"
            continue
        distribution = data.get("distribution") or {}
        if not isinstance(distribution, dict):
            distribution = {}
        dependencies = data.get("dependencies") or {}
        if not isinstance(dependencies, dict):
            dependencies = {}
        capabilities = data.get("capabilities", {})
        if not isinstance(capabilities, dict) or not all(isinstance(group, dict) for group in capabilities.values()):
            skipped[manifest_rel] = "invalid_or_unsupported_capabilities"
            capabilities = {}
        exports = data.get("exports") or {}
        derived = data.get("derived") or []
        if not isinstance(derived, list):
            derived = []
        root_rel = manifest.parent.relative_to(root).as_posix()
        if root_rel == ".":
            root_rel = ""
        packages.append(
            _Package(
                kind=kind,
                name=name,
                directory=manifest.parent,
                manifest=manifest_rel,
                root_rel=root_rel,
                dependencies={str(key): str(value) for key, value in dependencies.items()},
                capability_dependencies={str(name) for group in capabilities.values()
                                         for name in group},
                exports=_export_paths(exports),
                include=_str_list(distribution.get("include")),
                dev=_str_list(distribution.get("dev")),
                derived=[item for item in derived if isinstance(item, dict)],
            )
        )
    return packages


def _references(root: Path, packages: list[_Package], skipped) -> list[tuple[str, str, int]]:
    directories = [package.directory for package in packages]
    found: list[tuple[str, str, int]] = []
    for index, package in enumerate(packages):
        for path in package.directory.rglob("*"):
            if _inside_other_package(path, package.directory, directories):
                continue
            relative = path.relative_to(root).as_posix()
            if path.is_symlink():
                skipped[relative] = "directory_symlink" if path.is_dir() else "file_symlink"
                continue
            if not path.is_file() or path.name == "manifest.yaml":
                continue
            text = _read_text(path)
            if text is None:
                skipped[relative] = "unreadable_non_utf8_or_over_1MB"
                continue
            if _contract_markdown(relative):
                skipped[relative] = "contract_examples"
                continue
            for match in _REF.finditer(text):
                found.append((relative, match.group(1), index))
    return found


def _rule_module_depends_on_skill(packages: list[_Package], refs: list[tuple[str, str, int]]) -> list[dict]:
    findings = []
    for package in packages:
        if package.kind != "module":
            continue
        for dependency in package.dependencies:
            for skill in packages:
                if skill.kind == "skill" and skill.name == dependency:
                    findings.append(_hit("ARCH-01", package.manifest, skill.manifest))
    for file_rel, token, index in refs:
        if packages[index].kind == "module" and token.startswith("skills/"):
            findings.append(_hit("ARCH-01", file_rel, token))
    return findings


def _rule_skill_private_import(packages: list[_Package], refs: list[tuple[str, str, int]]) -> list[dict]:
    findings = []
    for file_rel, token, index in refs:
        package = packages[index]
        if package.kind != "skill":
            continue
        matches, internal = _resolve(token, packages)
        if not internal:
            continue
        for match in matches:
            other = packages[match]
            if other.kind != "skill" or other.directory == package.directory:
                continue
            if internal not in other.exports:
                findings.append(_hit("ARCH-02", file_rel, token))
    return findings


def _rule_runtime_depends_on_dev(refs: list[tuple[str, str, int]]) -> list[dict]:
    return [_hit("ARCH-03", file_rel, token) for file_rel, token, _index in refs if token.startswith("dev/")]


def _rule_dependency_cycle(packages: list[_Package]) -> list[dict]:
    by_kind_name: dict[tuple[str, str], list[_Package]] = {}
    for package in packages:
        by_kind_name.setdefault((package.kind, package.name), []).append(package)
    edges: dict[tuple[str, str, str], set[tuple[str, str, str]]] = {}
    for package in packages:
        source = _identity(package)
        edges.setdefault(source, set())
        for dependency in package.dependencies:
            for other in by_kind_name.get((package.kind, dependency), []):
                if other.manifest == package.manifest:
                    continue
                edges[source].add(_identity(other))
    findings = []
    for source, dependencies in edges.items():
        for target in dependencies:
            if _reachable(edges, target, source):
                findings.append(_hit("ARCH-04", source[2], target[2]))
    return findings


def _rule_unexported_import(packages: list[_Package], refs: list[tuple[str, str, int]]) -> list[dict]:
    findings = []
    for file_rel, token, index in refs:
        package = packages[index]
        matches, internal = _resolve(token, packages)
        if not internal:
            continue
        for match in matches:
            other = packages[match]
            if other.directory == package.directory:
                continue
            if package.kind == "skill" and other.kind == "skill":
                continue
            if package.kind == "module" and other.kind == "skill":
                continue
            if internal not in other.exports:
                findings.append(_hit("ARCH-05", file_rel, token))
    return findings


def _rule_missing_dependency(packages: list[_Package], refs: list[tuple[str, str, int]]) -> list[dict]:
    findings = []
    for file_rel, token, index in refs:
        package = packages[index]
        matches, _internal = _resolve(token, packages)
        for match in matches:
            other = packages[match]
            if other.directory == package.directory:
                continue
            if package.kind == "module" and other.kind == "skill":
                continue
            if other.name not in package.dependencies:
                findings.append(_hit("ARCH-06", file_rel, other.manifest))
    return findings


def _rule_live_legacy_path(root: Path, refs: list[tuple[str, str, int]]) -> list[dict]:
    listed = _legacy_paths(root)
    if not listed:
        return []
    findings = []
    for file_rel, token, _index in refs:
        if token in listed and (root / token).exists():
            findings.append(_hit("ARCH-07", file_rel, token))
    return findings


def _rule_derived_drift(packages: list[_Package]) -> list[dict]:
    findings = []
    for package in packages:
        for item in package.derived:
            artifact = str(item.get("artifact") or "")
            source = str(item.get("source") or "")
            fingerprint = str(item.get("fingerprint") or "").strip().lower()
            source_path = package.directory / source if source else None
            if source_path is None or not source_path.is_file():
                findings.append(_hit("ARCH-08", _join(package, artifact), _join(package, source)))
                continue
            actual = hashlib.sha256(source_path.read_bytes()).hexdigest()
            if actual != fingerprint:
                findings.append(_hit("ARCH-08", _join(package, artifact), _join(package, source)))
    return findings


def _rule_undeclared_dev_resource(packages: list[_Package]) -> list[dict]:
    findings = []
    for package in packages:
        for item in package.include:
            if _is_dev_resource(item) and not _dev_declared(item, package.dev):
                findings.append(_hit("ARCH-09", package.manifest, item))
    return findings


def _rule_duplicate_identity(packages: list[_Package]) -> list[dict]:
    groups: dict[tuple[str, str], list[_Package]] = {}
    for package in packages:
        groups.setdefault((package.kind, package.name), []).append(package)
    findings = []
    for group in groups.values():
        ordered = sorted(group, key=lambda item: item.manifest)
        if len(ordered) < 2:
            continue
        first = ordered[0]
        for other in ordered[1:]:
            findings.append(_hit("ARCH-10", first.manifest, other.manifest))
    return findings


def _resolve(token: str, packages: list[_Package]) -> tuple[list[int], str]:
    if token.startswith("skills/"):
        rest = token[len("skills/") :]
        name, _slash, internal = rest.partition("/")
        matches = [index for index, package in enumerate(packages) if package.kind == "skill" and package.name == name]
        return matches, _norm_rel(internal)
    if token.startswith("modules/"):
        rest = token[len("modules/") :]
        matches = [
            index
            for index, package in enumerate(packages)
            if package.kind == "module" and (rest == package.name or rest.startswith(package.name + "/"))
        ]
        if not matches:
            return [], ""
        best = max(matches, key=lambda index: len(packages[index].name))
        internal = rest[len(packages[best].name) :].lstrip("/")
        return [best], _norm_rel(internal)
    return [], ""


def _identity(package: _Package) -> tuple[str, str, str]:
    return (package.kind, package.name, package.manifest)


def _reachable(
    edges: dict[tuple[str, str, str], set[tuple[str, str, str]]],
    start: tuple[str, str, str],
    goal: tuple[str, str, str],
) -> bool:
    seen: set[tuple[str, str, str]] = set()
    stack = [start]
    while stack:
        node = stack.pop()
        if node == goal:
            return True
        if node in seen:
            continue
        seen.add(node)
        stack.extend(edges.get(node, ()))
    return False


def _legacy_paths(root: Path) -> set[str]:
    path = root / "legacy-paths.txt"
    if not path.is_file():
        return set()
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return set()
    found = set()
    for line in lines:
        text = line.strip().replace("\\", "/")
        if not text or text.startswith("#"):
            continue
        found.add(text)
    return found


def _export_paths(raw) -> set[str]:
    if not isinstance(raw, dict):
        return set()
    return {path for path in (_norm_rel(str(value)) for value in raw.values()) if path}


def _str_list(value) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item) for item in value]


def _is_dev_resource(entry: str) -> bool:
    norm = _norm_rel(entry).rstrip("/")
    return bool(norm) and norm.split("/", 1)[0] in _DEV_HEADS


def _dev_declared(entry: str, declared: list[str]) -> bool:
    norm = _norm_rel(entry).rstrip("/")
    for item in declared:
        prefix = _norm_rel(item).rstrip("/")
        if prefix and (norm == prefix or norm.startswith(prefix + "/")):
            return True
    return False


def _contract_markdown(relative: str) -> bool:
    parent, _sep, name = relative.rpartition("/")
    if not name.endswith(".md"):
        return False
    return parent.rpartition("/")[2] == "contracts"


def _norm_rel(value: str) -> str:
    text = value.strip().replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    return text.lstrip("/")


def _join(package: _Package, relative: str) -> str:
    relative = _norm_rel(relative)
    if package.root_rel:
        return f"{package.root_rel}/{relative}" if relative else package.root_rel
    return relative


def _inside_other_package(path: Path, own: Path, directories: list[Path]) -> bool:
    for directory in directories:
        if directory == own:
            continue
        try:
            path.relative_to(directory)
        except ValueError:
            continue
        return True
    return False


def _read_text(path: Path) -> str | None:
    try:
        if path.stat().st_size > _MAX_BYTES:
            return None
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _hit(rule: str, source: str, target: str) -> dict:
    return {"rule": rule, "source": source, "target": target}


def _finish(findings: list[dict]) -> list[dict]:
    seen: set[tuple[str, str, str]] = set()
    unique: list[dict] = []
    for item in findings:
        key = (item["rule"], item["source"], item["target"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    unique.sort(key=lambda item: (item["rule"], item["source"], item["target"]))
    return unique
