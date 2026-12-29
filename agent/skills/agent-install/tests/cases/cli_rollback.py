"""第 36 例沿用第 06 票的共享 CLI 验收，只依赖第二版运行接口。"""
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import subprocess

import pytest

from modules.core.foundation.common.filesystem import Conflict, transaction as tx
from modules.platform.distribution.installation import managed as m
from modules.platform.distribution.resolution import v2

SOURCE = dict(source="git.example/project", snapshot="abc123", platform="darwin-arm64")
OLD = "1.2.3"
NEW = "2.0.0"


def tool(version):
    script = f"import sys\nprint('{version}', sys.prefix)\n".encode()
    return v2.CliCandidate(**SOURCE, name="demo-cli", version=version, artifact=script)


def cli_request(home, versions, tools=None):
    pool = []
    roots = {}
    for name, version in versions.items():
        roots["skill", name] = None
        spec = "[1.2.3, 2.0.0)" if version == OLD else "[2.0.0, 3.0.0)"
        md = f'---\nname: {name}\ncli: {{demo-cli: "{spec}"}}\n---\n'.encode()
        manifest = dict(schema=2, kind="skill", name=name,
                        version="2026.1228.1" if version == OLD else "2026.1228.2",
                        contract="1.0.0", exports={"api": "SKILL.md"},
                        distribution={"include": ["manifest.yaml", "SKILL.md"]})
        pool.append(v2.Candidate(**SOURCE, manifest=json.dumps(manifest).encode(),
                                 artifact=md, skill_md=md))
    installed = (m.read(home) or {}).get("lock")
    tools = tools if tools is not None else (tool(OLD), tool(NEW))
    plan = v2.solve(roots, pool, installed=installed, cli=tools, **SOURCE)
    return m.Source(plan, pool, lambda c: {"manifest.yaml": c.manifest, "SKILL.md": c.skill_md},
                    ides=("cursor", "codex"), cli=tools, unpack_cli=m.python_cli)


def activate(home, request, **kwargs):
    return m.apply(home, request, m.preview(home, request).digest, **kwargs)


def check_cli(home, skill, version):
    path = m.cli_path(home, skill, "demo-cli")
    assert path == home / ".agents/cli/demo-cli" / version / ".venv/bin/demo-cli"
    assert subprocess.check_output([path], text=True).strip() == f"{version} {path.parents[1]}"
    return path


def test_shared_cli_two_ides_switch_independently(tmp_path):
    activate(tmp_path, cli_request(tmp_path, dict(a=OLD, b=OLD)))
    old = check_cli(tmp_path, "a", OLD)
    assert check_cli(tmp_path, "b", OLD) == old
    activate(tmp_path, cli_request(tmp_path, dict(a=NEW, b=OLD)))
    new = check_cli(tmp_path, "a", NEW)
    assert check_cli(tmp_path, "b", OLD) == old
    stamp = new.stat().st_mtime_ns
    activate(tmp_path, cli_request(tmp_path, dict(a=NEW, b=NEW)))
    assert check_cli(tmp_path, "b", NEW).stat().st_mtime_ns == stamp
    assert not old.parents[2].exists()
    for ide in (".cursor", ".codex"):
        assert (tmp_path / ide / "skills/a/SKILL.md").is_file()
        assert not (tmp_path / ide / "cli").exists()


@pytest.mark.parametrize("extra", ["notes", ".venv/untracked", ".venv/bin/demo-cli"])
def test_shared_cli_protect_entire_version(tmp_path, extra):
    activate(tmp_path, cli_request(tmp_path, dict(a=OLD)))
    old = check_cli(tmp_path, "a", OLD)
    edit = old.parents[2] / extra
    edit.write_bytes(b"local")
    result = activate(tmp_path, cli_request(tmp_path, dict(a=NEW)))
    assert str(edit.relative_to(tmp_path)) in result.protected
    assert edit.read_bytes() == b"local"
    assert (old.parent / "python").exists()
    check_cli(tmp_path, "a", NEW)


def test_shared_cli_never_adopt_unknown_environment(tmp_path):
    root = tmp_path / ".agents/cli/demo-cli/1.2.3/.venv"
    root.mkdir(parents=True)
    (root / "local").write_bytes(b"third party")
    with pytest.raises(Conflict, match="未受管"):
        activate(tmp_path, cli_request(tmp_path, dict(a=OLD)))
    assert not (root / "bin").exists()


