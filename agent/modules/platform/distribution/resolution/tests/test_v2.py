import json

import pytest

from modules.platform.distribution.resolution import v2 as api


A, B, C, D = (("module", x) for x in "abcd")
V1 = "[1.0.0, 2.0.0)"
V2 = "[2.0.0, 3.0.0)"
SOURCE = dict(source="git.example/team/repo", snapshot="a" * 40, platform="linux-arm64")


def package(key, n=1, deps=None, contract="1.0.0", **kwargs):
    data = dict(schema=2, kind=key[0], name=key[1], version=f"2026.1228.{n}",
                contract=contract, dependencies=deps or {}, exports={"api": "run"},
                distribution={"include": ["run", "manifest.yaml"]})
    return api.Candidate(**{**SOURCE, **kwargs}, manifest=json.dumps(data).encode(),
                         artifact=f"{key}-{n}".encode())


def versions(lock):
    return {(p["kind"], p["name"]): p["version"] for p in lock["packages"]}


def test_upgrade_reuses_compatible_shared_and_transitive_versions():
    old = [package(A, deps={"b": V1}), package(C, deps={"b": V1}),
           package(B, deps={"d": V1}), package(D)]
    installed = api.solve({A: None, C: None}, old, **SOURCE).lock
    pool = old + [package(A, 9, {"b": V1}), package(A, 10, {"b": V1}),
                  package(B, 2, {"d": V1}), package(C, 2), package(D, 2)]
    plan = api.solve({A: None}, pool, installed=installed, upgrade=[A], **SOURCE)
    assert versions(plan.lock) == {**versions(installed), A: "2026.1228.10"}
    assert [p["name"] for p in plan.lock["packages"]] == ["d", "b", "a", "c"]
    assert plan.lock == api.solve({A: None}, reversed(pool), installed=installed,
                                  upgrade=[A], **SOURCE).lock

def test_joint_preview_or_both_conflicting_paths_without_mutation():
    old = [package(A, deps={"d": V1}), package(D, deps={"b": V1}),
           package(C, deps={"b": V1}), package(B)]
    installed = api.solve({A: None, C: None}, old, **SOURCE).lock
    before = json.dumps(installed)
    pool = old + [package(A, 2, {"d": V2}), package(D, 2, {"b": V2}, "2.0.0"),
                  package(B, 2, contract="2.0.0")]
    with pytest.raises(api.PackageResolveError) as error:
        api.solve({}, pool, installed=installed, upgrade=[A], **SOURCE)
    for part in ("module:a -> module:d -> module:b", "module:c -> module:b", V1, V2):
        assert part in error.value.chain
    plan = api.solve({}, pool + [package(C, 2, {"b": V2})],
                     installed=installed, upgrade=[A], **SOURCE)
    assert plan.joint == (C,)
    assert "module:b" in plan.changes[C]["reason"]
    assert V1 in plan.changes[C]["reason"]
    assert set(plan.changes) == {A, B, C, D}
    for change in plan.changes.values():
        assert (change["before"], change["after"]) == ("2026.1228.1", "2026.1228.2")
        assert change["reason"]
    assert json.dumps(installed) == before

def test_minimum_changes_beats_first_compatible_assignment():
    old = [package(A, deps={"b": V1, "d": V1}), package(B), package(D)]
    installed = api.solve({A: None}, old, **SOURCE).lock
    pool = old + [package(A, 2, {"b": V2, "d": "[1.0.0, 3.0.0)"}),
                  package(B, 3, {"d": V2}, "2.0.0"), package(B, 2, {"d": V1}, "2.0.0"),
                  package(D, 2, contract="2.0.0")]
    plan = api.solve({}, pool, installed=installed, upgrade=[A], **SOURCE)
    assert set(plan.changes) == {A, B}
    assert versions(plan.lock)[B] == "2026.1228.2"

