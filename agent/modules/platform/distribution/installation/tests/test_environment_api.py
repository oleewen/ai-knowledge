"""Environment operations: install, upgrade, repair and shared removal."""
from __future__ import annotations

from dataclasses import replace
import json
from hashlib import sha256
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml

_AGENT = Path(__file__).resolve().parents[5]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.platform.distribution import installation as i  # noqa: E402
from modules.platform.distribution.installation import environment as env  # noqa: E402


from modules.core.foundation.common.filesystem import Conflict, transaction as tx
from modules.platform.distribution.installation import managed as m
from modules.platform.distribution.resolution import v2


def _manifest(name: str, version: str = "2026.12.19.1", deps: dict[str, str] | None = None) -> str:
    lines = [
        "schema_version: 1",
        "kind: module",
        f"name: {name}",
        f'version: "{version}"',
        "dependencies:" if deps else "dependencies: {}",
    ]
    if deps:
        for key, value in deps.items():
            lines.append(f'  {key}: "{value}"')
    lines += [
        "exports:",
        "  api: src/mod.py",
        "distribution:",
        "  include: [manifest.yaml, src/mod.py]",
        "  dev: []",
    ]
    return "\n".join(lines) + "\n"


class EnvironmentApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="environment-")
        self.addCleanup(self.temp.cleanup)
        self.catalog = Path(self.temp.name) / "catalog"
        self.store = Path(self.temp.name) / "store"
        self.catalog.mkdir()
        self.store.mkdir()
        self.write("b")
        self.write("a", deps={"b": ">=2026.12.19.1,<2027.01.01.1"})
        self.write("c", deps={"b": ">=2026.12.19.1,<2027.01.01.1"})

    def write(self, name: str, version: str = "2026.12.19.1", deps=None, body: str = "VALUE = 1\n") -> None:
        root = self.catalog / name
        (root / "src").mkdir(parents=True, exist_ok=True)
        (root / "manifest.yaml").write_text(_manifest(name, version, deps), encoding="utf-8")
        (root / "src" / "mod.py").write_text(body, encoding="utf-8")

    def apply(self, operation: str, names: list[str]) -> dict:
        plan = i.preview(operation, self.catalog, self.store, names)
        return i.apply_environment(operation, self.catalog, self.store, names, i.approval_digest(plan))

    def test_public_api_exports_environment_operations(self):
        for name in ("preview", "apply_environment", "approval_digest"):
            self.assertTrue(callable(getattr(i, name, None)), name)

    def test_install_does_not_upgrade_existing_packages(self):
        self.apply("install", ["a"])
        self.write("a", version="2026.12.19.2", deps={"b": ">=2026.12.19.1,<2027.01.01.1"}, body="VALUE = 2\n")
        with self.assertRaises(i.InstallPlanError) as caught:
            i.preview("install", self.catalog, self.store, ["a"])
        self.assertIn("升级或修复", str(caught.exception))
        version = yaml.safe_load((self.store / "modules" / "a" / "manifest.yaml").read_text(encoding="utf-8"))["version"]
        self.assertEqual(version, "2026.12.19.1")

    def test_repair_restores_missing_files_without_changing_version(self):
        self.apply("install", ["a"])
        target = self.store / "modules" / "a" / "src" / "mod.py"
        target.unlink()
        self.apply("repair", ["a"])
        self.assertEqual(target.read_text(encoding="utf-8"), "VALUE = 1\n")
        version = yaml.safe_load((self.store / "modules" / "a" / "manifest.yaml").read_text(encoding="utf-8"))["version"]
        self.assertEqual(version, "2026.12.19.1")

    def test_repair_refuses_when_catalog_moved_and_does_not_upgrade(self):
        self.apply("install", ["a"])
        target = self.store / "modules" / "a" / "src" / "mod.py"
        target.unlink()
        self.write("a", version="2026.12.19.2", deps={"b": ">=2026.12.19.1,<2027.01.01.1"}, body="VALUE = 2\n")
        with self.assertRaises(i.InstallPlanError):
            i.preview("repair", self.catalog, self.store, ["a"])
        self.assertFalse(target.exists())
        version = yaml.safe_load((self.store / "modules" / "a" / "manifest.yaml").read_text(encoding="utf-8"))["version"]
        self.assertEqual(version, "2026.12.19.1")

    def test_remove_keeps_shared_dependency(self):
        self.apply("install", ["a", "c"])
        plan = i.preview("remove", self.catalog, self.store, ["a"])
        self.assertEqual(plan["removed"], ["a"])
        self.assertEqual(sorted(item["name"] for item in plan["packages"]), ["b", "c"])
        self.apply("remove", ["a"])
        self.assertFalse((self.store / "modules" / "a").exists())
        self.assertTrue((self.store / "modules" / "b" / "src" / "mod.py").is_file())
        self.assertTrue((self.store / "modules" / "c" / "src" / "mod.py").is_file())

    def _lock(self) -> Path:
        return self.store / ".agent-install" / "operation.lock"

    def test_begin_transaction_failure_releases_operation_lock(self):
        plan = i.preview("install", self.catalog, self.store, ["a"])
        with patch.object(env, "begin_transaction", side_effect=RuntimeError("begin failed")):
            with self.assertRaises(RuntimeError):
                i.apply_environment(
                    "install", self.catalog, self.store, ["a"], i.approval_digest(plan)
                )
        self.assertFalse(self._lock().exists())
        self.apply("install", ["a"])
        self.assertTrue((self.store / "modules" / "a" / "src" / "mod.py").is_file())

    def test_commit_transaction_failure_releases_operation_lock(self):
        self.apply("install", ["a"])
        self.write("c", deps={"b": ">=2026.12.19.1,<2027.01.01.1"})
        plan = i.preview("install", self.catalog, self.store, ["c"])
        with patch.object(env, "commit_transaction", side_effect=RuntimeError("commit failed")):
            with self.assertRaises(RuntimeError):
                i.apply_environment(
                    "install", self.catalog, self.store, ["c"], i.approval_digest(plan)
                )
        self.assertFalse(self._lock().exists())
        try:
            i.preview("install", self.catalog, self.store, ["c"])
        except i.InstallPlanError as exc:
            self.assertNotIn("环境正在修改或有中断事务", str(exc))

    def test_keyboard_interrupt_keeps_operation_lock(self):
        plan = i.preview("install", self.catalog, self.store, ["a"])
        real_begin = env.begin_transaction

        def interrupt_after_begin(backup, paths):
            real_begin(backup, paths)
            raise KeyboardInterrupt

        with patch.object(env, "begin_transaction", side_effect=interrupt_after_begin):
            with self.assertRaises(KeyboardInterrupt):
                i.apply_environment(
                    "install", self.catalog, self.store, ["a"], i.approval_digest(plan)
                )
        self.assertTrue(self._lock().exists())
        with self.assertRaises(i.InstallPlanError) as caught:
            i.apply_environment(
                "install", self.catalog, self.store, ["a"], i.approval_digest(plan)
            )
        self.assertIn("环境正在修改或有中断事务", str(caught.exception))
        self.assertTrue(self._lock().exists())

    def test_rollback_failure_keeps_operation_lock(self):
        plan = i.preview("install", self.catalog, self.store, ["a"])
        with patch.object(env, "write_lock", side_effect=RuntimeError("activate failed")):
            with patch.object(env, "rollback_transaction", side_effect=RuntimeError("rollback failed")):
                with self.assertRaises(RuntimeError):
                    i.apply_environment(
                        "install", self.catalog, self.store, ["a"], i.approval_digest(plan)
                    )
        self.assertTrue(self._lock().exists())
        with self.assertRaises(Exception):
            i.apply_environment(
                "install", self.catalog, self.store, ["a"], i.approval_digest(plan)
            )
        self.assertTrue(self._lock().exists())


