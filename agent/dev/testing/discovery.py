"""List package suites as JSON or run one: discovery.py ROOT [--strict] [--suite KIND:NAME:ID]."""
import argparse
import json
import os
import stat
import subprocess
import sys
from pathlib import Path


def read_regular(path):
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError(f"{path}: expected regular file")
        with os.fdopen(fd, closefd=False) as stream:
            return stream.read()
    finally:
        os.close(fd)


def read_yaml(path):
    import yaml
    try:
        return yaml.safe_load(read_regular(path))
    except yaml.YAMLError as error:
        raise ValueError(f"{path}: {error}") from error


def validate_affected(root, entry, target, origin):
    """Triggers are literal repository files or directory/**. Cases are assertions only."""
    rules = entry["affected"]
    if not isinstance(rules, list) or not rules or "explicit" in entry.get("tags", []):
        raise ValueError(f"{origin}.affected: expected rules on a regular suite")
    for index, rule in enumerate(rules):
        where = f"{origin}.affected[{index}]"
        if not isinstance(rule, dict) or set(rule) - {"paths", "cases"} or "paths" not in rule:
            raise ValueError(f"{where}: expected paths and optional cases")
        for key, names in rule.items():
            if (not isinstance(names, list) or not names
                    or not all(isinstance(n, str) and n.strip() for n in names)
                    or len(set(names)) != len(names)):
                raise ValueError(f"{where}.{key}: expected unique nonempty names")
        for trigger in rule["paths"]:
            directory = trigger.endswith("/**")
            name = trigger.removesuffix("/**")
            path = root / name
            if (not name or Path(name).is_absolute() or ".." in Path(name).parts
                    or Path(name).as_posix() != name or any(c in name for c in "*?[]\\")
                    or path.resolve() != path.absolute()
                    or not (path.is_dir() if directory else path.is_file())):
                raise ValueError(f"{where}.paths: invalid trigger {trigger!r}")
        for name in rule.get("cases", []):
            script = target / name
            if (entry["runner"] != "cases" or Path(name).name != name
                    or not name.endswith(".sh") or script.is_symlink()
                    or not script.is_file() or not read_regular(script).strip()):
                raise ValueError(f"{where}.cases: invalid script {name!r}")


def discover(root, strict=False):
    suites = {}
    for kind in ("module", "skill"):
        base = root / "agent" / (kind + "s")
        for manifest in sorted(base.rglob("manifest.yaml")):
            package = manifest.parent
            tests = package / "tests"
            if not tests.is_dir() or "tests" in package.relative_to(base).parts:
                continue
            source = tests / "suites.yaml"
            try:
                for path in (manifest, tests, source):
                    path.resolve().relative_to(package)
                meta = read_yaml(manifest)
                if meta["kind"] != kind:
                    raise ValueError(f"wrong kind in {manifest}")
                prefix = f"{kind}:{meta['name']}:"
                if source.exists() or source.is_symlink():
                    entries = read_yaml(source)["suites"]
                else:
                    source = tests
                    entries = []
                    if any(tests.glob("test*.py")):
                        entries.append(dict(id=package.name, runner="unittest", path="."))
                    if (tests / "cases").is_dir():
                        entries.append(dict(id=package.name, runner="cases", path="cases"))
                    for script in sorted(tests.glob("test*.sh")):
                        entries.append(dict(id=script.stem, runner="bash", path=script.name))
                    for prefix_name, filename in (("core/collaboration/", "contract-cases.json"),
                                                  ("core/engineering/", "cases.yaml")):
                        if (kind == "module" and meta["name"].startswith(prefix_name)
                                and (tests / filename).is_file()):
                            entries.append(dict(id=package.name, runner="contract", path=filename))
                    if len(entries) != 1:
                        if strict:
                            raise ValueError("unrecognized tests")
                        print(f"warning: unrecognized tests at {tests}", file=sys.stderr)
                        continue
                if not isinstance(entries, list) or not entries:
                    raise ValueError("expected nonempty suites list")
                for index, entry in enumerate(entries):
                    if not entry["id"] or ":" in entry["id"] or not entry["path"]:
                        raise ValueError(f"invalid id or path at [{index}]")
                    runner = entry["runner"]
                    if runner not in ("unittest", "pytest", "bash", "cases") and not (
                            source == tests and runner == "contract"):
                        raise ValueError(f"unknown runner {runner}")
                    identity = prefix + entry["id"]
                    origin = f"{source}[{index}]"
                    if identity in suites:
                        raise ValueError(f"{identity}: {suites[identity]['source']} and {origin}")
                    target = (tests / entry["path"]).resolve(strict=True)
                    if Path(entry["path"]).is_absolute():
                        raise ValueError("relative path required")
                    target.relative_to(package)
                    if runner == "bash" and (not target.is_file() or not target.read_text().strip()):
                        raise ValueError(f"expected nonempty script: {target}")
                    if runner == "cases" and not target.is_dir():
                        raise ValueError(f"expected cases directory: {target}")
                    if target.is_dir():
                        for child in target.rglob("*"):
                            if child.is_symlink():
                                child.resolve(strict=True).relative_to(package)
                    if "affected" in entry:
                        validate_affected(root, entry, target, origin)
                    suites[identity] = dict(entry, identity=identity, path=str(target),
                                            source=origin)
            except (RuntimeError, ImportError, OSError, ValueError, KeyError, TypeError) as error:
                raise ValueError(f"{manifest} ({source}): {error}") from error
    return suites


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--suite")
    args = parser.parse_args()
    root = args.root.resolve()
    suites = discover(root, args.strict)
    if args.suite is None:
        print(json.dumps(list(suites.values())))
        return 0
    matches = [key for key, suite in suites.items() if args.suite in (key, suite["id"])]
    if len(matches) != 1:
        raise ValueError(f"{args.suite}: candidates {matches}")
    return run_suite(suites[matches[0]], root)


