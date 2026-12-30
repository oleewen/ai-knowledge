"""I01 · real schema 2 plans, isolated home and IDE links only."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

import pytest

from modules.platform.distribution.installation import managed

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


def snapshot(root):
    result = {}
    for path in [root, *root.rglob("*")]:
        info = path.lstat()
        if path.is_symlink():
            data = os.readlink(path)
        else:
            data = path.read_bytes() if path.is_file() else None
        result[path.relative_to(root)] = (info.st_mode, info.st_ino, info.st_mtime_ns,
                                          info.st_ctime_ns, data)
    return result


def skill(root, name="sample", serial=1):
    root.mkdir(parents=True, exist_ok=True)
    (root / "SKILL.md").write_text(f"---\nname: {name}\n---\nhello")
    (root / "manifest.yaml").write_text(json.dumps(dict(
        schema=2, kind="skill", name=name, version=f"2026.1228.{serial}",
        contract="1.0.0", exports={"entry": "SKILL.md"},
        distribution={"include": ["manifest.yaml", "SKILL.md"]})))
    return root


def test_verified_zip_only(tmp_path):
    from modules.platform.distribution.installation import artifacts
    root = skill(tmp_path)
    for name in ("../escape", "/outside", "a\\b", "a//b", "SKILL.MD", "link", "extra"):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as archive:
            for path in root.iterdir():
                archive.write(path, path.name)
            info = zipfile.ZipInfo(name)
            if name == "link":
                info.external_attr = 0o120777 << 16
            archive.writestr(info, b"bad")
        with pytest.raises(ValueError):
            artifacts.candidate(buf.getvalue(), source="repo", snapshot="rev", platform="test")


def test_source_shell_python_preview_same_and_execution_closed(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_INSTALL_PYTHON", sys.executable)
    skill(tmp_path / "agent/skills/sample")
    (tmp_path / "sample").touch()
    home = tmp_path / "home"
    home.mkdir()
    args = ["--home", str(home), "--meta", str(tmp_path), "--packages", "sample"]

    def run(cmd, action, *options):
        return subprocess.run([*cmd, action, *options], cwd=tmp_path, capture_output=True)

    shell = ["bash", SCRIPTS / "agent-install.sh"]
    python = [sys.executable, "-B", SCRIPTS / "install.py"]
    result = run(python, "preview", *args)
    assert result.returncode == 0, result.stderr
    plan = json.loads(result.stdout)
    assert plan["lock"]["roots"][0]["name"] == "sample"
    assert plan["regression"]
    assert run(shell, "preview", *args).stdout == result.stdout
    assert run(shell, "apply", *args, "--approve", plan["approval"]).returncode
    for name in ("./sample", "../sample", str(tmp_path / "sample")):
        assert run(python, "preview", *args[:-1], name).returncode
    assert not list(home.iterdir())


@pytest.mark.parametrize("kind", ["manifest", "lock", "environment"])
@pytest.mark.parametrize("schema", ["missing", "2", 3, 1, 2.0, True, None])
def test_b29_invalid_disk_schema_rejects_preview_and_apply_without_writes(tmp_path, kind, schema):
    from modules.platform.distribution.installation.source_install import Install
    from modules.platform.distribution.resolution import v2
    home = tmp_path / "home"
    home.mkdir()
    root = skill(tmp_path / "agent/skills/sample")
    install = Install(home, tmp_path, ("sample",))
    install.apply(install.preview()["approval"], gate=lambda _: "round")
    approval = install.preview()["approval"]
    paths = {"manifest": root / "manifest.yaml", "lock": home / managed.LOCK,
             "environment": home / managed.STATE}
    path = paths[kind]
    record = json.loads(path.read_bytes())
    assert type(record["schema"]) is int and record["schema"] == 2
    if kind == "lock":
        source = install.source()
        context = {key: record[key] for key in ("source", "snapshot", "platform")}
        assert v2.replay(path.read_bytes(), source.candidates, **context) == record
    if schema == "missing":
        del record["schema"]
    else:
        record["schema"] = schema
    path.write_text(json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n")
    before = snapshot(tmp_path)
    error = f"unsupported {kind} schema"
    if kind == "lock":
        with pytest.raises(ValueError, match=error):
            v2.replay(path.read_bytes(), source.candidates, **context)
        assert snapshot(tmp_path) == before
        error = "环境与精确锁冲突"
    with pytest.raises(ValueError, match=error):
        install.preview()
    assert snapshot(tmp_path) == before
    with pytest.raises(ValueError, match=error):
        install.apply(approval, gate=lambda _: "round")
    assert snapshot(tmp_path) == before


def test_reinstall_and_authorized_downgrade_keep_unselected(tmp_path):
    from modules.platform.distribution.installation.source_install import Install
    home = tmp_path / "home"
    home.mkdir()
    skills = tmp_path / "agent/skills"
    root = skill(skills / "sample", serial=2)
    other = skill(skills / "other", "other")
    first = Install(home, tmp_path, ("sample", "other"))
    request = Install(home, tmp_path, ("sample",))
    gate = lambda path: "verified-round"
    first.apply(first.preview()["approval"], gate=gate)
    (other / "SKILL.md").write_text("unselected edit")
    entry = home / ".codex/skills/sample/SKILL.md"
    for serial in (2, 3, 1):
        skill(root, serial=serial)
        (root / "SKILL.md").write_text(f"---\nname: sample\n---\ndirty {serial}")
        before = snapshot(home)
        plan = request.preview()
        assert plan["versions"]["skill:sample"]["after"] == f"2026.1228.{serial}"
        if serial == 1:
            assert plan["downgrades"] == ["skill:sample"]
            with pytest.raises(ValueError, match="降级"):
                request.apply(plan["approval"], gate=gate)
            assert snapshot(home) == before
            with pytest.raises(ValueError, match="回归"):
                request.apply(plan["approval"], gate=lambda _: None, downgrade=True)
            assert snapshot(home) == before
            assert entry.read_text().endswith("dirty 3")
        request.apply(plan["approval"], gate=gate, downgrade=serial == 1)
        assert entry.read_text().endswith(f"dirty {serial}")
        assert (home / ".codex/skills/other/SKILL.md").read_text().endswith("hello")


def test_restore_only_missing_owned_files_and_links(tmp_path):
    from modules.platform.distribution.installation.source_install import Install
    home = tmp_path / "home"
    home.mkdir()
    skill(tmp_path / "agent/skills/sample")
    install = Install(home, tmp_path, ("sample",))
    install.apply(install.preview()["approval"], gate=lambda _: "round")
    link = home / ".codex/skills/sample"
    entry = home / ".agents/skills/sample/SKILL.md"
    entry.unlink()
    link.unlink()
    edited = entry.parent / "manifest.yaml"
    edited.write_text("local edit")
    plan = install.preview()
    assert str(edited.relative_to(home)) in plan["protected"]
    install.apply(plan["approval"], gate=lambda _: "round")
    assert link.is_symlink() and (link / "SKILL.md").read_text().endswith("hello")
    assert edited.read_text() == "local edit"


def test_b06_reinstall_restores_dangling_link_target_and_preserves_edit(tmp_path):
    from modules.platform.distribution.installation.source_install import Install
    home = tmp_path / "home"
    home.mkdir()
    skills = tmp_path / "agent/skills"
    root = skill(skills / "sample")
    skill(skills / "other", "other")
    install = Install(home, tmp_path, ("sample", "other"))
    install.apply(install.preview()["approval"], gate=lambda _: "round")
    link = home / ".codex/skills/sample"
    target = home / ".agents/skills/sample"
    assert link.is_symlink() and link.samefile(target)
    target.rename(tmp_path / "displaced")
    assert link.is_symlink() and not link.exists()
    edited = home / ".agents/skills/other/SKILL.md"
    edited.write_text("local edit")
    before = snapshot(edited)

    plan = install.preview()
    assert str(edited.relative_to(home)) in plan["protected"]
    install.apply(plan["approval"], gate=lambda _: "round")
    assert link.is_symlink() and link.samefile(target)
    for name in ("SKILL.md", "manifest.yaml"):
        assert (link / name).read_bytes() == (root / name).read_bytes()
    assert snapshot(edited) == before


def test_external_scope_and_identity(tmp_path):
    parent = tmp_path / "outside"
    root = skill(parent / "one")
    skill(root / "nested/child", "child")
    skill(parent / "other", "other")
    skill(parent / "ignore/grandchild", "ignored")

    def preview(path, *args):
        return subprocess.run([sys.executable, "-IB", SCRIPTS / "install.py", "preview",
                               "--home", tmp_path, "--from", path, *args], capture_output=True)

    for path, names in ((root, ["sample"]), (parent, ["other", "sample"])):
        result = preview(path)
        assert result.returncode == 0, result.stderr
        assert [r["name"] for r in json.loads(result.stdout)["lock"]["roots"]] == names
    for flag in ("--meta", "--lock", "--packages", "--from"):
        assert preview(root, flag, "another").returncode
    alias = tmp_path / "alias"
    alias.symlink_to(SCRIPTS.parent)
    for path in (alias, SCRIPTS.parent, skill(tmp_path / "copy", "agent-install"), SCRIPTS):
        assert preview(path).returncode
    skill(parent / "duplicate")
    assert preview(parent).returncode
    (root / "bad").symlink_to(tmp_path)
    assert preview(root).returncode


def test_external_authorization_binds_scripts_cli_target(tmp_path):
    from modules.platform.distribution.installation.source_install import Install
    from modules.platform.distribution.resolution import v2
    root = tmp_path / "external"
    root.mkdir()
    (root / "SKILL.md").write_text(
        '---\nname: demo\ncli: {tool: "[1.0.0, 2.0.0)"}\n---\nread instructions')
    script = root / "install.sh"
    marker = tmp_path / "ran"
    script.write_text(f"touch {marker}")
    home = tmp_path / "home"
    home.mkdir()
    tool = tmp_path / "tool.py"
    tool.write_bytes(b"print('ok')")

    def cli(**context):
        return [v2.CliCandidate(**context, name="tool", version="1.0.0", artifact=tool.read_bytes())]

    request = Install(home, external=root, cli=cli)
    plan = request.preview()
    assert not plan["regression"] and not marker.exists()
    assert "install.sh" in str(plan["review"])
    script.write_text(f"touch {marker}\ncurl example.invalid")
    with pytest.raises(ValueError, match="审核"):
        request.apply(plan["approval"], reviewed=True)
    assert "网络" in str(request.preview()["review"])
    fresh = request.preview()["approval"]
    tool.write_bytes(b"print('new')")
    with pytest.raises(ValueError, match="审核"):
        request.apply(fresh, reviewed=True)
    approval = request.preview()["approval"]
    with pytest.raises(ValueError, match="审核"):
        request.apply(approval)
    assert not list(home.iterdir())
    request.apply(approval, reviewed=True)
    assert managed.cli_path(home, "demo", "tool").is_file()
    assert not marker.exists()


def test_defaults_and_minimal_hierarchical_module_closure(tmp_path):
    from modules.platform.distribution.installation.source_install import Install
    agent = tmp_path / "agent"
    names = {f"sample-{i}" for i in range(33)}
    for name in names | {"agent-publish", "kb-publish", "agent-repair"}:
        skill(agent / "skills" / name, name)
    public = {"core/engineering/contracts", "core/writing", "core/foundation/scripts/lib"}
    for name in public | {"extra/leaf", "extra/root"}:
        path = agent / "modules" / name
        path.mkdir(parents=True)
        (path / "run").touch()
        deps = {"extra/leaf": "[1.0.0, 2.0.0)"} if name == "extra/root" else {}
        (path / "manifest.yaml").write_text(json.dumps(dict(
            schema=2, kind="module", name=name, version="2026.1228.1", contract="1.0.0",
            exports={"api": "run"}, dependencies=deps, distribution={"include": ["run"]})))
    default = Install(tmp_path, tmp_path).preview()
    assert {r["name"] for r in default["lock"]["roots"]} == public | names
    single = Install(tmp_path, tmp_path, ("extra/root",)).preview()
    assert [r["name"] for r in single["lock"]["packages"]] == ["extra/leaf", "extra/root"]
    with pytest.raises(ValueError):
        Install(tmp_path, tmp_path, ("agent-repair",)).preview()


def test_cli_reuse_and_reapproval_after_target_change(tmp_path):
    from modules.platform.distribution.installation.source_install import Install
    from modules.platform.distribution.resolution import v2
    root = skill(tmp_path / "agent/skills/sample")
    (root / "SKILL.md").write_text('---\nname: sample\ncli: {demo: "[1.0.0, 2.0.0)"}\n---\n')
    home = tmp_path / "home"
    home.mkdir()

    def cli(**context):
        return [v2.CliCandidate(**context, name="demo", version="1.0.0", artifact=b"print(1)")]

    request = Install(home, tmp_path, ("sample",), cli=cli)
    request.apply(request.preview()["approval"], gate=lambda _: "round")
    offline = Install(home, tmp_path, ("sample",))
    plan = offline.preview()
    assert not plan["changes"]
    (home / ".agents/skills/sample/SKILL.md").write_text("local")
    with pytest.raises(ValueError, match="审核"):
        offline.apply(plan["approval"], gate=lambda _: "round")


def test_external_rejects_linked_payload_and_repository_parent(tmp_path):
    from modules.platform.distribution.installation.source_install import Install
    root = skill(tmp_path / "skills/demo")
    hidden = tmp_path / "outside"
    hidden.touch()
    (root / "alias").hardlink_to(hidden)
    with pytest.raises(ValueError):
        Install(tmp_path, external=root).preview()
    repo = tmp_path / "repository"
    skill(repo / "agent/skills/demo")
    with pytest.raises(ValueError):
        Install(tmp_path, external=repo / "agent/skills").preview()


def test_source_changed_during_evidence_check_cannot_activate(tmp_path):
    from modules.platform.distribution.installation.source_install import Install
    home = tmp_path / "home"
    home.mkdir()
    root = skill(tmp_path / "agent/skills/sample")
    request = Install(home, tmp_path, ("sample",))

    def gate(repo):
        (root / "SKILL.md").write_text("---\nname: sample\n---\nchanged")
        return "round"

    with pytest.raises((ValueError, RuntimeError), match="变化"):
        request.apply(request.preview()["approval"], gate=gate)
    assert not list(home.iterdir())


def test_zip_cannot_substitute_skill_instructions(tmp_path):
    from dataclasses import replace
    from modules.platform.distribution.installation import artifacts
    root = skill(tmp_path)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        for file in root.iterdir():
            archive.write(file, file.name)
    item = artifacts.candidate(buf.getvalue(), source="repo", snapshot="rev", platform="test")
    assert item.skill_md == (root / "SKILL.md").read_bytes()
    with pytest.raises(ValueError):
        artifacts.unpack(replace(item, skill_md=b"changed"))


def test_external_plan_explains_actions_without_running_scripts(tmp_path):
    from modules.platform.distribution.installation.source_install import Install
    root = skill(tmp_path / "outside")
    script = root / "install.sh"
    script.write_text("curl example.invalid")
    request = Install(tmp_path, external=root)
    plan = request.preview()
    assert plan["actions"][".codex/skills/sample"] == "link"
    assert plan["actions"][".agents/skills/sample/SKILL.md"] == "create"
    assert not any(path.endswith("install.sh") for path in plan["actions"])
    script.write_text("exit 1")
    with pytest.raises(ValueError, match="审核"):
        request.apply(plan["approval"], reviewed=True)
    assert not (tmp_path / ".agents").exists()


def test_injected_execution_rejects_current_user_home(tmp_path, monkeypatch):
    from modules.platform.distribution.installation.source_install import Install
    home = tmp_path / "isolated-user"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    request = Install(home, external=skill(tmp_path / "outside"))
    with pytest.raises(ValueError, match="隔离"):
        request.apply(request.preview()["approval"], reviewed=True)
    assert not list(home.iterdir())


@pytest.mark.parametrize("marker", [".git", "agent/skills"])
def test_external_parent_rejects_repository_child(tmp_path, marker):
    from modules.platform.distribution.installation.source_install import Install
    home = tmp_path / "home"
    home.mkdir()
    parent = tmp_path / "outside"
    skill(parent / "one")
    child = skill(parent / "two", "other")
    (child / marker).mkdir(parents=True)
    with pytest.raises(ValueError, match="仓库"):
        Install(home, external=parent).preview()
    assert not list(home.iterdir())


def test_cli_downgrade_requires_consent_per_skill(tmp_path):
    from modules.platform.distribution.installation.source_install import Install
    from modules.platform.distribution.resolution import v2
    home = tmp_path / "home"
    home.mkdir()

    def require(name, major):
        root = skill(tmp_path / "agent/skills" / name, name)
        (root / "SKILL.md").write_text(
            f'---\nname: {name}\ncli: {{demo: "[{major}.0.0, {major + 1}.0.0)"}}\n---\n')

    def cli(**context):
        return [v2.CliCandidate(**context, name="demo", version=f"{i}.0.0",
                                artifact=f"print({i})".encode()) for i in (1, 2)]

    require("sample", 2)
    require("other", 2)
    gate = lambda _: "verified-round"
    first = Install(home, tmp_path, ("sample", "other"), cli=cli)
    first.apply(first.preview()["approval"], gate=gate)
    require("sample", 1)
    request = Install(home, tmp_path, ("sample",), cli=cli)
    before = snapshot(home)
    plan = request.preview()
    with pytest.raises(ValueError, match="降级"):
        request.apply(plan["approval"], gate=gate)
    assert snapshot(home) == before
    assert plan["downgrades"] == ["cli:sample:demo"]
    assert plan["versions"]["cli:sample:demo"] == dict(
        before="2.0.0", after="1.0.0", changed=True, consumers=["sample"])
    request.apply(plan["approval"], gate=gate, downgrade=True)
    assert managed.cli_path(home, "sample", "demo") == home / ".agents/cli/demo/1.0.0/.venv/bin/demo"
    assert managed.cli_path(home, "other", "demo") == home / ".agents/cli/demo/2.0.0/.venv/bin/demo"


def test_home_activation_requires_bound_approval_and_regression(tmp_path, monkeypatch):
    import pwd
    import runpy
    from types import SimpleNamespace
    from dev.testing.regression import Gate
    from modules.platform.distribution.installation import Install

    home = tmp_path / "home"
    home.mkdir()
    skill(tmp_path / "agent/skills/sample")
    request = Install(home, tmp_path, ("sample",))
    bind = runpy.run_path(str(SCRIPTS / "source_gate.py"))["bind_and_apply"]
    args = SimpleNamespace(action="preview", activate_home=False, allow_downgrade=False)
    monkeypatch.setattr(pwd, "getpwuid", lambda uid: SimpleNamespace(pw_dir=str(home)))
    with pytest.raises(ValueError, match="隔离"):
        request.apply(request.preview()["approval"], gate=lambda _: "round")
    monkeypatch.setenv("HOME", str(home))
    args.activate_home = True
    with pytest.raises(ValueError, match="禁止激活"):
        request.check_target(True, writing=True)
    for key in ("PYTEST_CURRENT_TEST", "AGENT_REGRESSION_ACTIVE", "TEST_ROUND_ID", "TEST_CASE_DIR", "CI"):
        monkeypatch.delenv(key, raising=False)
    evidence = dict(ready=True, round_id="r", baseline="b", full="f", integration="i")
    monkeypatch.setattr(Gate, "preview", lambda self: evidence)
    monkeypatch.setattr(Gate, "ensure", lambda self, baseline: evidence)
    monkeypatch.setattr(Gate, "recheck", lambda self, receipt: None)
    plan = request.preview()
    bind(request, plan, args, tmp_path)
    args.action = "apply"
    args.approve = Gate(tmp_path).bind(request.preview()["approval"])["approval"]
    with pytest.raises(ValueError, match="重新预览"):
        bind(request, request.preview(), args, tmp_path)
    args.approve = plan["approval"]
    with pytest.raises(ValueError, match="双套"):
        request.apply(request.preview()["approval"], gate=lambda _: "round", activate_home=True)
    assert not list(home.iterdir())
    bind(request, request.preview(), args, tmp_path)
    assert (home / ".agents/skills/sample/SKILL.md").is_file()
