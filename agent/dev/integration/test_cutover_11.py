"""任务 11：升级与回退。

单包升级不改知识库发布标记，也不改四层 DESIGN.md 的 version。
复制、第二包写入、锁更新失败时，目标字节与清单摘要回到写入前。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from support import bash5 as _shared_bash5, python as _shared_python


REPO = Path(__file__).resolve().parents[3]
SRC = REPO / "agent" / "modules" / "platform" / "distribution" / "src"
APPLY_SH = REPO / "agent" / "dev" / "tooling" / "upgrade-cli" / "lib" / "apply.sh"
SOURCE_SH = REPO / "agent" / "dev" / "tooling" / "upgrade-cli" / "lib" / "source.sh"
UPGRADE_SH = REPO / "agent" / "dev" / "tooling" / "upgrade-cli" / "docs-upgrade.sh"
sys.path.insert(0, str(SRC))

from packages import PackageResolveError, resolve_packages  # noqa: E402


PUBLISH_MARKER = "docs-publish: version 2026.12.15"
LAYERS = ("application", "system", "solution", "company")


def _bash5() -> str:
    return _shared_bash5()

def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _manifest(name: str, version: str, dependencies: dict[str, str] | None = None, kind: str = "module") -> str:
    lines = [f"kind: {kind}", f"name: {name}", f'version: "{version}"', "dependencies:"]
    if dependencies:
        for dep, constraint in dependencies.items():
            lines.append(f'  {dep}: "{constraint}"')
    return "\n".join(lines) + "\n"


def _design(layer: str) -> str:
    return f"version: 2026.12.15\nlayer: {layer}\n"


def _snapshot(root: Path) -> dict[str, object]:
    files: dict[str, object] = {}
    dirs: list[str] = []
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.is_symlink():
            files[rel] = ("symlink", os.readlink(path))
        elif path.is_dir():
            dirs.append(rel)
        elif path.is_file():
            files[rel] = path.read_bytes()
    return {"dirs": dirs, "files": files}


def _mtime(path: Path) -> int:
    return path.stat().st_mtime_ns


class Cutover11Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="cutover-11-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.bash = _bash5()

    def write(self, relative: str, body: str) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8", newline="\n")
        return path

    def write_manifest(self, directory: str, body: str) -> Path:
        return self.write(f"{directory}/manifest.yaml", body)

    def plant_designs(self, root: Path) -> None:
        for layer in LAYERS:
            path = root / layer / "DESIGN.md"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(_design(layer), encoding="utf-8", newline="\n")

    def assert_designs_unchanged(self, root: Path) -> None:
        for layer in LAYERS:
            text = (root / layer / "DESIGN.md").read_text(encoding="utf-8")
            self.assertIn("version: 2026.12.15\n", text)
            self.assertNotIn("2026.12.16", text)
            self.assertEqual(text, _design(layer))

    def load_upgrade_plan(self):
        upgrade_py = SRC / "upgrade.py"
        self.assertTrue(upgrade_py.is_file(), "缺少接口 upgrade_plan：upgrade.py 不存在")
        from upgrade import upgrade_plan

        return upgrade_plan

    def test_single_package_upgrade_keeps_publish_marker_and_design_version(self):
        manifests = self.root / "manifests"
        beta = _manifest("beta", "2026.12.15.1")
        beta_path = manifests / "beta" / "manifest.yaml"
        beta_path.parent.mkdir(parents=True)
        beta_path.write_text(beta, encoding="utf-8", newline="\n")
        alpha = _manifest("alpha", "2026.12.16.1", {"beta": ">=2026.12.15.1,<2027.01.01.1"})
        alpha_path = manifests / "alpha" / "manifest.yaml"
        alpha_path.parent.mkdir(parents=True)
        alpha_path.write_text(alpha, encoding="utf-8", newline="\n")
        self.plant_designs(manifests)
        beta_digest = _sha(beta_path.read_bytes())
        installed = {
            "packages": {
                "alpha": {"version": "2026.12.15.1", "digest": "0" * 64},
                "beta": {"version": "2026.12.15.01", "digest": beta_digest},
            },
            "publish_marker": PUBLISH_MARKER,
            "manifests": manifests,
        }
        preview = self.root / "preview"
        preview.mkdir()
        sentinel = preview / "keep.txt"
        sentinel.write_text("preview-root\n", encoding="utf-8", newline="\n")
        requested = {"roots": ["alpha"], "preview_root": str(preview)}
        before = _snapshot(self.root)
        upgrade_plan = self.load_upgrade_plan()
        plan = upgrade_plan(installed, requested)
        self.assertEqual(plan["publish_marker"], PUBLISH_MARKER)
        self.assertNotIn("2026.12.16.1", plan["publish_marker"])
        self.assertEqual(plan["packages"], resolve_packages(requested, manifests))
        self.assertEqual(plan["packages"], ["beta", "alpha"])
        names = [item["name"] for item in plan["changes"]]
        self.assertEqual(names, ["alpha"])
        alpha_change = plan["changes"][0]
        self.assertEqual(alpha_change["version"], "2026.12.16.1")
        self.assertEqual(alpha_change["digest"], _sha(alpha_path.read_bytes()))
        self.assertEqual(_snapshot(self.root), before)
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "preview-root\n")
        self.assert_designs_unchanged(manifests)

    def test_selected_higher_version_is_a_change(self):
        manifests = self.root / "manifests"
        low = self.write("manifests/beta-low/manifest.yaml", _manifest("beta", "2026.12.15.1"))
        high = self.write("manifests/beta-high/manifest.yaml", _manifest("beta", "2026.12.15.2"))
        alpha = self.write(
            "manifests/alpha/manifest.yaml",
            _manifest("alpha", "2026.12.16.1", {"beta": ">=2026.12.15.1,<2027.01.01.1"}),
        )
        self.plant_designs(manifests)
        installed = {
            "packages": {
                "beta": {"version": "2026.12.15.1", "digest": _sha(low.read_bytes())},
            },
            "publish_marker": PUBLISH_MARKER,
            "manifests": manifests,
        }
        before = _snapshot(self.root)
        upgrade_plan = self.load_upgrade_plan()
        plan = upgrade_plan(installed, ["alpha"])
        self.assertEqual(plan["publish_marker"], PUBLISH_MARKER)
        by_name = {item["name"]: item for item in plan["changes"]}
        self.assertEqual(set(by_name), {"beta", "alpha"})
        self.assertEqual(by_name["beta"]["version"], "2026.12.15.2")
        self.assertEqual(by_name["beta"]["digest"], _sha(high.read_bytes()))
        self.assertEqual(by_name["alpha"]["digest"], _sha(alpha.read_bytes()))
        self.assertEqual([item["name"] for item in plan["changes"]], ["beta", "alpha"])
        self.assertEqual(_snapshot(self.root), before)
        self.assert_designs_unchanged(manifests)

    def test_unresolved_graph_raises_and_writes_nothing(self):
        manifests = self.root / "manifests"
        self.write(
            "manifests/a/manifest.yaml",
            _manifest("A", "2026.12.15.1", {"B": ">=2026.12.01.1,<2027.01.01.1"}),
        )
        self.write(
            "manifests/b/manifest.yaml",
            _manifest("B", "2026.12.15.1", {"A": ">=2026.12.01.1,<2027.01.01.1"}),
        )
        self.plant_designs(manifests)
        installed = {
            "packages": {},
            "publish_marker": PUBLISH_MARKER,
            "manifests": manifests,
        }
        before = _snapshot(self.root)
        upgrade_plan = self.load_upgrade_plan()
        with self.assertRaises(PackageResolveError) as caught:
            upgrade_plan(installed, ["A"])
        self.assertEqual(caught.exception.chain, "A/B/A")
        self.assertEqual(str(caught.exception), "A/B/A")
        self.assertEqual(_snapshot(self.root), before)
        self.assert_designs_unchanged(manifests)

    def test_copy_inject_keeps_package_bytes_and_manifest_digest(self):
        target, before, mtimes = self._plant_switch_target()
        plan = self._plant_switch_plan()
        result = self._switch(target, plan, "copy")
        self.assertNotIn("MISSING", result.stderr)
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertEqual(_snapshot(target), before)
        self._assert_lock_matches_packages(target, {"alpha/payload.txt": b"alpha-old\n", "beta/payload.txt": b"beta-old\n"})
        self.assertEqual({path: _mtime(path) for path in mtimes}, mtimes)
        self.assert_designs_unchanged(target)

    def test_second_write_inject_restores_files_and_lock(self):
        target, before, _mtimes = self._plant_switch_target()
        plan = self._plant_switch_plan()
        result = self._switch(target, plan, "second-write")
        self.assertNotIn("MISSING", result.stderr)
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertEqual(_snapshot(target), before)
        self._assert_lock_matches_packages(target, {"alpha/payload.txt": b"alpha-old\n", "beta/payload.txt": b"beta-old\n"})
        self.assert_designs_unchanged(target)

    def test_failed_switch_preserves_external_edit_and_restores_other_package(self):
        target, _, _ = self._plant_switch_target()
        plan = self._plant_switch_plan()
        tools = self.root / "bin"
        tools.mkdir()
        copier = tools / "cp"
        copier.write_text("""#!/bin/sh
