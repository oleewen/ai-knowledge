#!/usr/bin/env python3
"""按 Git 变更和包反向依赖选择 Affected 套件。"""
from __future__ import annotations

import argparse
import hashlib
import re
import json
import os
from discovery import discover, read_regular, read_yaml
import subprocess
import sys
from pathlib import Path

# Integration fixtures consume shared knowledge contracts outside package manifests.
MODEL = {
    "ontology_generated", "ontology_paths_parity", "enterprise_capabilities_03",
    "enterprise_domains", "value_responsibility_03", "business_flows_04",
    "identity_migration_02", "model_version_01", "business_solution_knowledge",
    "cutover_04", "cutover_05", "cancellation_replay",
}


ASSIGNMENT = {
    "solution_bootstrap_04", "product_coverage_05", "product_landscape_09",
    "value_responsibility_03", "enterprise_business_12", "order_journey_13",
}
IDENTITY = {
    "identity_inheritance_05", "identity_handoff_06", "order_identity_07",
    "identity_migration_02", "enterprise_cutover_14", "order_journey_13",
    "four_layer_federation",
}
CHAPTERS = {
    "enterprise_cutover_14", "enterprise_business_12", "enterprise_data_11",
    "product_landscape_09", "application_principles_10", "platform_08",
    "order_journey_13",
}


# Public module commands exercised from the installed tree by test_module_runtime.
RUNTIME_COMMANDS = {
    "agent/modules/knowledge/ontology/cli/scripts/validate-ontology.sh",
    "agent/modules/knowledge/ontology/cli/scripts/generate.py",
    "agent/modules/knowledge/instance/cli/scripts/validate-knowledge.sh",
    "agent/modules/knowledge/instance/cli/scripts/validate_knowledge.py",
    "agent/modules/knowledge/instance/cli/scripts/knowledge-evidence.py",
    "agent/modules/knowledge/federation/relationships.py",
    "agent/modules/sdx/architecture/labels.py",
    "agent/modules/sdx/prd/src/sdx-prd/validate-prd.sh",
}


def consumers(path: str) -> set[str]:
    if path.startswith(("enterprise/", "business/", "application/", "system/")):
        return CHAPTERS | ASSIGNMENT | IDENTITY
    relative = path.removeprefix("agent/modules/knowledge/")
    if relative.startswith("ontology/query/"):
        return ASSIGNMENT | IDENTITY
    if relative.startswith(("ontology/", "instance/cli/")) or relative == "federation/relations.py":
        return MODEL | ASSIGNMENT | IDENTITY
    if relative.startswith(("instance/", "federation/")):
        return IDENTITY | ASSIGNMENT | CHAPTERS
    if relative.startswith(("indexing/", "authoring/production/")):
        return CHAPTERS
    return set()


DOC_GATES = ("link-reachable", "knowledge-validation")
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
    "agent/skills/kb-init/",
    "agent/skills/kb-link/",
    "agent/skills/kb-migrate/",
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