def test_exact_git_snapshot_replay_checks_bytes_identity_edges_and_closure(tmp_path):
    import subprocess
    from dataclasses import replace
    from hashlib import sha256

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp_path)

    git("init", "-q")
    pool = [package(A, deps={"b": V1}), package(B), package(("skill", "b"))]
    for i, item in enumerate(pool):
        for field in ("manifest", "artifact"):
            (tmp_path / f"{i}-{field}").write_bytes(getattr(item, field))
    git("add", ".")
    git("-c", "user.name=fixture", "-c", "user.email=test@example.org",
        "commit", "-qm", "fixture")
    rev = git("rev-parse", "HEAD").decode().strip()
    context = dict(SOURCE, snapshot=rev)
    roots = {A: V1, ("skill", "b"): None}
    pool = [api.Candidate(**context, manifest=git("show", f"{rev}:{i}-manifest"),
                          artifact=git("show", f"{rev}:{i}-artifact")) for i in range(3)]
    lock = api.solve(roots, pool, **context).lock
    raw = api.dump_lock(lock)
    assert api.replay(raw, pool + [package(B, 2, snapshot=rev)], **context) == lock
    assert lock["packages"][0]["artifact_sha256"] == sha256(pool[1].artifact).hexdigest()
    for bad in (pool[1:], [*pool[:2]], [replace(pool[0], artifact=b"x"), *pool[1:]],
                [replace(pool[0], manifest=pool[0].manifest + b" "), *pool[1:]],
                [replace(pool[0], source="untrusted"), *pool[1:]]):
        with pytest.raises(ValueError):
            api.replay(raw, bad, **context)
    for field, value in (("source", "other"), ("snapshot", "other"), ("platform", "other"),
                         ("schema", True), ("schema", 2.0), ("roots", lock["roots"][:1]),
                         ("packages", lock["packages"] * 2)):
        with pytest.raises(ValueError):
            api.replay(json.dumps(dict(lock, **{field: value})), pool, **context)
    for field, value in (("dependencies", {}), ("contract", "1.1.0"), ("name", "b"),
                         ("kind", "skill"), ("version", "2026.1228.2")):
        bad = json.loads(raw)
        bad["packages"][1][field] = value
        with pytest.raises(ValueError):
            api.replay(json.dumps(bad), pool, **context)
    with pytest.raises(ValueError):
        api.replay(raw, pool, roots={A: V1}, **context)
    with pytest.raises(ValueError):
        api.replay(raw.replace(b'"schema":2', b'"schema":1,"schema":2'), pool, **context)

def test_skill_specific_cli_binding_reuses_lower_bound_and_never_reselects():
    from hashlib import sha256

    def skill(name, spec):
        return package(("skill", name), skill_md=(
            f'---\nname: {name}\ncli: {{demo: "{spec}"}}\n---\nbody').encode())

    candidates = [skill("one", "[1.2.3, 2.0.0)"), skill("two", V2)]
    roots = {("skill", name): None for name in ("one", "two")}
    tools = [api.CliCandidate(**SOURCE, name="demo", version=v, artifact=v.encode())
             for v in ("1.2.3", "1.10.0", "2.0.0")]
    lock = api.solve(roots, candidates, cli=tools, installed_cli=[("demo", "1.2.3")],
                     **SOURCE).lock
    first, second = lock["packages"]
    assert first["cli"]["demo"]["version"] == "1.2.3"
    assert first["cli"]["demo"]["artifact_sha256"] == sha256(b"1.2.3").hexdigest()
    assert second["cli"]["demo"]["version"] == "2.0.0"
    raw = api.dump_lock(lock)
    assert api.replay(raw, candidates, cli=tools, **SOURCE) == lock
    with pytest.raises(ValueError):
        api.replay(raw, candidates, cli=tools[1:], **SOURCE)
    with pytest.raises(api.PackageResolveError):
        api.solve(roots, candidates, cli=tools[2:], **SOURCE)
    first["cli"].clear()
    with pytest.raises(ValueError):
        api.replay(json.dumps(lock), candidates, cli=tools, **SOURCE)

def test_resolution_can_run_with_only_packaging(tmp_path):
    import shutil
    import subprocess
    import sys
    from pathlib import Path

    modules = Path(__file__).resolve().parents[4]
    for path in ("core/development/packaging/__init__.py",
                 "platform/distribution/resolution/__init__.py",
                 "platform/distribution/resolution/v2.py"):
        target = tmp_path / "modules" / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(modules / path, target)
    subprocess.run([sys.executable, "-IB", "-c",
                    "import sys;sys.path.insert(0,'.');"
                    "from modules.platform.distribution.resolution.v2 import solve"],
                   cwd=tmp_path, check=True)

def test_exact_fetch_requests_only_pinned_content_after_source_and_lock_checks():
    from hashlib import sha256

    pool = [package(A, deps={"b": V1}), package(B)]
    raw = api.dump_lock(api.solve({A: None}, pool, **SOURCE).lock)
    requests = []

    def fetch(kind, name, version, digest):
        requests.append((kind, name, version, digest))
        return pool[0 if name == "a" else 1]

    with pytest.raises(ValueError):
        api.replay(raw, fetch, lock_sha256="0" * 64, **SOURCE)
    with pytest.raises(ValueError):
        api.replay(raw, fetch, **dict(SOURCE, source="elsewhere"))
    assert not requests
    api.replay(raw, fetch, lock_sha256=sha256(raw).hexdigest(), **SOURCE)
    assert requests == [("module", name, "2026.1228.1", sha256(item.artifact).hexdigest())
                        for name, item in zip("ba", reversed(pool))]
    with pytest.raises(ValueError):
        api.replay(raw, lambda kind, name, *_: pool[1 if name == "a" else 0], **SOURCE)

