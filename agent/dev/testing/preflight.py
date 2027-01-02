"""Compare Full plan on stdin with package requirements and discovery."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import unittest

from case_runner import case_ids

from affected import changed_files, dependency_identity, load_packages
from discovery import discover, read_regular, read_yaml


# Project policy is independent of the runner's REPOSITORY_QUICK registration.
PROJECT_CHECKS = (
    "bash-guard", "shared-runtime", "test-core", "testing-tests",
    "link-reachable", "bootstrap", "evaluation-routing", "high-risk-acceptance",
)


def compare(stage, expected, actual):
    want, got = Counter(expected), Counter(actual)
    if want != got or any(n > 1 for n in got.values()):
        raise ValueError(f"{stage}: missing={list((want - got).elements())}, "
                         f"unexpected={list((got - want).elements())}, "
                         f"duplicate={[key for key, n in got.items() if n > 1]}")


def required(root):
    for tree in ("skills", "modules"):
        base = root / "agent" / tree
        for manifest in sorted(base.rglob("manifest.yaml")):
            if "tests" in manifest.relative_to(base).parts:
                continue
            tests = manifest.parent / "tests"
            if not tests.is_dir() and "tests" in read_yaml(manifest).get("distribution", {}).get("dev", []):
                raise ValueError(f"{manifest}: missing {tests}")
        for tests in sorted(base.rglob("tests")):
            if tests.parent == base or not tests.is_dir() or "tests" in tests.parent.relative_to(base).parts:
                continue
            meta = read_yaml(tests.parent / "manifest.yaml")
            source = tests / "suites.yaml"
            if source.exists():
                entries = read_yaml(source)["suites"]
            else:
                scripts = list(tests.glob("test*.sh"))
                entries = [{"id": scripts[0].stem if scripts else tests.parent.name}]
            for entry in entries:
                key = f"{tree[:-1]}:{meta['name']}:{entry['id']}"
                yield key, "explicit" not in entry.get("tags", [])


def verify_cases(root, packages, labels, logs, plan_only):
    tests = root / "agent/skills/sdd/tests"
    managed = {"skill:sdd:sdd": tests} if tests.is_dir() else {}
    for key, suite in packages.items():
        path = Path(suite["path"])
        if (path / "support/test_ids.json").exists():
            managed[key] = path
    for key, path in managed.items():
        if key not in labels or packages[key]["runner"] != "unittest" or Path(packages[key]["path"]) != path:
            raise ValueError(f"{path}: missing managed unittest {key}")
        support = path / "support"
        original = json.loads(read_regular(support / "baseline.json"))["tests"]
        mapping = json.loads(read_regular(support / "test_ids.json"))
        compare(f"{key} historical", original, mapping.keys())
        if not mapping:
            raise ValueError(f"{key}: missing historical mapping")
        compare(f"{key} mapping", set(mapping.values()), mapping.values())
        # unittest discovery imports candidate code. Planning must remain read-only.
        if plan_only:
            continue
        sys.path[:0] = [str(root), str(root / "agent")]
        loader = unittest.TestLoader()
        current = list(case_ids(loader.discover(str(path))))
        if loader.errors or not current:
            raise ValueError(f"{key} discovery: {loader.errors or 'missing cases or mapping'}")
        compare(key, set(current), current)
        compare(f"{key} mapping", mapping.values(), set(mapping.values()) & set(current))
        if logs:
            directory = logs / (labels[key].replace("/", "_") + ".log.cases")
            records = [json.loads(read_regular(file)) for file in directory.iterdir()]
            compare(f"{key} collected", current, [i for r in records for i in r["collected"]])
            compare(f"{key} executed", current, [t["id"] for r in records for t in r["timings"]])


def consumers(root, base):
    # No reusable coverage receipts here. Always cover the entire candidate.
    if base:
        try:
            paths = changed_files(root, base)
            print(f"preflight: {base}, {len(paths)} changed paths, full checks", file=sys.stderr)
        except ValueError as error:
            print(f"preflight: {error}, full checks", file=sys.stderr)
    cli = Path(__file__).resolve().parents[1] / "architecture/cli.py"
    audit = subprocess.run([sys.executable, "-B", cli, root / "agent"],
                           capture_output=True, text=True)
    if audit.returncode:
        detail = json.loads(audit.stdout)["new"] if audit.stdout else audit.stderr
        raise ValueError(f"{cli} {root / 'agent'}: {detail}")
    packages, _, names = load_packages(root)
    for (kind, _), package in packages.items():
        for dep in package["deps"]:
            if dependency_identity(kind, dep, packages, names) not in packages:
                raise ValueError(f"affected.py: {package['path']}/manifest.yaml -> {dep}: missing dependency")

    script = root / "agent/skills/agent-install/tests/cases/33_manifest_reference_indexes.sh"
    if not script.is_file():
        raise ValueError(f"missing install consumer: {script}")
    sys.path.insert(0, str(root))
    from agent.modules.core.development.packaging import closure, load
    closure([load(root / package["path"]) for package in packages.values()])
    native = "distribution.test_native.NativeStages.test_coordinator_links_resolve_in_runtime"
    for command, cwd in (
        ([sys.executable, "-B", "-m", "unittest", native], root / "agent/skills/sdd/tests"),
        ([os.environ.get("BASH5", "bash"), script], root),
    ):
        result = subprocess.run(command, cwd=cwd, capture_output=True, text=True)
        if result.returncode:
            raise ValueError(f"{cwd}: {command}: {result.stdout}{result.stderr}")
    print("preflight: architecture, dependencies, SDD anchors and install indexes OK; "
          "other suites: suite-level coverage only; formal checks still required", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--repository", nargs="*", default=[])
    parser.add_argument("--received", type=Path)
    parser.add_argument("--consumers", action="store_true")
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument("--integration", action="store_true")
    parser.add_argument("--project", action="store_true")
    parser.add_argument("--base")
    args = parser.parse_args()
    root = args.root.resolve()
    rows = [tuple(line.split()) for line in sys.stdin if line.strip()]
    packages = discover(root, strict=True)
    inventory = list(required(root))
    compare("discovery", [key for key, _ in inventory], packages.keys())
    expected = args.repository + [key for key, full in inventory if full]
    compare("Full", expected, [key for label, key in rows])
    compare("labels", set(label for label, _ in rows), [label for label, _ in rows])

    for label, key in rows:
        if label != key and (key not in packages or label != packages[key]["id"]):
            raise ValueError(f"Full label mismatch: {label} {key}")
    labels = {key: label for label, key in rows}
    if args.received:
        status = read_regular(args.received / "status.tsv").splitlines()
        received = []
        for line in status:
            label = line.split("\t")[0]
            log = label.replace("/", "_") + ".log"
            identity = read_regular(args.received / (log + ".identity"))
            keys = identity.splitlines()
            if len(keys) != 1 or not keys[0]:
                raise ValueError(f"{label}: expected one received identity, got {keys}")
            received.append((label, keys[0]))
            directory = args.received / (log + ".cases")
            if directory.exists():
                for entry in directory.iterdir():
                    if not stat.S_ISREG(entry.lstat().st_mode):
                        raise ValueError(f"{entry}: expected regular file")
        compare("received", rows, received)
    # Reduced checkouts supply their own profile without the repository switch.
    # Still reconcile every suite and managed case in their Full plan.
    reduced = (args.project and os.getenv("REPOSITORY_PREFLIGHT") == "custom"
               and not (root / "agent/dev/architecture").exists())
    # Install fixtures ship SDD runtime references without development tests.
    sdd = root / "agent/skills/sdd"
    if reduced and sdd.exists():
        distribution = read_yaml(sdd / "manifest.yaml").get("distribution", {})
        reduced = ("SKILL.md" in distribution.get("include", [])
                   and not (sdd / "tests").exists())
    if args.project and not reduced and "skill:sdd:sdd" not in labels:
        raise ValueError("agent/skills/sdd/tests/suites.yaml: missing skill:sdd:sdd")
    if args.project and not reduced:
        checks = list(PROJECT_CHECKS)
        if args.integration:
            checks.append("integration")
        compare("repository/profiles.sh", checks, args.repository)
    verify_cases(root, packages, labels, args.received, args.plan_only)
    if args.consumers and not reduced:
        consumers(root, args.base)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as error:
        sys.exit(str(error))