def test_interrupted_batch_restores_original_files_links_and_new_directories(tmp_path):
    config = tmp_path / "configs"
    config.write_bytes(b"old")
    before = config.stat().st_mtime_ns
    files = {"configs": tx.File(b"new"), "ide/link": tx.Link("../configs")}

    def stop(name):
        if name == "ide/link":
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        tx.commit(tmp_path, files, tx.snapshot(tmp_path, files), checkpoint=stop)
    assert tx.recover(tmp_path)
    assert config.read_bytes() == b"old" and config.stat().st_mtime_ns == before
    assert set(tmp_path.iterdir()) == {config}


SOURCE = dict(source="git.example/project", snapshot="abc123", platform="darwin-arm64")
A, B = ("module", "a"), ("module", "b")


def release(name, n=1):

    manifest = dict(schema=2, kind="module", name=name, version=f"2026.1228.{n}",
                    dependencies={"b": "[1.0.0, 2.0.0)"} if name == "a" else {},
                    contract="1.0.0", exports={"api": "run"},
                    distribution={"include": ["manifest.yaml", "run"]})
    return v2.Candidate(**SOURCE, manifest=json.dumps(manifest).encode(),
                        artifact=f"{name}-{n}".encode())


def request(n=1):

    pool = [release("a", n), release("b")]
    plan = v2.solve({A: None, B: None}, pool, **SOURCE)
    return m.Source(plan, pool, lambda item: {"manifest.yaml": item.manifest, "run": item.artifact},
                    ides=("codex",), config=b"WORK_SPACE=/project\n")