def test_shared_dependency_can_change_without_changing_other_root():
    old = [package(A, deps={"b": V1}), package(B),
           package(C, deps={"b": "[1.0.0, 3.0.0)"})]
    installed = api.solve({A: None, C: None}, old, **SOURCE).lock
    pool = old + [package(A, 2, {"b": V2}), package(B, 2, contract="2.0.0"), package(C, 2)]
    plan = api.solve({}, pool, installed=installed, upgrade=[A], **SOURCE)
    assert set(plan.changes) == {A, B}
    assert not plan.joint
    assert api.replay(api.dump_lock(plan.lock), pool, **SOURCE) == plan.lock


def test_cycle_missing_and_version_reuse_with_content_drift_fail_closed():
    from dataclasses import replace

    with pytest.raises(api.PackageResolveError, match="a -> b -> a"):
        api.solve({A: None}, [package(A, deps={"b": V1}), package(B, deps={"a": V1})], **SOURCE)
    with pytest.raises(api.PackageResolveError, match="module:a -> module:b"):
        api.solve({A: None}, [package(A, deps={"b": V1}), package(("skill", "b"))], **SOURCE)
    installed = api.solve({A: None}, [package(A)], **SOURCE).lock
    with pytest.raises(ValueError):
        api.solve({}, [replace(package(A), artifact=b"drift")], installed=installed, **SOURCE)

def test_preserve_per_skill_cli_even_if_another_installed_version_matches():
    def skill(name, constraint):
        return package(("skill", name), skill_md=(
            f'---\ncli: {{demo: "{constraint}"}}\n---').encode())

    one, two = ("skill", "one"), ("skill", "two")
    tools = [api.CliCandidate(**SOURCE, name="demo", version=v, artifact=v.encode())
             for v in ("1.0.0", "1.6.0")]
    pool = [skill("one", V1), skill("two", "[1.5.0, 2.0.0)")]
    installed = api.solve({one: None, two: None}, pool, cli=tools,
                          installed_cli=[("demo", "1.0.0")], **SOURCE).lock
    plan = api.solve({}, pool, installed=installed, cli=tools, **SOURCE)
    assert plan.lock == installed

def test_invalid_root_identity_and_nonportable_sources_are_rejected():
    with pytest.raises(ValueError):
        api.solve({"a": None}, [package(A)], **SOURCE)
    for source in ("/tmp/root", "C:/repo", "file:///tmp/repo", "git/../repo"):
        with pytest.raises(ValueError):
            api.solve({A: None}, [package(A, source=source)], **dict(SOURCE, source=source))


def test_upgrade_prefers_retaining_transitive_dependency_over_removal():
    old = [package(A, deps={"b": V1}), package(B, deps={"d": V1}), package(D)]
    installed = api.solve({A: None}, old, **SOURCE).lock
    pool = old + [package(A, 2, {"b": V2}), package(B, 3, contract="2.0.0"),
                  package(B, 2, {"d": V1}, "2.0.0")]
    plan = api.solve({}, pool, installed=installed, upgrade=[A], **SOURCE)
    assert versions(plan.lock) == {A: "2026.1228.2", B: "2026.1228.2", D: "2026.1228.1"}


def cli_skill(name):
    return package(("skill", name), skill_md=(
        f'---\nname: {name}\ncli: {{demo: "{V1}"}}\n---').encode())


def tool(version):
    return api.CliCandidate(**SOURCE, name="demo", version=version, artifact=version.encode())


def test_cli_only_change_requires_joint_preview_for_unselected_skill():
    key = ("skill", "one")
    pool = [package(A), cli_skill("one")]
    installed = api.solve({A: None, key: None}, pool, cli=[tool("1.0.0")], **SOURCE).lock
    plan = api.solve({}, pool + [package(A, 2)], installed=installed, upgrade=[A],
                     cli=[tool("1.1.0")], **SOURCE)
    assert plan.joint == (key,)
    change = plan.changes[key]
    assert change["before"] == change["after"] == "2026.1228.1"
    for detail in ("demo", "1.0.0", "1.1.0"):
        assert detail in change["reason"]