/bin/cp "$@" || exit 1
if [ "$2" = "$TARGET/beta/payload.txt" ] && grep -q beta-new "$2"; then
    echo external > "$TARGET/alpha/payload.txt"
fi
""")
        copier.chmod(0o755)
        entry = SRC.parent / "upgrade/cli/lib/apply.sh"
        result = self._bash('source "$1"; apply_package_switch "$2" "$3"',
                            entry, target, plan, env={
                                "PATH": f"{tools}:{os.environ['PATH']}",
                                "TARGET": str(target), "DOCS_UPGRADE_INJECT": "lock",
                                "TMPDIR": str(self.root),
                            })
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((target / "alpha/payload.txt").read_text(), "external\n")
        self.assertEqual((target / "beta/payload.txt").read_text(), "beta-old\n")
        self.assertIn("冲突", result.stderr)
        self.assertIn("alpha/payload.txt", result.stderr)
        self.assertNotIn("已恢复", result.stderr)

    def test_lock_inject_restores_files_and_lock_digest(self):
        target, before, _mtimes = self._plant_switch_target()
        plan = self._plant_switch_plan()
        result = self._switch(target, plan, "lock")
        self.assertNotIn("MISSING", result.stderr)
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertEqual(_snapshot(target), before)
        lock_sha = _sha((target / "manifest.lock").read_bytes())
        self.assertEqual(lock_sha, _sha(before["files"]["manifest.lock"]))
        self._assert_lock_matches_packages(target, {"alpha/payload.txt": b"alpha-old\n", "beta/payload.txt": b"beta-old\n"})
        self.assert_designs_unchanged(target)

    def test_verified_switch_replaces_packages_without_touching_design_version(self):
        target, before, _mtimes = self._plant_switch_target()
        plan = self._plant_switch_plan()
        result = self._switch(target, plan, None)
        self.assertNotIn("MISSING", result.stderr)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertEqual((target / "alpha" / "payload.txt").read_bytes(), b"alpha-new\n")
        self.assertEqual((target / "beta" / "payload.txt").read_bytes(), b"beta-new\n")
        self.assertEqual((target / "manifest.lock").read_bytes(), (plan / "manifest.lock").read_bytes())
        self._assert_lock_matches_packages(target, {"alpha/payload.txt": b"alpha-new\n", "beta/payload.txt": b"beta-new\n"})
        self.assertNotEqual(_snapshot(target), before)
        self.assert_designs_unchanged(target)
        for layer in LAYERS:
            self.assertEqual(before["files"][f"{layer}/DESIGN.md"], (target / layer / "DESIGN.md").read_bytes())

    def test_digest_mismatch_does_not_replace_targets(self):
        target, before, mtimes = self._plant_switch_target()
        plan = self._plant_switch_plan()
        order = (plan / "order").read_text(encoding="utf-8").replace(
            _sha(b"alpha-new\n"),
            "f" * 64,
        )
        (plan / "order").write_text(order, encoding="utf-8", newline="\n")
        result = self._switch(target, plan, None)
        self.assertNotIn("MISSING", result.stderr)
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertEqual(_snapshot(target), before)
        self.assertEqual({path: _mtime(path) for path in mtimes}, mtimes)
        self.assert_designs_unchanged(target)

    def test_source_plan_keeps_marker_and_does_not_publish(self):
        manifests = self._write_catalog()
        beta_digest = _sha((manifests / "beta" / "manifest.yaml").read_bytes())
        installed = {
            "packages": {
                "alpha": {"version": "2026.12.15.1", "digest": "0" * 64},
                "beta": {"version": "2026.12.15.1", "digest": beta_digest},
            },
            "publish_marker": PUBLISH_MARKER,
            "manifests": str(manifests),
        }
        kb = self.root / "kb"
        self.plant_designs(kb)
        self._commit_kb(kb)
        log_before = self._git_log(kb)
        design_before = _snapshot(kb)
        installed_file = self.write("installed.json", json.dumps(installed))
        requested_file = self.write("requested.json", json.dumps(["alpha"]))
        script = textwrap.dedent(
            """\
            set -euo pipefail
            error() { printf '%s\\n' "$*" >&2; exit 1; }
            info() { :; }
            warn() { :; }
            source "$1"
            if ! declare -F resolve_package_upgrade_plan >/dev/null; then
              printf '%s\\n' 'MISSING resolve_package_upgrade_plan' >&2
              exit 2
            fi
            export DOCS_UPGRADE_PACKAGE_PLAN_INSTALLED="$2"
            export DOCS_UPGRADE_PACKAGE_PLAN_REQUESTED="$3"
            resolve_meta_tree "$4" ""
            """
        )
        result = self._bash(script, SOURCE_SH, installed_file, requested_file, kb)
        self.assertNotIn("MISSING", result.stderr)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        plan = json.loads(result.stdout)
        self.assertEqual(plan["publish_marker"], PUBLISH_MARKER)
        self.assertEqual([item["name"] for item in plan["changes"]], ["alpha"])
        self.assertEqual(self._git_log(kb), log_before)
        self.assertNotIn("docs-publish: version 2026.12.16", self._git_log(kb))
        self.assertEqual(_snapshot(kb), design_before)
        self.assert_designs_unchanged(kb)

    def test_package_plan_without_module_keeps_shell_path(self):
        skill_lib = self.root / "agents" / "dev" / "tooling" / "upgrade-cli" / "lib"
        skill_lib.mkdir(parents=True)
        shutil.copyfile(SRC.parent / "upgrade/cli/lib/source.sh", skill_lib / "source.sh")
        kb = self.root / "kb"
        self.plant_designs(kb)
        before = _snapshot(kb)
        installed_file = self.write("installed.json", "{}")
        requested_file = self.write("requested.json", "[]")
        script = textwrap.dedent(
            """\
            set -euo pipefail
            error() { printf '%s\\n' "$*" >&2; exit 1; }
            info() { :; }
            warn() { :; }
            source "$1"
            export DOCS_UPGRADE_PACKAGE_PLAN_INSTALLED="$2"
            export DOCS_UPGRADE_PACKAGE_PLAN_REQUESTED="$3"
            resolve_meta_tree "$4" ""
            """
        )
        result = self._bash(script, skill_lib / "source.sh", installed_file, requested_file, kb)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertEqual(result.stdout.strip(), "")
        self.assertEqual(_snapshot(kb), before)
        self.assert_designs_unchanged(kb)
        self.assertFalse((self.root / "agents" / "modules").exists())

    def test_backup_failure_with_second_write_keeps_original_bytes(self):
        target, before, _mtimes = self._plant_switch_target()
        plan = self._plant_switch_plan()
        blocked = target / "alpha" / "payload.txt"
        os.chmod(blocked, 0)
        try:
            result = self._switch(target, plan, "second-write")
        finally:
            os.chmod(blocked, 0o644)
        self.assertNotIn("MISSING", result.stderr)
        self.assertNotEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("备份失败，未写入目标", result.stderr)
        self.assertEqual(_snapshot(target), before)
        self.assertTrue(blocked.is_file())
        self.assertEqual(blocked.read_bytes(), b"alpha-old\n")
        self.assertEqual((target / "beta" / "payload.txt").read_bytes(), b"beta-old\n")
        self.assert_designs_unchanged(target)

    def test_lock_backup_failure_with_lock_inject_keeps_lock(self):
        target, before, _mtimes = self._plant_switch_target()
        plan = self._plant_switch_plan()
        lock = target / "manifest.lock"
        os.chmod(lock, 0)
        try:
            result = self._switch(target, plan, "lock")
        finally:
            os.chmod(lock, 0o644)
        self.assertNotIn("MISSING", result.stderr)
        self.assertNotEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("锁备份失败，未写入目标", result.stderr)
        self.assertEqual(_snapshot(target), before)
        self.assertEqual(lock.read_bytes(), before["files"]["manifest.lock"])
        self.assert_designs_unchanged(target)

    def test_restore_keeps_existing_file_when_backup_missing_and_deletes_only_new_paths(self):
        target = self.root / "restore-target"
        (target / "alpha").mkdir(parents=True)
        kept = target / "alpha" / "payload.txt"
        kept.write_bytes(b"still-here\n")
        created = target / "beta" / "payload.txt"
        created.parent.mkdir(parents=True)
        created.write_bytes(b"new-file\n")
        (target / "manifest.lock").write_bytes(b"original-lock\n")
        backup = self.root / "restore-backup"
        (backup / "files").mkdir(parents=True)
        (backup / "rels.txt").write_text("alpha/payload.txt\nbeta/payload.txt\n", encoding="utf-8", newline="\n")
        (backup / "existed.txt").write_text("alpha/payload.txt\nmanifest.lock\n", encoding="utf-8", newline="\n")
        (backup / "created.txt").write_text("beta/payload.txt\n", encoding="utf-8", newline="\n")
        script = textwrap.dedent(
            """\
            set -euo pipefail
            source "$1"
            set +e
            _apply_package_restore "$2" "$3"
            status=$?
            set -e
            exit "$status"
            """
        )
        result = self._bash(script, APPLY_SH, target, backup)
        self.assertNotEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("备份缺失，保留原文件", result.stderr)
        self.assertIn("锁备份缺失，保留原锁", result.stderr)
        self.assertEqual(kept.read_bytes(), b"still-here\n")
        self.assertEqual((target / "manifest.lock").read_bytes(), b"original-lock\n")
        self.assertFalse(created.exists())

    def test_isolated_compat_diagnostic_matches_legacy(self):
        agent = self.root / "agent"
        shutil.copytree(REPO / "agent/modules", agent / "modules",
                        ignore=shutil.ignore_patterns("tests", "dev", "__pycache__"))
        tools = REPO / "agent/dev/tooling/tools"
        validation = agent / "modules/knowledge/instance/cli/scripts/knowledge_validation"
        if not validation.exists():
            shutil.copytree(tools / "knowledge_validation", validation)
        doc = self.root / "project/docs"
        doc.mkdir(parents=True)
        def diagnostic(entry):
            return subprocess.run([sys.executable, "-B", str(entry), "--doc", str(doc),
                                   "--diagnostic"], capture_output=True, text=True, cwd=doc)
        result = diagnostic(agent / "modules/platform/distribution/upgrade/upgrade-compat.py")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(json.loads(result.stdout)["can_advance_version"])
        legacy = diagnostic(tools / "upgrade-compat.py")
        self.assertEqual(legacy.returncode, 0, legacy.stderr)
        self.assertEqual(json.loads(legacy.stdout)["status"], json.loads(result.stdout)["status"])

    def test_package_plan_entry_stops_before_scan_and_apply(self):
        manifests = self._write_catalog()
        beta_digest = _sha((manifests / "beta" / "manifest.yaml").read_bytes())
        installed = {
            "packages": {
                "alpha": {"version": "2026.12.15.1", "digest": "0" * 64},
                "beta": {"version": "2026.12.15.1", "digest": beta_digest},
            },
            "publish_marker": PUBLISH_MARKER,
            "manifests": str(manifests),
        }
        installed_file = self.write("entry-installed.json", json.dumps(installed))
        requested_file = self.write("entry-requested.json", json.dumps(["alpha"]))
        workspace = self.root / "workspace"
        project = workspace / "project"
        docs = project / "docs"
        docs.mkdir(parents=True)
        (docs / "DESIGN.md").write_text("version: 2026.12.15\n", encoding="utf-8", newline="\n")
        (docs / "keep.txt").write_text("keep\n", encoding="utf-8", newline="\n")
        agent = workspace / "agent-home" / ".agents"
        agent.mkdir(parents=True)
        (agent / "configs").write_text(f"WORK_SPACE={workspace}\n", encoding="utf-8", newline="\n")
        (project / ".docsconfig").write_text(
            "\n".join(
                [
                    "REPO_DIR=project",
                    "DOC_DIR=docs",
                    f"AGENT_ROOT={workspace / 'agent-home'}",
                    "AGENT_DIR=.agents",
                    "KNOWLEDGE_TYPE=application",
                    "",
                ]
            ),
            encoding="utf-8",
            newline="\n",
        )
        meta = workspace / "meta-placeholder"
        meta.mkdir()
        before = _snapshot(docs)
        result = self._run_upgrade(project, meta, installed_file, requested_file)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        isolated = self.root / "isolated"
        shutil.copytree(REPO / "agent/modules", isolated / "modules",
                        ignore=shutil.ignore_patterns("tests", "dev", "__pycache__"))
        # 安装只带领域包，不带旧版发行兼容加载器。
        (isolated / "modules/platform/distribution/src").rename(self.root / "legacy-src")
        entry = isolated / "modules/platform/distribution/upgrade/cli/docs-upgrade.sh"
        preview = self._run_upgrade(project, meta, installed_file, requested_file, entry)
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertEqual(preview.stdout, result.stdout)
        plan = json.loads(result.stdout)
        self.assertEqual(plan["publish_marker"], PUBLISH_MARKER)
        self.assertNotIn("元库缺少模板目录", result.stderr)
        self.assertNotIn("分批计划", result.stdout)
        self.assertNotIn("结构源", result.stderr)
        self.assertEqual(_snapshot(docs), before)
        self.assertFalse((project / ".docs-init").exists())

        switch = self.root / "switch"
        switch.mkdir()
        (switch / "files").mkdir()
        updated = dict(installed, packages=dict(installed["packages"]))
        for change in plan["changes"]:
            updated["packages"][change["name"]] = change
        payload = json.dumps(updated).encode()
        (switch / "files" / installed_file.name).write_bytes(payload)
        (switch / "order").write_text(f"{installed_file.name}\t{_sha(payload)}\n")
        (switch / "manifest.lock").write_text(json.dumps(plan))
        applied = self._bash('source "$1"; apply_package_switch "$2" "$3"',
                             entry.parent / "lib/apply.sh", self.root, switch)
        self.assertEqual(applied.returncode, 0, applied.stderr)
        after = self._run_upgrade(project, meta, installed_file, requested_file, entry)
        self.assertEqual(after.returncode, 0, after.stderr)
        self.assertEqual(json.loads(after.stdout)["changes"], [])
        self.assertEqual(_snapshot(docs), before)

        (entry.parents[1] / "__init__.py").rename(self.root / "hidden-api")
        missing = self._run_upgrade(project, meta, installed_file, requested_file, entry)
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("missing required export", missing.stderr)

    def _write_catalog(self) -> Path:
        manifests = self.root / "catalog"
        (manifests / "beta").mkdir(parents=True)
        (manifests / "alpha").mkdir(parents=True)
        (manifests / "beta" / "manifest.yaml").write_text(_manifest("beta", "2026.12.15.1"), encoding="utf-8", newline="\n")
        (manifests / "alpha" / "manifest.yaml").write_text(
            _manifest("alpha", "2026.12.16.1", {"beta": ">=2026.12.15.1,<2027.01.01.1"}),
            encoding="utf-8",
            newline="\n",
        )
        return manifests

    def _plant_switch_target(self) -> tuple[Path, dict[str, object], dict[Path, int]]:
        target = self.root / "target"
        alpha = b"alpha-old\n"
        beta = b"beta-old\n"
        (target / "alpha").mkdir(parents=True)
        (target / "beta").mkdir(parents=True)
        (target / "alpha" / "payload.txt").write_bytes(alpha)
        (target / "beta" / "payload.txt").write_bytes(beta)
        lock = "\n".join(
            [
                "packages:",
                "  - kind: module",
                "    name: alpha",
                '    version: "2026.12.15.1"',
                f'    digest: "{_sha(alpha)}"',
                "  - kind: module",
                "    name: beta",
                '    version: "2026.12.15.1"',
                f'    digest: "{_sha(beta)}"',
                "",
            ]
        )
        (target / "manifest.lock").write_text(lock, encoding="utf-8", newline="\n")
        self.plant_designs(target)
        watched = [
            target / "alpha" / "payload.txt",
            target / "beta" / "payload.txt",
            target / "manifest.lock",
            *[target / layer / "DESIGN.md" for layer in LAYERS],
        ]
        return target, _snapshot(target), {path: _mtime(path) for path in watched}

    def _plant_switch_plan(self) -> Path:
        plan = self.root / "plan"
        alpha = b"alpha-new\n"
        beta = b"beta-new\n"
        for rel, body in (("alpha/payload.txt", alpha), ("beta/payload.txt", beta)):
            path = plan / "files" / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
        order = f"alpha/payload.txt\t{_sha(alpha)}\nbeta/payload.txt\t{_sha(beta)}\n"
        (plan / "order").write_text(order, encoding="utf-8", newline="\n")
        lock = "\n".join(
            [
                "packages:",
                "  - kind: module",
                "    name: alpha",
                '    version: "2026.12.16.1"',
                f'    digest: "{_sha(alpha)}"',
                "  - kind: module",
                "    name: beta",
                '    version: "2026.12.15.2"',
                f'    digest: "{_sha(beta)}"',
                "",
            ]
        )
        (plan / "manifest.lock").write_text(lock, encoding="utf-8", newline="\n")
        return plan

    def _assert_lock_matches_packages(self, target: Path, files: dict[str, bytes]) -> None:
        text = (target / "manifest.lock").read_text(encoding="utf-8")
        for rel, body in files.items():
            self.assertEqual((target / rel).read_bytes(), body)
            self.assertIn(_sha(body), text)

    def _switch(self, target: Path, plan: Path, inject: str | None) -> subprocess.CompletedProcess[str]:
        script = textwrap.dedent(
            """\
            set -euo pipefail
            source "$1"
            if ! declare -F apply_package_switch >/dev/null; then
              printf '%s\\n' 'MISSING apply_package_switch' >&2
              exit 2
            fi
            apply_package_switch "$2" "$3"
            """
        )
        extra = {}
        if inject is not None:
            extra["DOCS_UPGRADE_INJECT"] = inject
        else:
            extra["DOCS_UPGRADE_INJECT"] = ""
        return self._bash(script, APPLY_SH, target, plan, env=extra)

    def _run_upgrade(
        self,
        project: Path,
        meta: Path,
        installed_file: Path,
        requested_file: Path,
        entry: Path = UPGRADE_SH,
    ) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env.update(
            {
                "PYTHONDONTWRITEBYTECODE": "1",
                "HOME": str(self.root / "home"),
                "DOCS_UPGRADE_PACKAGE_PLAN_INSTALLED": str(installed_file),
                "DOCS_UPGRADE_PACKAGE_PLAN_REQUESTED": str(requested_file),
            }
        )
        return subprocess.run(
            [self.bash, str(entry), "--apply-scaffold", "--batch", "root", "--meta-path", str(meta)],
            cwd=project,
            capture_output=True,
            text=True,
            env=env,
        )

    def _bash(self, body: str, *args: Path, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        run_env = os.environ.copy()
        run_env["PYTHONDONTWRITEBYTECODE"] = "1"
        if env:
            run_env.update(env)
        return subprocess.run(
            [self.bash, "-c", body, "bash", *[str(arg) for arg in args]],
            capture_output=True,
            text=True,
            env=run_env,
        )

    def _commit_kb(self, kb: Path) -> None:
        env = os.environ.copy()
        env.update(
            {
                "GIT_AUTHOR_NAME": "cutover",
                "GIT_AUTHOR_EMAIL": "cutover@example.com",
                "GIT_COMMITTER_NAME": "cutover",
                "GIT_COMMITTER_EMAIL": "cutover@example.com",
            }
        )
        subprocess.run(["git", "init", "-q"], cwd=kb, check=True, env=env)
        subprocess.run(["git", "add", "."], cwd=kb, check=True, env=env)
        subprocess.run(
            ["git", "-c", "user.name=cutover", "-c", "user.email=cutover@example.com", "commit", "-qm", "baseline"],
            cwd=kb,
            check=True,
            env=env,
        )

    def _git_log(self, kb: Path) -> str:
        result = subprocess.run(
            ["git", "-C", str(kb), "log", "--format=%s"],
            check=True,
            capture_output=True,
            text=True,
        )
        return result.stdout
