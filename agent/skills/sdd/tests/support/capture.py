"""Print the U01 inventory from a clean historical checkout at repository root."""
from hashlib import sha256
import inspect
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import yaml
from modules.platform.distribution.installation import Install
from scripts.lib import acceptance, timing, workspace

BASE = "edb3770554b4706802c2275fbc6f4501228ea7aa"
SKILL = Path("agent/skills/sdd")
TESTS = SKILL / "tests"


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def ids(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from ids(test)
        else:
            yield test.id()


def discover(directory, pattern="test*.py"):
    loader = unittest.TestLoader()
    suite = loader.discover(str(directory), pattern)
    if loader.errors:
        raise RuntimeError(loader.errors)
    return sorted(ids(suite))


def probe(home):
    issues = home / "spec-smoke/issues"
    issues.mkdir(parents=True)
    (issues / "01-smoke.md").write_bytes((SKILL / "assets/ticket-template.md").read_bytes())
    cli = [sys.executable, "-I", "-B", (SKILL / "scripts/sdd.py").resolve()]
    cases = []
    for args in (["status", "spec-smoke", "--root", "."],
                 ["status", "spec-missing", "--root", "."], ["status"]):
        proc = subprocess.run(cli + args, cwd=home, capture_output=True, text=True)
        output = proc.stdout.strip() or proc.stderr.strip()
        cases.append(dict(args=args, exit=proc.returncode,
                          output=json.loads(output.replace(str(home), "<root>"))
                          if proc.stdout else output))
    return cases


def inventory():
    if git("rev-parse", "HEAD") != BASE or git("status", "--porcelain", "-uno"):
        raise RuntimeError("Expected clean tracked baseline")
    manifest = yaml.safe_load((SKILL / "manifest.yaml").read_text())
    native = json.loads((TESTS / "upstream/sources.lock.json").read_text())
    files = {}
    callers = {"external_references": git(
        "grep", "-lE", r"sdd/scripts/|scripts/sdd\.py|scripts\.lib\.(workspace|acceptance|timing)",
        BASE, "--", ":!agent/skills/sdd").splitlines()}
    for name in git("ls-files", str(SKILL), "agent/modules/core/foundation/common/markdown").splitlines():
        path = Path(name)
        files[name] = sha256(path.read_bytes()).hexdigest()
        if path.suffix in (".py", ".md"):
            for token in ("scripts.lib", "scripts/sdd.py", "scripts/dispatch.py",
                          "scripts/publish.py", "lib.workspace", "lib.acceptance", "lib.timing"):
                if token in path.read_text():
                    callers.setdefault(token, []).append(name)
    imports = {}
    for module, names in ((workspace, workspace.__all__), (acceptance, acceptance.__all__),
                          (timing, ("record", "report"))):
        for name in names:
            obj = getattr(module, name)
            imports[f"{module.__name__}.{name}"] = str(inspect.signature(obj)) if inspect.isfunction(obj) else "class"
    cli = [sys.executable, "-I", "-B", SKILL / "scripts/sdd.py"]
    help_text = subprocess.check_output(cli + ["--help"], text=True)
    commands = help_text.split("{", 1)[1].split("}", 1)[0].split(",")
    usage = {name: subprocess.check_output(cli + [name, "--help"], text=True).split("\n\n")[0]
             for name in commands}
    for script, args in (("publish", []), ("publish", ["--analyze-schedule"]),
                         ("dispatch", []), ("dispatch", ["--preflight"]), ("dispatch", ["--accept"])):
        entry = SKILL / f"scripts/{script}.py"
        result = subprocess.run([sys.executable, "-I", "-B", entry, *args],
                                input="{}", capture_output=True, text=True)
        usage[" ".join([entry.name, *args])] = dict(stdin="{}", exit=result.returncode,
                                                    output=(result.stdout or result.stderr).strip())
    with TemporaryDirectory(dir=Path.cwd()) as tmp:
        home = Path(tmp).resolve()
        lock = Install(home, packages=("sdd",)).preview()["lock"]
        status = probe(home)
    return dict(base=BASE, manifest=manifest, lock=lock, files=files, imports=imports,
                callers=callers, usage=usage, status=status, native=native["skills"],
                tests=discover(TESTS), release=discover(TESTS, "release_cases.py"),
                upstream=discover(TESTS / "upstream"))


if __name__ == "__main__":
    print(json.dumps(inventory(), ensure_ascii=False, sort_keys=True, indent=2))