def test_managed_install_and_update_verify_source_and_exact_lock(tmp_path):
    source = request()

    preview = m.preview(tmp_path, source)
    assert not list(tmp_path.iterdir())
    source.candidates[0] = release("a", 2)
    with pytest.raises(ValueError):
        m.apply(tmp_path, source, preview.digest)
    assert not list(tmp_path.iterdir())
    source = request()
    m.apply(tmp_path, source, preview.digest)
    assert (tmp_path / ".agents/manifest.lock").read_bytes() == v2.dump_lock(source.plan.lock)
    assert (tmp_path / ".codex/modules/a/run").read_bytes() == b"a-1"
    update = request(2)
    m.apply(tmp_path, update, m.preview(tmp_path, update).digest)
    assert (tmp_path / ".codex/modules/a/run").read_bytes() == b"a-2"
    assert m.read(tmp_path)["lock"] == update.plan.lock
    assert not m.preview(tmp_path, update).changes


def test_offline_shared_root_then_last_root_preserves_edits_and_unknowns(tmp_path):
    source = request()
    m.apply(tmp_path, source, m.preview(tmp_path, source).digest)
    root = tmp_path / ".agents"
    first = m.Remove((B,))
    plan = m.preview(tmp_path, first)
    assert set(plan.changes) == {m.LOCK, m.STATE}
    m.apply(tmp_path, first, plan.digest)
    assert [r["name"] for r in m.read(tmp_path)["lock"]["roots"]] == ["a"]
    edited = root / "modules/b/run"
    edited.write_bytes(b"manual")
    extra = root / "modules/a/private"
    extra.write_bytes(b"third party")
    (root / "modules/a/run").unlink()
    last = m.Remove((A,))
    plan = m.preview(tmp_path, last)
    assert {".agents/modules/b/run", ".agents/modules/a/private"} <= plan.protected.keys()
    m.apply(tmp_path, last, plan.digest)
    assert m.read(tmp_path) is None
    assert edited.read_bytes() == b"manual" and extra.read_bytes() == b"third party"
    assert not (tmp_path / ".codex/modules").is_symlink()
    assert not (root / "modules/b/manifest.yaml").exists()