@pytest.mark.parametrize("fault", [OSError, KeyboardInterrupt])
def test_shared_cli_old_usable_until_success(tmp_path, fault):
    activate(tmp_path, cli_request(tmp_path, dict(a=OLD)))
    old = check_cli(tmp_path, "a", OLD)
    before = m.read(tmp_path)

    def interrupt(name):
        if name == m.STATE:
            assert subprocess.check_output([old], text=True).startswith(OLD)
            raise fault()

    with pytest.raises(fault):
        activate(tmp_path, cli_request(tmp_path, dict(a=NEW)), checkpoint=interrupt)
    if fault is KeyboardInterrupt:
        assert m.recover(tmp_path)
    assert m.read(tmp_path) == before
    check_cli(tmp_path, "a", OLD)


def test_shared_cli_cleanup_failure_after_offline_remove(tmp_path, monkeypatch):
    activate(tmp_path, cli_request(tmp_path, dict(a=OLD, b=OLD)))
    activate(tmp_path, m.Remove((("skill", "a"),)))
    old = check_cli(tmp_path, "b", OLD)
    rename = Path.replace

    def denied(path, target):
        if path == old.parents[2]:
            raise PermissionError("busy")
        return rename(path, target)

    monkeypatch.setattr(Path, "replace", denied)
    result = activate(tmp_path, m.Remove((("skill", "b"),)))
    assert result.residuals == {".agents/cli/demo-cli/1.2.3/.venv/": "busy"}
    assert m.read(tmp_path) is None
    assert subprocess.check_output([old], text=True).startswith(OLD)


def test_shared_cli_lower_bound_replay_and_upper_bound(tmp_path):
    activate(tmp_path, cli_request(tmp_path, dict(a=OLD)))
    pool = (tool(OLD), tool("1.9.9"), tool(NEW))
    source = cli_request(tmp_path, dict(a=OLD, b=OLD), pool)
    activate(tmp_path, source)
    check_cli(tmp_path, "b", OLD)
    raw = (tmp_path / m.LOCK).read_bytes()
    lock = v2.replay(raw, source.candidates, cli=pool, **SOURCE)
    for row in lock["packages"]:
        assert row["cli"]["demo-cli"]["artifact_sha256"] == sha256(tool(OLD).artifact).hexdigest()
    fresh = tmp_path / "offline"
    fresh.mkdir()
    with pytest.raises(ValueError, match="missing exact CLI"):
        m.preview(fresh, replace(source, cli=pool[1:]))
    with pytest.raises(v2.PackageResolveError):
        cli_request(fresh, dict(a=OLD), (tool(NEW),))
    assert not list(fresh.iterdir())
    activate(fresh, replace(source, plan=replace(source.plan, lock=lock)))
    check_cli(fresh, "b", OLD)


def test_cli_edit_immediately_before_retirement(tmp_path, monkeypatch):
    activate(tmp_path, cli_request(tmp_path, dict(a=OLD)))
    old = check_cli(tmp_path, "a", OLD)
    rename = Path.replace

    def edit_before_move(path, target):
        if path in (old, old.parents[2]):
            old.write_bytes(b"local edit")
        return rename(path, target)

    monkeypatch.setattr(Path, "replace", edit_before_move)
    result = activate(tmp_path, cli_request(tmp_path, dict(a=NEW)))
    assert old.read_bytes() == b"local edit"
    assert ".agents/cli/demo-cli/1.2.3/.venv/" in result.residuals
    check_cli(tmp_path, "a", NEW)


def test_cli_recreated_after_move_does_not_block_new_binding(tmp_path, monkeypatch):
    activate(tmp_path, cli_request(tmp_path, dict(a=OLD)))
    old = check_cli(tmp_path, "a", OLD)
    rename = Path.replace

    def recreate_after_move(path, target):
        result = rename(path, target)
        if path in (old, old.parents[2]):
            old.parent.mkdir(parents=True, exist_ok=True)
            old.write_bytes(b"replacement")
        return result

    monkeypatch.setattr(Path, "replace", recreate_after_move)
    result = activate(tmp_path, cli_request(tmp_path, dict(a=NEW)))
    assert old.read_bytes() == b"replacement"
    check_cli(tmp_path, "a", NEW)
    report = result.residuals[".agents/cli/demo-cli/1.2.3/.venv/"]
    saved, = old.parents[3].glob("*/1.2.3/.venv/bin/demo-cli")
    assert str(saved.parents[2]) in report
    assert subprocess.check_output([saved], text=True).startswith(OLD)


