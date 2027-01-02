"""I05 distribution checks. The caller chooses the generation independently."""
import json
from pathlib import Path
import subprocess
import sys

import yaml


COMMON = "core/foundation/common/"
BASE = "[1.0.0, 2.0.0)"
LEGACY = {
    "sdd": ("2026.1231.1", "2.0.0", {COMMON + "markdown": BASE}),
    COMMON + "markdown": ("2026.1219.1", "1.0.0", {}),
}
CANDIDATE = {
    "sdd": ("2027.0102.1", "2.0.0", {
        COMMON + "markdown": "[1.1.0, 2.0.0)", COMMON + "yaml": BASE,
        COMMON + "filesystem": "[1.3.0, 2.0.0)", COMMON + "git": "[1.1.0, 2.0.0)",
    }),
    COMMON + "markdown": ("2027.0102.1", "1.1.0", {}),
    COMMON + "filesystem": ("2027.0102.1", "1.3.0", {}),
    COMMON + "git": ("2027.0102.1", "1.1.0", {COMMON + "runtime": BASE}),
    COMMON + "runtime": ("2026.1219.1", "1.0.0", {}),
    COMMON + "yaml": ("2027.0102.1", "1.0.0", {}),
}


def candidate_inputs(root, clean_commit):
    """Compare source declarations only. Installation and suite evidence are independent."""
    packages = {}
    status = "matched" if clean_commit else "unknown"
    for name, (version, contract, dependencies) in CANDIDATE.items():
        kind = "skill" if name == "sdd" else "module"
        path = Path("agent") / (kind + "s") / name / "manifest.yaml"
        expected = dict(kind=kind, name=name, version=version, contract=contract,
                        dependencies=dependencies)
        try:
            source = root / path
            if not source.is_file() or source.resolve() != source:
                raise ValueError
            from agent.modules.core.development.packaging import parse_manifest, validate_v2
            manifest = parse_manifest(source.read_text(encoding="utf-8"))
            validate_v2(manifest)
            actual = {key: manifest.get(key) for key in expected}
            json.dumps(actual, allow_nan=False)
        except (ImportError, OSError, ValueError, TypeError, yaml.YAMLError):
            packages[name] = dict(path=str(path), status="unknown", expected=expected)
            if status != "conflict":
                status = "unknown"
            continue
        differences = {key: dict(expected=value, actual=actual[key])
                       for key, value in expected.items() if actual[key] != value}
        if differences:
            status = "conflict"
        packages[name] = dict(path=str(path), status="conflict" if differences else "matched",
                              differences=differences, **actual)
    return dict(status=status, worktree=str(root), clean_commit=clean_commit, packages=packages,
                install_unknown=["packages", "destination", "environment", "approval"])


def is_legacy(root):
    manifest = root / "agent/skills/sdd/manifest.yaml"
    return yaml.safe_load(manifest.read_bytes())["dependencies"] == LEGACY["sdd"][2]


def candidate_source(root, candidate):
    # Any deviation from the historical declaration must face the full candidate audit.
    if not is_legacy(root):
        return root
    if not candidate:
        raise ValueError("legacy only: set SDD_I05_CANDIDATE for combined replay")
    source = Path(candidate).resolve()
    if is_legacy(source):
        raise ValueError("SDD_I05_CANDIDATE points to a legacy distribution")
    return source


def closure(lock, generation):
    expected = {"legacy": LEGACY, "candidate": CANDIDATE}[generation]
    packages = lock["packages"]
    names = [p["name"] for p in packages]
    if sorted(names) != sorted(expected):
        raise ValueError(f"expected {sorted(expected)}, found {sorted(names)}")
    for package in packages:
        name = package["name"]
        kind = "skill" if name == "sdd" else "module"
        for field, value in zip(("kind", "version", "contract", "dependencies"),
                                (kind, *expected[name])):
            if package.get(field) != value:
                raise ValueError(f"{name} {field}: expected {value}, found {package.get(field)}")
    return {p["name"]: p["version"] for p in packages}


FRAMEWORKS = {
    "tospec": ("ToSpec", "to-spec"),
    "speckit": ("Spec Kit", "constitution"),
    "openspec": ("OpenSpec", "delta specs"),
}


def _page(path):
    lines = path.read_text().splitlines()
    try:
        if not lines or lines[0] != "---":
            raise ValueError
        end = lines.index("---", 1)
        raw = "\n".join(lines[1:end])
        header = yaml.safe_load(raw)
        if not isinstance(header, dict) or len(header) != len(yaml.compose(raw).value):
            raise ValueError
    except (ValueError, yaml.YAMLError) as error:
        raise ValueError(f"{path}: invalid header") from error
    return header, "\n".join(lines[end + 1:])