# Git runtime variables injected by hooks/worktrees. Do not remove project-level
# settings such as GIT_REPO_URL or GIT_REF.
_GIT_RUNTIME_ENV = frozenset({
    "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
    "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT", "GIT_CONFIG",
    "GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_AUTHOR_DATE",
    "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL", "GIT_COMMITTER_DATE",
    "GIT_EDITOR", "GIT_SEQUENCE_EDITOR", "GIT_PREFIX", "GIT_PAGER",
    "GIT_EXTERNAL_DIFF", "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
})


def _strip_git_runtime_env(env):
    for key in list(env):
        if key in _GIT_RUNTIME_ENV or key.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_")):
            env.pop(key, None)
    return env


def _python_env(root):
    env = _strip_git_runtime_env(os.environ.copy())
    source = str(Path(root) / "agent")
    env["PYTHONPATH"] = os.pathsep.join(filter(None, (source, env.get("PYTHONPATH"))))
    env["GIT_CONFIG_GLOBAL"] = os.devnull
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    return env


def _bash5() -> str:
    """Use the same Bash 5+ runner as the case-suite harness."""
    for candidate in (os.environ.get("BASH5"), os.environ.get("TEST_BASH5"),
                      "/opt/homebrew/bin/bash", "/usr/local/bin/bash", "bash"):
        if not candidate:
            continue
        path = Path(candidate) if os.path.isabs(candidate) else Path(subprocess.run(
            ["bash", "-c", f"command -v {candidate}"], capture_output=True, text=True).stdout.strip() or "")
        if not path.is_file():
            continue
        probe = subprocess.run([str(path), "-c", "(( BASH_VERSINFO[0] >= 5 ))"], capture_output=True)
        if probe.returncode == 0:
            return str(path)
    raise ValueError("需要 Bash 5+ 运行 cases 套件")


def run_contract(path, root):
    package = path.parent.parent
    manifest = read_yaml(package / "manifest.yaml")
    key = "contract" if path.suffix == ".json" else "policy"
    export = manifest["exports"][key]
    target = (package / export).resolve(strict=True)
    target.relative_to(package)
    dist = manifest["distribution"]
    if export not in dist["include"] or "tests" not in dist["dev"]:
        raise ValueError(f"{package}: missing runtime export or dev tests")
    content = target.read_text()
    if key == "contract":
        requirements = json.loads(path.read_text())
    else:
        sys.path.insert(0, str(root / "agent"))
        from modules.core.engineering.common import select_profile
        checks = read_yaml(path)
        requirements = [checks["policy"]]
        for version in checks["supported"]:
            if not select_profile(package, version):
                raise ValueError(f"{package}: missing profile {version}")
        if checks["supported"]:
            try:
                select_profile(package, checks["unsupported"])
            except ValueError as exc:
                if "engineering_version_unsupported" not in str(exc):
                    raise
            else:
                raise ValueError(f"{package}: accepted unsupported version")
    if not isinstance(requirements, list) or not requirements:
        raise ValueError(f"{path}: expected nonempty cases")
    for requirement in requirements:
        if not requirement or requirement not in content:
            raise ValueError(f"{target}: missing {requirement!r}")
    print(f"[OK] {path}")
    return 0


def run_suite(suite, root):
    path = Path(suite["path"])
    if suite["runner"] == "contract":
        return run_contract(path, root)
    if suite["runner"] == "pytest":
        plugin = []
        if suite.get("identity") == "skill:agent-install:agent-install-python":
            plugin = ["-p", "agent.dev.testing.installer_evidence"]
        return subprocess.call([sys.executable, "-B", "-m", "pytest", *plugin, "-p", "no:cacheprovider",
                                str(path)], cwd=root, env=_python_env(root))
    if suite["runner"] == "unittest":
        target = os.environ.get("TEST_CASE_DIR")
        entry = [str(Path(__file__).with_name("case_runner.py")), target] if target else ["-m", "unittest"]
        command = [sys.executable, "-B", *entry, "discover", "-s"]
        command += [str(path)] if path.is_dir() else [str(path.parent), "-p", path.name]
        env = _python_env(root)
        env.pop("TEST_CASE_DIR", None)
        result = subprocess.run(command, cwd=root, env=env, stderr=subprocess.PIPE)
        sys.stderr.buffer.write(result.stderr)
        return result.returncode or int(b"Ran 0 tests" in result.stderr)
    if suite["runner"] == "cases":
        scripts = sorted(path.glob("*.sh"))
        if not scripts:
            raise ValueError(f"{path}: 0 tests")
        runner = _bash5()
        env = _python_env(root)
        env["BASH5"] = runner
        env.setdefault("TEST_PYTHON", sys.executable)
        env.setdefault("KNOWLEDGE_PYTHON", env["TEST_PYTHON"])
        env.setdefault("PYTHON", env["TEST_PYTHON"])
        for script in scripts:
            code = subprocess.call([runner, script], cwd=root, env=env)
            if code:
                return code
            if "affected" in suite:
                print(f"case-passed {script.name}", flush=True)
        return 0
    return subprocess.call(["bash", path], cwd=root)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError) as error:
        sys.exit(str(error))
