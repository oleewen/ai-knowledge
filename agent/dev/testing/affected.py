#!/usr/bin/env python3
"""按 Git 变更和包反向依赖选择 Affected 套件。"""
from __future__ import annotations

import argparse
from discovery import discover, read_yaml
import subprocess
import sys
from pathlib import Path

DOC_GATES = ("forbidden-file-refs", "link-reachable", "knowledge-validation")
CROSS_CUTTING_PREFIXES = (
    "bootstrap.sh",
    "agent/dev/testing/run.sh",
    "agent/dev/testing/repository/",
    "agent/dev/testing/affected.py",
    "agent/dev/testing/test-core.sh",
    "agent/dev/testing/env.sh",
    "agent/dev/testing/static-check.sh",
    "agent/dev/testing/lib/",
    "agent/modules/core/foundation/",
    "agent/skills/agent-install/scripts/",
)
INTEGRATION_MARKERS = (
    "agent/dev/integration/",
    "bootstrap.sh",
    "agent/skills/agent-install/",
    "agent/skills/kb-install/",
    "manifest.yaml",
    "/contracts/",
)
def git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(root), *args],
        check=False,
        capture_output=True,
        text=True,
    )


def changed_files(root: Path, base: str) -> list[str] | None:
    probe = git(root, "rev-parse", "--is-inside-work-tree")
    if probe.returncode != 0 or probe.stdout.strip() != "true":
        return None
    names: set[str] = set()
    diff = git(root, "diff", "--name-only", "-z", "--no-renames", base, "--")
    if diff.returncode != 0:
        return None
    names.update(filter(None, diff.stdout.split("\0")))
    extra = git(root, "ls-files", "--others", "--exclude-standard", "-z")
    if extra.returncode:
        return None
    names.update(filter(None, extra.stdout.split("\0")))
    return sorted(names)


def load_packages(root: Path) -> tuple[dict[str, dict], dict[str, str]]:
    packages: dict[str, dict] = {}
    path_to_name: dict[str, str] = {}
    agent = root / "agent"
    for manifest in sorted(agent.rglob("manifest.yaml")):
        parts = manifest.relative_to(agent).parts
        if parts[0] not in ("modules", "skills") or {"tests", "evals"} & set(parts):
            continue
        data = read_yaml(manifest)
        if not isinstance(data, dict) or data.get("kind") != parts[0][:-1]:
            raise ValueError(f"{manifest}: invalid package kind")
        name = data.get("name")
        deps = data.get("dependencies", {})
        if not isinstance(name, str) or not name.strip() or name in packages:
            raise ValueError(f"{manifest}: invalid or duplicate name {name!r}")
        if not isinstance(deps, dict) or not all(isinstance(k, str) for k in deps):
            raise ValueError(f"{manifest}: invalid dependencies")
        rel = manifest.parent.relative_to(root).as_posix()
        packages[name] = dict(kind=data["kind"], path=rel, deps=list(deps))
        path_to_name[rel] = name
    for info in packages.values():
        missing = set(info["deps"]) - packages.keys()
        if missing:
            raise ValueError(f"{info['path']}/manifest.yaml: missing dependencies {sorted(missing)}")
    return packages, path_to_name


def reverse_deps(packages: dict[str, dict]) -> dict[str, set[str]]:
    rev: dict[str, set[str]] = {name: set() for name in packages}
    for name, info in packages.items():
        for dep in info["deps"]:
            rev.setdefault(dep, set()).add(name)
    return rev


def package_for_path(path: str, path_to_name: dict[str, str]) -> str | None:
    current = path
    while current and current != ".":
        if current in path_to_name:
            return path_to_name[current]
        parent = str(Path(current).parent)
        if parent == current:
            break
        current = parent if parent != "." else ""
    return None


def expand_consumers(seeds: set[str], rev: dict[str, set[str]]) -> set[str]:
    seen = set(seeds)
    stack = list(seeds)
    while stack:
        current = stack.pop()
        for consumer in rev.get(current, ()):
            if consumer not in seen:
                seen.add(consumer)
                stack.append(consumer)
    return seen


def is_doc_path(path: str) -> bool:
    if path.startswith(("company/", "solution/", "system/", "application/")):
        return True
    if "/" not in path and path.endswith((".md", ".MD")):
        return True
    return path in {"README.md", "AGENTS.md", "INDEX-GUIDE.md", "quick-start.md", "TODO-LIST.md"}


def is_cross_cutting(path: str) -> bool:
    return any(path == prefix or path.startswith(prefix) for prefix in CROSS_CUTTING_PREFIXES)


def needs_integration(path: str) -> bool:
    return any(marker in path or path == marker.rstrip("/") for marker in INTEGRATION_MARKERS)


def select(root: Path, base: str, repository: list[str]) -> dict[str, str]:
    packages, path_to_name = load_packages(root)
    files = changed_files(root, base)
    if files is None:
        return {"mode": "full", "reason": "not-git", "suites": "", "integration": "1"}
    if not files:
        return {"mode": "full", "reason": "clean", "suites": "", "integration": "1"}
    if any(is_cross_cutting(path) for path in files):
        return {"mode": "full", "reason": "cross-cutting", "suites": "", "integration": "1"}

    rev = reverse_deps(packages)
    suites: set[str] = set()
    seeds: set[str] = set()
    integration = False
    saw_doc = False

    for path in files:
        if needs_integration(path):
            integration = True
        if is_doc_path(path):
            saw_doc = True
            continue
        mapped = False
        if path.startswith("agent/dev/testing/"):
            parts = path.split("/")
            if len(parts) >= 4 and parts[3] in repository:
                suites.add(parts[3])
                mapped = True
        pkg = package_for_path(path, path_to_name)
        if pkg:
            seeds.add(pkg)
            mapped = True
        if not mapped:
            return {"mode": "full", "reason": "unmapped", "suites": "", "integration": "1"}

    impacted = expand_consumers(seeds, rev)
    for identity, suite in discover(root).items():
        kind, name, _ = identity.split(":", 2)
        if (name in impacted and packages[name]["kind"] == kind
                and "suites.yaml[" in suite["source"] and "explicit" not in suite.get("tags", [])):
            suites.add(identity)

    for name in impacted:
        info = packages.get(name)
        if not info:
            continue
        if info["path"].startswith(("agent/skills/agent-install", "agent/skills/kb-install")):
            integration = True

    if saw_doc:
        suites.update(DOC_GATES)
    if not suites:
        return {"mode": "full", "reason": "unmapped", "suites": "", "integration": "1"}
    return {
        "mode": "affected",
        "reason": "mapped",
        "suites": " ".join(sorted(suites)),
        "integration": "1" if integration else "0",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--base", default="HEAD")
    parser.add_argument("--repository", nargs="*", default=[])
    args = parser.parse_args()
    result = select(args.root.resolve(), args.base, args.repository)
    for key in ("mode", "reason", "suites", "integration"):
        print(f"{key}={result[key]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