def adapters(skill, source):
    """Check shipped declarations against independent cases kept outside the package."""
    pages = skill / "references/frameworks"
    expected = {key + ".md" for key in FRAMEWORKS} | {"custom.md"}
    actual = {p.name for p in pages.iterdir()}
    if expected != actual or any(p.is_symlink() for p in pages.iterdir()):
        raise ValueError(f"framework files: {actual ^ expected}")
    hint = (pages / "custom.md").read_text()
    if not all(word in hint for word in ("custom", "停用", "重新选择")):
        raise ValueError("custom migration hint")
    entry, _ = _page(skill / "SKILL.md")
    cases = json.loads((source / "evals/frameworks.json").read_text())["evals"]
    for key, (name, method) in FRAMEWORKS.items():
        header, body = _page(pages / f"{key}.md")
        if header.get("id") != key or header.get("name") != name or method not in body:
            raise ValueError(f"{key}: declaration or content")
        if name not in entry.get("description", ""):
            raise ValueError(f"{key}: missing trigger")
        if not any(c.get("framework") == key and c.get("method") == method
                   and key in c.get("prompt", "").lower()
                   and all(str(c.get(field) or "").strip() for field in ("expected", "missing"))
                   for c in cases):
            raise ValueError(f"{key}: missing behavior evaluation")


def distribution(source, lock, generation, *, store=None):
    """Inspect a release tree or the exact files of an isolated installation."""
    from hashlib import sha256
    from modules.platform.distribution.installation import artifacts
    from modules.platform.distribution.resolution import dump_lock

    versions = closure(lock, generation)
    root = store if store is not None else source
    manifests = []
    for package in lock["packages"]:
        name = package["name"]
        directory = root / (package["kind"] + "s") / name
        raw = (directory / "manifest.yaml").read_bytes()
        manifest = yaml.safe_load(raw)
        manifests.append(manifest)
        if sha256(raw).hexdigest() != package["manifest_sha256"] or manifest["name"] != name:
            raise ValueError(f"{name}: manifest mismatch")
        exports = manifest["exports"]
        required = ({"entry": "SKILL.md", "api": "scripts/api.py", "sdd": "scripts/sdd.py"}
                    if name == "sdd" else {"api": "__init__.py"})
        if not required.items() <= exports.items():
            raise ValueError(f"{name}: missing public export")
        for target in exports.values():
            path = directory / target
            if not path.is_file() or not path.stat().st_size or path.is_symlink():
                raise ValueError(f"{name}: unavailable export {target}")
        if store is not None:
            files = {}
            for path in directory.rglob("*"):
                relative = path.relative_to(directory)
                if path.is_symlink() or relative.parts[0] in {"tests", "evals", "dev", "skills"}:
                    raise ValueError(f"{name}: unexpected {relative}")
                if path.is_file():
                    files[relative.as_posix()] = (path.read_bytes(), bool(path.stat().st_mode & 0o111))
            if sha256(artifacts.encode(files)).hexdigest() != package["artifact_sha256"]:
                raise ValueError(f"{name}: artifact mismatch")
    closure({"packages": manifests}, generation)
    if generation == "candidate":
        adapters(root / "skills/sdd", source / "skills/sdd")
    if store is not None and (store / "manifest.lock").read_bytes() != dump_lock(lock):
        raise ValueError("installed lock mismatch")
    return {"generation": generation, "versions": versions, "lock": lock,
            "installed": store is not None, "manifests": manifests}


def release(source, store, lock, generation):
    """Build a clean fixture revision without relying on the caller's Git index."""
    from hashlib import sha256
    from shutil import copytree, ignore_patterns
    from tempfile import TemporaryDirectory
    from modules.platform.distribution.installation import artifacts
    from modules.platform.distribution.publishing import stable

    distribution(source / "agent", lock, generation, store=store)
    with TemporaryDirectory() as tmp:
        repo = Path(tmp).resolve()
        keys = [(p["kind"], p["name"]) for p in lock["packages"]]
        for kind, name in keys:
            path = Path("agent") / (kind + "s") / name
            copytree(source / path, repo / path, ignore=ignore_patterns("__pycache__", "*.pyc"))
        for args in (("init", "-q"), ("add", "-f", "agent"), ("commit", "-qm", "I05 fixture")):
            subprocess.run(["git", "-c", "user.name=I05", "-c", "user.email=test@example.org",
                            "-c", "commit.gpgsign=false", *args], cwd=repo, check=True)
        manifests = []
        digests = {}
        for kind, name in keys:
            package = stable.build(repo, (kind, name))
            manifests.append(package.manifest)
            digests[name] = sha256(package.raw).hexdigest()
            files = artifacts.decode(package.raw)
            installed = store / (kind + "s") / name
            paths = {p.relative_to(installed).as_posix() for p in installed.rglob("*") if p.is_file()}
            if set(files) != paths:
                raise ValueError(f"{name}: release files {set(files) ^ paths}")
            for path in paths - {"manifest.yaml"}:
                if (installed / path).read_bytes() != files[path].data:
                    raise ValueError(f"{name}: release mismatch {path}")
        closure({"packages": manifests}, generation)
        return digests