@pytest.mark.parametrize("entry", ["dump", "solve"])
def test_inconsistent_shared_cli_digest_rejected_without_cli_candidates(entry):
    pool = [cli_skill("one"), cli_skill("two")]
    roots = {("skill", name): None for name in ("one", "two")}
    lock = api.solve(roots, pool, cli=[tool("1.0.0")], **SOURCE).lock
    lock["packages"][1]["cli"]["demo"]["artifact_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="demo"):
        if entry == "dump":
            api.dump_lock(lock)
        else:
            api.solve({}, pool, installed=lock, **SOURCE)


@pytest.mark.parametrize("root_b", [False, True])
def test_diagnostic_identifies_incompatible_consumers_even_with_b_as_root(root_b):
    roots = {A: None, C: None}
    pool = [package(B), package(B, 2, contract="2.0.0")]
    if root_b:
        roots[B] = None
        pool.extend([package(A, deps={"b": V1}), package(C, deps={"b": V2})])
        left, right = "a", "c"
    else:
        roots[D] = None
        pool.extend([package(A, deps={"b": "[1.0.0, 3.0.0)"}),
                     package(C, deps={"b": V1}), package(D, deps={"b": V2})])
        left, right = "c", "d"
    with pytest.raises(api.PackageResolveError) as error:
        api.solve(roots, pool, **SOURCE)
    assert f"module:{left} -> module:b {V1}" in error.value.chain
    assert f"module:{right} -> module:b {V2}" in error.value.chain
    assert "*" not in error.value.chain


@pytest.mark.parametrize("entry", ["replay", "solve"])
def test_skill_body_bound_to_release_even_when_cli_and_artifact_are_unchanged(entry):
    from dataclasses import replace

    skill = cli_skill("one")
    tools = [tool("1.0.0")]
    lock = api.solve({("skill", "one"): None}, [skill], cli=tools, **SOURCE).lock
    drift = replace(skill, skill_md=skill.skill_md + b"\nchanged instructions")
    with pytest.raises(ValueError):
        if entry == "replay":
            api.replay(api.dump_lock(lock), [drift], cli=tools, **SOURCE)
        else:
            api.solve({}, [drift], installed=lock, cli=tools, **SOURCE)


def test_fresh_root_still_prefers_latest_compatible_release_with_dependencies():
    pool = [package(A), package(A, 2, {"b": V1}), package(B)]
    assert versions(api.solve({A: None}, pool, **SOURCE).lock)[A] == "2026.1228.2"


def test_skill_identity_and_artifact_checked_independently_of_cli():
    from dataclasses import replace

    skill = cli_skill("one")
    roots = {("skill", "one"): None}
    tools = [tool("1.0.0")]
    wrong = replace(skill, skill_md=skill.skill_md.replace(b"name: one", b"name: two"))
    with pytest.raises(ValueError, match="identity"):
        api.solve(roots, [wrong], cli=tools, **SOURCE)
    lock = api.solve(roots, [skill], cli=tools, **SOURCE).lock
    raw = api.dump_lock(lock)
    with pytest.raises(ValueError):
        api.replay(raw, [replace(skill, artifact=b"other")], cli=tools, **SOURCE)
    del lock["packages"][0]["skill_md_sha256"]
    with pytest.raises(ValueError):
        api.dump_lock(lock)


@pytest.mark.parametrize("direct, indirect", [(V1, V2), (V2, V1)])
@pytest.mark.parametrize("first", [1, 2])
@pytest.mark.parametrize("reuse", [False, True])
def test_backtracking_preserves_disjoint_direct_and_transitive_bounds(direct, indirect, first, reuse):
    a = package(A, 2, {"b": "[1.0.0, 3.0.0)"})
    releases = [package(B, first), package(B, 3 - first, contract="2.0.0")]
    installed = api.solve({A: None}, [a, releases[0]], **SOURCE).lock if reuse else None
    pool = [a, *releases, package(C, deps={"b": direct}), package(D, deps={"e": V1}),
            package(("module", "e"), deps={"b": indirect})]
    for candidates in (pool, list(reversed(pool)), pool + [package(A, deps={"missing": V1})]):
        with pytest.raises(api.PackageResolveError) as error:
            api.solve({A: None, C: None, D: None}, candidates, installed=installed, **SOURCE)
        assert set(error.value.chain.split(" / ")) == {
            f"module:c -> module:b {direct}",
            f"module:d -> module:e -> module:b {indirect}",
        }
