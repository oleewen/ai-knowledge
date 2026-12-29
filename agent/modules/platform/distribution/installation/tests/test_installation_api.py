"""Installation through the isolated schema 2 source entry."""
import json

import pytest

from modules.platform.distribution import installation as api


@pytest.fixture
def install(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    for name in "abc":
        root = tmp_path / "agent/modules" / name
        root.mkdir(parents=True)
        (root / "run").write_bytes(name.encode())
        (root / "manifest.yaml").write_text(json.dumps(dict(
            schema=2, kind="module", name=name, version="2026.1219.1", contract="1.0.0",
            dependencies={} if name == "b" else {"b": "[1.0.0, 2.0.0)"},
            exports={"api": "run"}, distribution={"include": ["manifest.yaml", "run"]})))
    return api.Install(home, meta=tmp_path, packages=("a", "c"))


def apply(install):
    install.apply(install.preview()["approval"], gate=lambda repo: "isolated")


def test_preview_is_deterministic_dependency_first_and_read_only(install):
    plan = install.preview()
    assert [p["name"] for p in plan["lock"]["packages"]] == ["b", "a", "c"]
    assert plan == install.preview()
    assert not list(install.home.iterdir())


def test_idempotent_reinstall_and_shared_removal(install):
    apply(install)
    lock = api.read(install.home)["lock"]
    assert not install.preview()["changes"]
    apply(install)
    assert api.read(install.home)["lock"] == lock
    remove = api.Remove((("module", "a"),))
    api.apply(install.home, remove, api.preview(install.home, remove).digest)
    modules = install.home / ".agents/modules"
    assert not list((modules / "a").rglob("*"))
    assert [r["name"] for r in api.read(install.home)["lock"]["packages"]] == ["b", "c"]
    for name in "bc":
        assert (modules / name / "run").read_text() == name


def test_reinstall_binds_source_and_preserves_edits(install):
    apply(install)
    before = api.read(install.home)
    target = install.home / ".agents/modules/a/run"
    target.unlink()
    approval = install.preview()["approval"]
    changed = install.meta / "agent/modules/a/run"
    changed.write_bytes(b"new")
    with pytest.raises(ValueError):
        install.apply(approval, gate=lambda repo: "isolated")
    assert not target.exists() and api.read(install.home) == before
    changed.write_bytes(b"a")
    apply(install)
    assert target.read_bytes() == b"a" and api.read(install.home) == before
    target.write_bytes(b"manual")
    assert ".agents/modules/a/run" in install.preview()["protected"]
    apply(install)
    assert target.read_bytes() == b"manual" and api.read(install.home) == before


@pytest.mark.parametrize("failure", [RuntimeError, KeyboardInterrupt])
def test_batch_failure_releases_or_recovers_before_retry(install, failure):
    source = install.source()
    digest = api.preview(install.home, source).digest

    def interrupt(path):
        if path == api.managed.STATE:
            raise failure

    with pytest.raises(failure):
        api.apply(install.home, source, digest, checkpoint=interrupt)
    if failure is KeyboardInterrupt:
        assert api.managed.recover(install.home)
    assert not list(install.home.iterdir())
    apply(install)
    assert api.read(install.home)["lock"] == source.plan.lock


@pytest.mark.parametrize("legacy", [
    ".agents/rules", ".agents/layouts", ".agents/semantics", ".agents/protocols",
    ".agents/scripts", ".agents/skills/agent-repair", ".agents/modules/platform/distribution/catalog",
])
def test_legacy_layout_requires_manual_review_without_writes(install, legacy):
    path = install.home / legacy / "keep"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"legacy")
    before = path.stat().st_mtime_ns
    with pytest.raises(ValueError, match="历史"):
        install.preview()
    assert path.read_bytes() == b"legacy" and path.stat().st_mtime_ns == before
    assert not (install.home / api.managed.LOCK).exists()


def test_default_resources_bind_approval_and_preserve_edits(install):
    agent = install.meta / "agent"
    for name in ("core/engineering/contracts", "core/writing", "core/foundation/scripts/lib"):
        root = agent / "modules" / name
        root.mkdir(parents=True)
        (root / "run").write_bytes(b"module")
        manifest = json.loads((agent / "modules/b/manifest.yaml").read_bytes())
        (root / "manifest.yaml").write_text(json.dumps(dict(manifest, name=name)))
    skills = agent / "skills"
    skill = skills / "sample"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: sample\n---\nhello")
    (skill / "manifest.yaml").write_text(json.dumps(dict(
        schema=2, kind="skill", name="sample", version="2026.1228.1", contract="1.0.0",
        exports={"entry": "SKILL.md"}, distribution={"include": ["SKILL.md"]})))
    route = skills / "routing.md"
    route.write_bytes(b"first")
    request = api.Install(install.home, meta=install.meta)
    approval = request.preview()["approval"]
    route.write_bytes(b"second")
    with pytest.raises(ValueError):
        request.apply(approval, gate=lambda repo: "isolated")
    assert not list(install.home.iterdir())
    apply(request)
    config = install.home / ".agents/configs"
    routing = install.home / ".agents/skills/routing.md"
    assert config.read_bytes() == b"WORK_SPACE=~\n"
    assert routing.read_bytes() == b"second"
    config.write_bytes(b"WORK_SPACE=~/custom\n")
    routing.write_bytes(b"custom")
    apply(request)
    assert config.read_bytes() == b"WORK_SPACE=~/custom\n"
    assert routing.read_bytes() == b"custom"