def test_shared_cli_detect_unknown_file_during_retirement(tmp_path, monkeypatch):
    activate(tmp_path, cli_request(tmp_path, dict(a=OLD)))
    old = check_cli(tmp_path, "a", OLD)
    rename = Path.replace

    def concurrent_edit(path, target):
        result = rename(path, target)
        if path == old.parents[2]:
            (target / ".venv/bin/local").write_bytes(b"new")
        return result

    monkeypatch.setattr(Path, "replace", concurrent_edit)
    result = activate(tmp_path, cli_request(tmp_path, dict(a=NEW)))
    assert result.residuals
    check_cli(tmp_path, "a", NEW)
    assert (old.parent / "local").read_bytes() == b"new"
    assert subprocess.check_output([old], text=True).startswith(OLD)


def test_shared_cli_can_move_one_skill_away_from_edited_version(tmp_path):
    activate(tmp_path, cli_request(tmp_path, dict(a=OLD, b=OLD)))
    old = check_cli(tmp_path, "a", OLD)
    old.write_bytes(b"local edit")
    result = activate(tmp_path, cli_request(tmp_path, dict(a=NEW, b=OLD)))
    assert str(old.relative_to(tmp_path)) in result.protected
    assert old.read_bytes() == b"local edit"
    assert m.cli_path(tmp_path, "b", "demo-cli") == old
    check_cli(tmp_path, "a", NEW)


def test_skill_cli_binding_and_failed_update_restore_original_links(tmp_path):
    md = b'---\nname: demo\ncli: {tool: "[1.0.0, 2.0.0)"}\n---\n'
    manifest = dict(schema=2, kind="skill", name="demo", version="2026.1228.1",
                    contract="1.0.0", exports={"api": "SKILL.md"},
                    distribution={"include": ["manifest.yaml", "SKILL.md"]})
    item = v2.Candidate(**SOURCE, manifest=json.dumps(manifest).encode(),
                        artifact=md, skill_md=md)
    cli = [v2.CliCandidate(**SOURCE, name="tool", version="1.0.0", artifact=b"tool")]
    key = ("skill", "demo")
    plan = v2.solve({key: None}, [item], **SOURCE, cli=cli)
    source = m.Source(plan, [item], lambda c: {"SKILL.md": c.skill_md, "manifest.yaml": c.manifest},
                      ides=("codex",), cli=cli,
                      unpack_cli=lambda c: {"bin/tool": tx.File(c.artifact, 0o755), "pyvenv.cfg": b"cfg"})
    wrong = replace(source, unpack=lambda c: {"SKILL.md": b"changed", "manifest.yaml": c.manifest})
    with pytest.raises(ValueError):
        m.preview(tmp_path, wrong)
    m.apply(tmp_path, source, m.preview(tmp_path, source).digest)
    tool = tmp_path / ".agents/cli/tool/1.0.0/.venv/bin/tool"
    assert tool.read_bytes() == b"tool" and tool.stat().st_mode & 0o111
    before = m.read(tmp_path)
    removal = m.Remove((key,))

    def fail(path):
        if path == m.STATE:
            raise OSError("record fault")

    with pytest.raises(OSError, match="record fault"):
        m.apply(tmp_path, removal, m.preview(tmp_path, removal).digest, checkpoint=fail)
    assert m.read(tmp_path) == before
    assert (tmp_path / ".codex/skills/demo/SKILL.md").read_bytes() == md
    assert tool.read_bytes() == b"tool"
    m.apply(tmp_path, removal, m.preview(tmp_path, removal).digest)
    assert not tool.exists()
    m.apply(tmp_path, source, m.preview(tmp_path, source).digest)
    tool.write_bytes(b"edited")
    plan = m.preview(tmp_path, removal)
    m.apply(tmp_path, removal, plan.digest)
    assert tool.read_bytes() == b"edited"
    assert (tool.parents[1] / "pyvenv.cfg").read_bytes() == b"cfg"