def git_required(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    proc = git(root, *args)
    if proc.returncode:
        detail = (proc.stderr or proc.stdout).strip().replace("\n", "; ")
        raise ValueError(f"git {' '.join(args)} 失败: {detail}")
    return proc


def verified_commit(root: Path, base: str) -> str | None:
    """Historical evidence may widen the plan, never satisfy a current obligation."""
    directory = root / ".agent-regression"
    if directory.is_symlink():
        return None
    try:
        record = json.loads(read_regular(directory / "verified.json"))
        commit, batch = record["commit"], record["round_id"]
        if not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", commit) or not re.fullmatch(r"[0-9a-f]{32}", batch):
            return None
        if (git(root, "merge-base", "--is-ancestor", base, commit).returncode
                or git(root, "merge-base", "--is-ancestor", commit, "HEAD").returncode):
            return None
        folder = directory / batch
        if folder.is_symlink() or not record["reports"]:
            return None
        for name, digest in record["reports"].items():
            if not re.fullmatch(r"full|integration|targeted-[0-9a-f]{64}", name):
                return None
            suite = folder / name
            if suite.is_symlink():
                return None
            body = read_regular(suite / "report.json")
            report = json.loads(body)
            if (hashlib.sha256(body.encode()).hexdigest() != digest
                    or report["round_id"] != batch or report["baseline"] != record["baseline"]):
                return None
        return commit
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def changed_files(root: Path, base: str | None) -> list[str] | None:
    probe = git(root, "rev-parse", "--is-inside-work-tree")
    if probe.returncode != 0 or probe.stdout.strip() != "true":
        if base is not None:
            raise ValueError(f"非 Git 工作树无法解析指定基线: {base}")
        return None
    names: set[str] = set()
    # A worktree edit can cancel a staged change in the net diff against base.
    start = "HEAD" if base is None else base
    revisions_to_check = [(start,), ("--cached",), ()]
    previous = verified_commit(root, start)
    if previous and previous != start:
        revisions_to_check.append((previous,))
    elif previous is None and base is not None:
        # A net diff hides reverted changes. Recover touched paths without trusting D.
        history = git_required(root, "log", "--format=", "--name-only", "-z", "-m",
                               "--no-renames", "--end-of-options", f"{start}..HEAD", "--")
        names.update(filter(None, history.stdout.split("\0")))
    for revisions in revisions_to_check:
        diff = git_required(root, "diff", "--name-only", "-z", "--no-renames", *revisions, "--")
        names.update(filter(None, diff.stdout.split("\0")))
    extra = git_required(root, "ls-files", "--others", "--exclude-standard", "-z")
    names.update(filter(None, extra.stdout.split("\0")))
    return sorted(names)


def load_packages(root: Path) -> tuple[dict[tuple[str, str], dict],
                                      dict[str, tuple[str, str]],
                                      dict[str, list[tuple[str, str]]]]:
    packages: dict[tuple[str, str], dict] = {}
    path_to_identity: dict[str, tuple[str, str]] = {}
    agent = root / "agent"
    for manifest in sorted(agent.rglob("manifest.yaml")):
        parts = manifest.relative_to(agent).parts
        if parts[0] not in ("modules", "skills") or {"tests", "evals"} & set(parts):
            continue
        data = read_yaml(manifest)
        if not isinstance(data, dict) or data.get("kind") != parts[0][:-1]:
            raise ValueError(f"{manifest}: invalid package kind")
        kind = data["kind"]
        name = data.get("name")
        features = data.get("capabilities", {})
        if not isinstance(features, dict):
            raise ValueError(f"{manifest}: invalid capabilities")
        deps = {}
        for group in (data.get("dependencies", {}), data.get("dev_dependencies", {}), *features.values()):
            if not isinstance(group, dict) or not all(isinstance(k, str) for k in group):
                raise ValueError(f"{manifest}: invalid dependencies")
            deps.update(group)
        identity = (kind, name)
        if not isinstance(name, str) or not name.strip() or identity in packages:
            raise ValueError(f"{manifest}: invalid or duplicate {kind} name {name!r}")
        rel = manifest.parent.relative_to(root).as_posix()
        packages[identity] = dict(kind=kind, name=name, path=rel, deps=list(deps))
        path_to_identity[rel] = identity
    by_name: dict[str, list[tuple[str, str]]] = {}
    for identity in packages:
        by_name.setdefault(identity[1], []).append(identity)
    return packages, path_to_identity, by_name


def dependency_identity(kind: str, dep: str, packages: dict[tuple[str, str], dict],
                        by_name: dict[str, list[tuple[str, str]]]) -> tuple[str, str]:
    same_kind = (kind, dep)
    if same_kind in packages:
        return same_kind
    candidates = by_name.get(dep, ())
    if len(candidates) == 1:
        return candidates[0]
    return (kind, dep)


def reverse_deps(packages: dict[tuple[str, str], dict],
                 by_name: dict[str, list[tuple[str, str]]]) -> dict[tuple[str, str], set[tuple[str, str]]]:
    rev: dict[tuple[str, str], set[tuple[str, str]]] = {identity: set() for identity in packages}
    for identity, info in packages.items():
        for dep in info["deps"]:
            target = dependency_identity(info["kind"], dep, packages, by_name)
            if target not in packages:
                raise ValueError(f"{info['path']}/manifest.yaml: missing or ambiguous dependency {dep!r}")
            rev.setdefault(target, set()).add(identity)
    return rev


def package_for_path(path: str, path_to_identity: dict[str, tuple[str, str]]) -> tuple[str, str] | None:
    current = path
    while current and current != ".":
        if current in path_to_identity:
            return path_to_identity[current]
        parent = str(Path(current).parent)
        if parent == current:
            break
        current = parent if parent != "." else ""
    return None


def expand_consumers(seeds: set[tuple[str, str]], rev: dict[tuple[str, str],
                                                       set[tuple[str, str]]]) -> set[tuple[str, str]]:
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
    if path.startswith(("enterprise/", "business/", "system/", "application/")):
        return True
    if "/" not in path and path.endswith((".md", ".MD")):
        return True
    return path in {"README.md", "AGENTS.md", "INDEX-GUIDE.md", "quick-start.md", "TODO-LIST.md"}


def is_cross_cutting(path: str) -> bool:
    return any(path == prefix or path.startswith(prefix) for prefix in CROSS_CUTTING_PREFIXES)


def needs_integration(path: str, *, local_gate: bool) -> bool:
    # Match whole path components even under a mapped documentation root.
    rooted = "/" + path
    if rooted.endswith(("/.docsconfig", "/agent/dev/testing/run.sh")):
        return True
    if local_gate:
        if "/agent/modules/sdx/" in rooted or "/agent/skills/" in rooted:
            return True
    return any(marker in path or path == marker.rstrip("/") for marker in INTEGRATION_MARKERS)


def validate_installer_contract(root, inventory):
    # B12 requires this consumer even when its declaration disappeared before base.
    if not (root / "agent/skills/sdd").is_dir():
        return
    suite = inventory.get("skill:agent-install:agent-install", {})
    directory = root / "agent/skills/agent-install/tests/cases"
    case = "33_manifest_reference_indexes.sh"
    trigger = "agent/skills/sdd/references/**"
    script = directory / case
    if (suite.get("runner") == "cases" and suite["path"] == str(directory)
            and script.is_file() and not script.is_symlink() and read_regular(script).strip()):
        for rule in suite.get("affected", []):
            if "cases" in rule and case not in rule["cases"]:
                continue
            if any(path.endswith("/**") and trigger.startswith(path[:-2])
                   for path in rule["paths"]):
                return
    raise ValueError(f"agent/skills/agent-install/tests/suites.yaml: "
                     f"affected must cover {trigger} -> {case}")


def implicit_suites(inventory, files):
    # cases runners execute the whole directory, even for a named assertion.
    selected = set()
    for identity, suite in inventory.items():
        for rule in suite.get("affected", []):
            for trigger in rule["paths"]:
                if trigger.endswith("/**"):
                    matched = any(path.startswith(trigger[:-2]) for path in files)
                else:
                    matched = trigger in files
                if matched:
                    selected.add(identity)
    return selected


def full_disagrees(inventory, repository):
    """Existing reports may widen selection. They never grant a pass."""
    source = os.environ.get("AFFECTED_FULL_REPORT")
    if not source:
        print("Full 对照未知：未提供同轮报告", file=sys.stderr)
        return False
    report = json.loads(read_regular(Path(source)))
    for key in ("round_id", "baseline"):
        expected = os.environ.get("TEST_" + key.upper())
        if not expected or report.get(key) != expected:
            print(f"Full 对照未知：{key} 不可比", file=sys.stderr)
            return False
    required = set(repository) | {"integration"} | {
        key for key, suite in inventory.items() if "explicit" not in suite.get("tags", [])
    }
    rows = report["results"]
    full = Path(source)
    sibling = full.parent.parent / "integration/report.json"
    if full.parent.name == "full" and sibling.is_file():
        # Regression publishes separate reports. Never merge across rounds or baselines.
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        try:
            from dev.testing.repository.release import _validate_standard
        finally:
            sys.path.pop(0)
        integration = json.loads(read_regular(sibling))
        for path, document in ((full, report), (sibling, integration)):
            status, errors = _validate_standard(
                document, path.parent, report["round_id"], report["baseline"])
            if status != "PASS":
                print(f"Full 对照回退：{path} {errors}", file=sys.stderr)
                return True
        if [row["identity"] for row in integration["results"]] != ["integration"]:
            print("Full 对照回退：integration 身份不符", file=sys.stderr)
            return True
        rows = rows + integration["results"]
    received = [row["identity"] for row in rows]
    failures = [row["identity"] for row in rows if row["status"] != "PASS"
                or not row.get("execution", {}).get("recorded")]
    missing = required - set(received)
    if (failures or missing or len(received) != len(set(received))
            or not report.get("complete") or not report.get("evidence_valid")):
        print(f"Full 对照回退：失败或未执行 {failures}，缺失 {sorted(missing)}", file=sys.stderr)
        return True
    return False


def project_checkout(root):
    return (root / "agent/dev/architecture").is_dir() or (root / "agent/skills/sdd").is_dir()


def select(root: Path, base: str | None, repository: list[str] | None, *,
           candidate=False, local_gate=False) -> dict[str, str]:
    packages, path_to_identity, by_name = load_packages(root)
    inventory = discover(root, strict=candidate)
    validate_installer_contract(root, inventory)
    project = candidate and project_checkout(root)
    if candidate:
        from preflight import PROJECT_CHECKS, compare, required
        if project:
            if repository is None:
                repository = list(PROJECT_CHECKS)
            compare("repository/profiles.sh", PROJECT_CHECKS, repository)
            if "skill:sdd:sdd" not in inventory:
                raise ValueError("missing skill:sdd:sdd")
        compare("discovery", [key for key, _ in required(root)], inventory.keys())
        if full_disagrees(inventory, repository or []):
            return {"mode": "full", "reason": "full-evidence", "suites": "", "integration": "1"}
    repository = repository or []
    files = changed_files(root, base)
    if files is None:
        return {"mode": "full", "reason": "not-git", "suites": "", "integration": "1"}
    if not files:
        return {"mode": "full", "reason": "clean", "suites": "", "integration": "1"}
    if candidate and any(
        path.startswith(("agent/skills/agent-install/", "agent/modules/core/",
                         "agent/modules/sdx/architecture/", "agent/dev/architecture/"))
        or path.endswith(("/manifest.yaml", "/tests/suites.yaml"))
        or "/contracts/" in path or "/distribution/" in path
        for path in files
    ):
        return {"mode": "full", "reason": "interface", "suites": "", "integration": "1"}
    if any(is_cross_cutting(path) for path in files):
        return {"mode": "full", "reason": "cross-cutting", "suites": "", "integration": "1"}

    rev = reverse_deps(packages, by_name)
    suites = implicit_suites(inventory, files)
    seeds: set[tuple[str, str]] = set()
    integration = False
    saw_doc = False
    cases: set[str] = set()

    for path in files:
        cases.update(consumers(path))
        if path in RUNTIME_COMMANDS:
            cases.add("module_runtime")
        if needs_integration(path, local_gate=local_gate):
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
        pkg = package_for_path(path, path_to_identity)
        if pkg:
            seeds.add(pkg)
            mapped = True
        if not mapped:
            return {"mode": "full", "reason": "unmapped", "suites": "", "integration": "1"}

    impacted = expand_consumers(seeds, rev)
    # Direct regression suites for reverse edges and hidden navigation.
    if MODEL <= cases:
        impacted.update({("module", "knowledge/ontology/engine"), ("module", "knowledge/instance/cli")})
    if CHAPTERS <= cases:
        impacted.add(("module", "knowledge/indexing/navigation"))
    for identity, suite in inventory.items():
        kind, name, _ = identity.split(":", 2)
        if ((kind, name) in impacted and "explicit" not in suite.get("tags", [])):
            suites.add(identity)

    for identity in impacted:
        info = packages.get(identity)
        if not info:
            continue
        if info["path"].startswith(("agent/skills/agent-install", "agent/skills/kb-init", "agent/skills/kb-link", "agent/skills/kb-migrate")):
            integration = True

    if saw_doc:
        suites.update(DOC_GATES)
    if not suites and not cases:
        return {"mode": "full", "reason": "unmapped", "suites": "", "integration": "1"}
    if project:
        suites.update(repository)
    return {
        "mode": "affected",
        "cases": " ".join(f"test_{name}.py" for name in sorted(cases)),
        "reason": "mapped",
        "suites": " ".join(sorted(suites)),
        "integration": "1" if integration else "0",
    }


def local_requirements(root, inventory, base):
    from preflight import PROJECT_CHECKS, required

    # Recompute from Git and declarations, independently of both runner outputs.
    repository = list(PROJECT_CHECKS) if project_checkout(root) else []
    selection = select(root, base, repository, candidate=True, local_gate=True)
    if selection["mode"] == "full":
        return repository + [key for key, full in required(root) if full] + ["integration"]

    names = selection["suites"].split()
    if selection["integration"] == "1":
        names.append("integration")
    elif selection.get("cases"):
        names.append("affected-consumers")
    # Resolve short names such as knowledge-validation to their package identities.
    expected = set()
    for name in names:
        if name not in repository and name not in inventory and name in DOC_GATES:
            matches = [key for key, suite in inventory.items() if suite["id"] == name]
            if len(matches) > 1:
                raise ValueError(f"{name}: ambiguous candidates {matches}")
            if matches:
                name = matches[0]
        expected.add(name)
    return sorted(expected)


def verify_local(root, folder, plan, base=None):
    from preflight import PROJECT_CHECKS, compare, verify_cases

    inventory = discover(root, strict=True)
    verify_cases(root, inventory, inventory, None, plan_only=True)
    planned = []
    for line in plan:
        if line.strip() and not line.startswith(("Affected 套件: ", "Affected 回退 ")):
            _, identity = line.split()
            planned.append(identity)
    if project_checkout(root):
        missing = set(PROJECT_CHECKS) - set(planned)
        if missing:
            raise ValueError(f"missing project checks: {sorted(missing)}")
    report = json.loads(read_regular(folder / "report.json"))
    received = []
    for row in report["results"]:
        key = row["identity"]
        if key == "integration" and key not in planned and row["status"] == "NOT_RUN":
            continue  # run.sh records excluded integration explicitly
        if (not row["execution"]["recorded"] or row["status"] != "PASS"
                or not row["verification"]["valid"]):
            raise ValueError(f"{key}: missing successful execution")
        received.append(key)
        suite = inventory.get(key, {})
        if suite and suite["runner"] == "unittest":
            mapping = Path(suite["path"]) / "support/test_ids.json"
            if mapping.exists():
                required = set(json.loads(read_regular(mapping)).values())
                details = row["details"]
                collected = details.get("collected", [])
                compare(f"{key} required", required, required.intersection(collected))
                compare(f"{key} executed", collected, [
                    timing["id"] for process in details.get("processes", [])
                    for timing in process["timings"]
                ])
        if suite.get("affected") and suite["runner"] == "cases":
            lines = read_regular(folder / row["evidence"]["artifact"]).splitlines()
            compare(f"{key} cases", [p.name for p in Path(suite["path"]).glob("*.sh")],
                    [line.removeprefix("case-passed ") for line in lines
                     if line.startswith("case-passed ")])
    if not planned:
        raise ValueError("empty local plan")
    expected = local_requirements(root, inventory, base)
    compare("local plan", expected, planned)
    compare("local received", expected, received)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--base")
    parser.add_argument("--repository", nargs="*")
    parser.add_argument("--candidate", action="store_true")
    parser.add_argument("--verify-local", type=Path, help="核对标准输入计划与本地执行目录")
    args = parser.parse_args()
    try:
        if args.verify_local:
            verify_local(args.root.resolve(), args.verify_local, sys.stdin, args.base)
            return 0
        local_gate = os.environ.get("AFFECTED_LOCAL_GATE") == "1"
        result = select(args.root.resolve(), args.base, args.repository,
                        candidate=args.candidate or local_gate, local_gate=local_gate)
    except (ValueError, OSError, KeyError, TypeError) as error:
        print(f"影响分析解析失败: {error}", file=sys.stderr)
        return 2
    for key in ("mode", "reason", "suites", "integration"):
        print(f"{key}={result[key]}")
    if result.get("cases"):
        print("cases=" + result["cases"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