def _worker(tmp_path, script):
    code = f"""
import runpy, os
request = runpy.run_path({str(Path(__file__).resolve())!r})["request"]
from modules.platform.distribution.installation import managed as m
from modules.core.foundation.common.filesystem import Conflict
home = {str(tmp_path)!r}
{script}
"""
    return subprocess.Popen([sys.executable, "-B", "-c", code], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def test_b24_two_processes_one_authorization(tmp_path):
    script = """
source = request()
digest = m.preview(home, source).digest
print(digest, flush=True)
input()
try:
    m.apply(home, source, digest)
    print("committed")
except Conflict as error:
    print(error)
"""
    workers = [_worker(tmp_path, script) for _ in range(2)]
    digests = [p.stdout.readline().strip() for p in workers]
    assert digests[0] and digests[0] == digests[1]
    for p in workers:
        p.stdin.write("go\n")
        p.stdin.flush()
    results = [p.communicate(timeout=15) for p in workers]
    assert all(p.returncode == 0 for p in workers), results
    assert sum("committed" in out for out, _ in results) == 1
    assert sum("重新计算" in out for out, _ in results) == 1


def test_b24_waits_for_both_records_before_rechecking(tmp_path):
    source = request()
    digest = m.preview(tmp_path, source).digest
    waiter = _worker(tmp_path, f"""
source = request()
print("ready", flush=True)
input()
try:
    m.apply(home, source, {digest!r})
except Conflict as error:
    print(error)
""")
    assert waiter.stdout.readline().strip() == "ready"

    def pause(name):
        if name == m.LOCK:
            waiter.stdin.write("go\n")
            waiter.stdin.flush()
            with pytest.raises(subprocess.TimeoutExpired):
                waiter.wait(timeout=0.5)

    m.apply(tmp_path, source, digest, checkpoint=pause)
    out, err = waiter.communicate(timeout=15)
    assert waiter.returncode == 0 and "重新计算" in out, (out, err)
    assert m.read(tmp_path)["lock"] == source.plan.lock


def test_b24_second_removal_of_shared_root_requires_recalculation(tmp_path):
    source = request()
    m.apply(tmp_path, source, m.preview(tmp_path, source).digest)
    remove = m.Remove((B,))
    plan = m.preview(tmp_path, remove)
    first = _worker(tmp_path, f"""
m.apply(home, m.Remove(({B!r},)), {plan.digest!r})
""")
    result = first.communicate(timeout=15)
    assert first.returncode == 0, result
    before = tx.snapshot(tmp_path, plan.baseline)
    with pytest.raises(Conflict, match="重新计算"):
        m.apply(tmp_path, remove, plan.digest)
    assert tx.snapshot(tmp_path, plan.baseline) == before
    assert not tx.pending(tmp_path)


def _crash(home, name):
    p = _worker(home, f"""
source = request()
m.apply(home, source, m.preview(home, source).digest,
        checkpoint=lambda path: os._exit(77) if path == {name!r} else None)
""")
    result = p.communicate(timeout=15)
    assert p.returncode == 77, result


def test_b25_process_death_and_repeated_recovery(tmp_path):
    for stop in (".agents/modules/a/run", m.LOCK, m.STATE):
        _crash(tmp_path, stop)
        with pytest.raises(Conflict):
            m.apply(tmp_path, request(), m.preview(tmp_path, request()).digest)
        with pytest.raises(KeyboardInterrupt):
            m.recover(tmp_path, checkpoint=lambda _: (_ for _ in ()).throw(KeyboardInterrupt()))
        assert m.recover(tmp_path)
        assert not list(tmp_path.iterdir())


def test_b25_unknown_file_in_new_directory_blocks_recovery_until_moved(tmp_path):
    _crash(tmp_path, m.STATE)
    extra = tmp_path / ".agents/modules/b/private"
    extra.write_bytes(b"third party")
    before = tx.snapshot(tmp_path, [m.LOCK, m.STATE, m.CONFIG, ".codex/modules",
                                    ".agents/modules/b/run", ".agents/modules/b/private"])
    with pytest.raises(Conflict, match="private"):
        m.recover(tmp_path)
    assert tx.snapshot(tmp_path, before) == before
    saved = tmp_path / "saved"
    extra.rename(saved)
    assert m.recover(tmp_path)
    assert set(tmp_path.iterdir()) == {saved}
    assert saved.read_bytes() == b"third party"


def test_b25_external_edit_stops_before_any_restore(tmp_path):
    _crash(tmp_path, m.STATE)
    file = tmp_path / ".agents/modules/a/run"
    file.write_bytes(b"edited")
    with pytest.raises(Conflict):
        m.recover(tmp_path)
    assert file.read_bytes() == b"edited"
    assert (tmp_path / m.STATE).exists() and (tmp_path / m.LOCK).exists()
    assert (tmp_path / ".codex/modules").is_symlink()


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


def test_invalid_file_ownership_cannot_authorize_deletion(tmp_path):
    source = request()
    m.apply(tmp_path, source, m.preview(tmp_path, source).digest)
    state = m.read(tmp_path)
    state["files"][".agents/modules/a/"]["run"] = {}
    (tmp_path / m.STATE).write_text(json.dumps(state))
    with pytest.raises(ValueError):
        m.preview(tmp_path, m.Remove((A, B)))


def test_approval_binds_evidence_config_and_hand_edits(tmp_path):
    source = request()
    approved = m.preview(tmp_path, source).digest
    with pytest.raises(Conflict):
        m.apply(tmp_path, lambda: replace(source, evidence="changed"), approved)
    assert not list(tmp_path.iterdir())
    m.apply(tmp_path, source, approved)
    update = request(2)
    digest = m.preview(tmp_path, update).digest
    (tmp_path / m.CONFIG).write_bytes(b"edited")
    with pytest.raises(Conflict):
        m.apply(tmp_path, update, digest)
    file = tmp_path / ".agents/modules/a/run"
    file.write_bytes(b"mine")
    with pytest.raises(Conflict):
        m.apply(tmp_path, update, m.preview(tmp_path, update).digest)
    assert file.read_bytes() == b"mine" and (tmp_path / m.CONFIG).read_bytes() == b"edited"


def test_b25_external_deletion_is_not_a_recovery_step(tmp_path):
    _crash(tmp_path, m.STATE)
    (tmp_path / ".agents/modules/a/run").unlink()
    with pytest.raises(Conflict):
        m.recover(tmp_path)
    assert (tmp_path / m.STATE).exists() and (tmp_path / m.LOCK).exists()


def test_b25_update_restores_existing_bytes_modes_timestamps_and_ide(tmp_path):
    source = request()
    m.apply(tmp_path, source, m.preview(tmp_path, source).digest)
    update = replace(request(2), config=b"WORK_SPACE=other\n", ides=("cursor",))
    plan = m.preview(tmp_path, update)

    def stop(name):
        if name == m.STATE:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        m.apply(tmp_path, update, plan.digest, checkpoint=stop)
    with pytest.raises(Conflict):
        m.read(tmp_path)
    assert m.recover(tmp_path)
    assert tx.snapshot(tmp_path, plan.baseline) == plan.baseline
    assert not (tmp_path / ".cursor").exists()


def test_legacy_schema_missing_record_and_lock_drift_block_writes(tmp_path):
    source = request()
    m.apply(tmp_path, source, m.preview(tmp_path, source).digest)
    state = m.read(tmp_path)
    for schema in (None, "2", True, 1, 3):
        (tmp_path / m.STATE).write_text(json.dumps(dict(state, schema=schema)))
        with pytest.raises(ValueError):
            m.preview(tmp_path, source)
    (tmp_path / m.STATE).write_text(json.dumps(state))
    (tmp_path / m.LOCK).write_bytes(b"{}")
    before = tx.snapshot(tmp_path, [m.LOCK, m.STATE])
    with pytest.raises(ValueError):
        m.preview(tmp_path, m.Remove((A,)))
    assert tx.snapshot(tmp_path, before) == before
    (tmp_path / m.LOCK).unlink()
    with pytest.raises(ValueError):
        m.preview(tmp_path, source)

if __name__ == "__main__":
    unittest.main()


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