def probe(store, generation, *, fault=""):
    """Exercise only installed APIs in a fresh interpreter and scratch workspace."""
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as tmp:
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(Path(__file__).resolve()),
             str(store.resolve()), generation, fault],
            cwd=tmp, capture_output=True, text=True, timeout=30)
    if result.returncode:
        raise ValueError(result.stderr)
    return json.loads(result.stdout)


def _exercise(store, generation, fault):
    sys.path[:0] = [str(store / "skills/sdd"), str(store)]
    if fault == "adapter":
        from scripts.lib import frameworks
        assert frameworks.select_framework(requested="tospec") == "tospec"
        names, errors = frameworks.list_frameworks()
        assert set(names) == {"tospec", "speckit"}
        for invalid in ("openspec", "custom"):
            try:
                frameworks.select_framework(requested=invalid)
            except ValueError:
                continue
            raise ValueError(f"accepted invalid framework {invalid}")
        return sorted(errors)
    if fault:
        if fault == "missing":
            sys.modules["yaml"] = None
        else:
            yaml.__version__ = fault
        from modules.core.foundation.common import markdown, yaml as strict
        try:
            strict.loads("key: value")
        except strict.YamlError as error:
            message = str(error)
            assert "PyYAML>=6,<7" in message
            assert ("unavailable" if fault == "missing" else "found " + fault) in message
            assert markdown.parse_markdown(b"# ok")["sections"]
            return message
        raise ValueError("accepted unsupported PyYAML")

    calls = set()
    entries = set()
    common = store / "modules" / COMMON

    def record(frame, event, arg):
        if event == "call" and not frame.f_code.co_name.startswith(("_", "<")):
            path = Path(frame.f_code.co_filename)
            if path.parent.parent == common and path.name == "__init__.py":
                calls.add(path.parent.name)
                entries.add((path.parent.name, frame.f_code.co_name))

    if generation == "legacy":
        from scripts.lib.tickets import parse_ticket
        ticket = Path("sample.md")
        ticket.write_text("---\nformat_version: 1\nid: sample\ntype: task\nstatus: pending\n"
                          "blocked_by: []\n---\n")
        sys.setprofile(record)
        try:
            parse_ticket(ticket)
        except ValueError as error:
            assert "缺少标题" in str(error)
        else:
            raise ValueError("accepted untitled ticket")
    elif generation == "candidate":
        from hashlib import sha256
        from scripts.lib import config, workspace
        options = {"framework": "speckit", "target_branch": "main"}
        sys.setprofile(record)
        config.save_preferences(".", options, confirmed=True)
        assert config.load_preferences(".") == options
        assert config.select_framework(".") == "speckit"

        root = Path(".sdd").resolve()
        old = root / "decision-consensus/topic.md"
        active = root / "spec-live/design.md"
        old.parent.mkdir()
        active.parent.mkdir()
        old.write_bytes(b"topic")
        active.write_bytes(b"[topic](../decision-consensus/topic.md)")
        plan = workspace.preview_consensus(
            root, originals={old: sha256(b"topic").hexdigest()}, history={}, attachments={})
        assert plan.edits[active] == b"[topic](../consensus/topic.md)"
        if ("markdown", "markdown_spans") not in entries:
            raise ValueError("markdown_spans not exercised")
    else:
        raise ValueError(generation)
    sys.setprofile(None)
    expected = {"markdown"} if generation == "legacy" else {
        "markdown", "filesystem", "yaml", "git", "runtime"}
    if calls != expected:
        raise ValueError(f"expected calls {expected}, observed {calls}")
    return sorted(calls)


if __name__ == "__main__":
    print(json.dumps(_exercise(Path(sys.argv[1]), *sys.argv[2:])))
