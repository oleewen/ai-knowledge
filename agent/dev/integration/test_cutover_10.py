"""任务 10：技能与研发分发。

安装校验是门禁。单独安装 knowledge/instance 不得带上图引擎。
默认可安装的技能入口留在安装根内，默认排除 agent-publish/kb-publish。
评测仍从技能源树读取 grader。缺依赖时不写文件。
"""
from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from support import bash5 as _shared_bash5, python as _shared_python


REPO = Path(__file__).resolve().parents[3]
INSTALLER = REPO / "agent" / "skills" / "agent-install" / "scripts" / "agent-install.sh"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from installed import verify_install  # noqa: E402


SKILLS = (
    "agent-install",
    "agent-publish",
    "agent-remove",
    "agent-repair",
    "agent-upgrade",
    "doc-merge",
    "doc-review",
    "doc-revise",
    "doc-simplify",
    "kb-install",
    "kb-link",
    "kb-publish",
    "kb-reset",
    "kb-upgrade",
    "kn-agent",
    "kn-archive",
    "kn-build",
    "kn-distill",
    "kn-extract",
    "kn-index",
    "kn-ontology",
    "kn-review",
    "kn-tag",
    "sdx-analysis",
    "sdx-architecture",
    "sdx-decision",
    "sdx-design",
    "sdx-domain-division",
    "sdx-srs",
    "sdx-fsd",
    "sdx-prd",
    "sdx-review",
    "sdx-solution",
    "sdx-test",
)


# Ticket 01：默认安装跳过发布技能，不再把它们当作默认可达入口。
DEFAULT_EXCLUDED_SKILLS = {"agent-publish", "kb-publish"}
DEFAULT_INSTALLED_SKILLS = tuple(name for name in SKILLS if name not in DEFAULT_EXCLUDED_SKILLS)


def _bash5() -> str:
    return _shared_bash5()

def _manifest(kind: str, name: str, dependencies: dict[str, str] | None = None, include: list[str] | None = None) -> str:
    lines = [f"kind: {kind}", f"name: {name}", 'version: "2026.12.16.1"']
    if dependencies is not None:
        lines.append("dependencies:")
        for key, value in dependencies.items():
            lines.append(f'  "{key}": "{value}"')
    if include is not None:
        lines.append("distribution:")
        lines.append("  include:")
        for item in include:
            lines.append(f"    - {item}")
    return "\n".join(lines) + "\n"


def _snapshot(root: Path) -> list[tuple[str, bytes]]:
    files: list[tuple[str, bytes]] = []
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.is_symlink():
            files.append((rel, b"link:" + os.readlink(path).encode()))
        elif path.is_file():
            files.append((rel, path.read_bytes()))
    return files


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


class Cutover10Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="cutover-10-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_missing_dependency_writes_nothing(self):
        """求解失败时返回说明，目标目录里的标记字节保持不变，且不新增文件。"""
        source = self.root / "source"
        _write(
            source / "agent" / "modules" / "needs-base" / "manifest.yaml",
            _manifest("module", "needs-base", {"missing-base": "*"}, ["src/"]),
        )
        _write(source / "agent" / "modules" / "needs-base" / "src" / "marker.py", "value = 1\n")
        _write(source / "agent" / "skills" / ".keep", "")
        target = self.root / "target"
        marker = target / "MARKER"
        _write(marker, "keep-me\n")
        before = _snapshot(target)
        source_before = _snapshot(source)
        problems = verify_install(source, ["needs-base"])
        self.assertIsInstance(problems, list)
        self.assertTrue(problems)
        self.assertTrue(all(isinstance(item, str) and item for item in problems))
        self.assertTrue(any("missing-base" in item for item in problems))
        self.assertEqual(_snapshot(target), before)
        self.assertEqual(_snapshot(source), source_before)

        home = self.root / "home"
        store = home / ".agents"
        _write(store / "MARKER", "keep-me\n")
        store_before = _snapshot(store)
        result = self._install(source, home, packages="needs-base", resolve_hook="1")
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertEqual(_snapshot(store), store_before)
        self.assertEqual(_snapshot(source), source_before)
        self.assertEqual(marker.read_bytes(), b"keep-me\n")

    def test_instance_install_omits_engine_and_keeps_skill_entries(self):
        """只请求实例时安装树没有引擎，身份加载不导入引擎，默认可安装技能仍在安装根内，发布技能默认排除。"""
        source = self._source_with_instance_and_skills()
        problems = verify_install(source, ["knowledge/instance"])
        self.assertEqual(problems, [])

        home = self.root / "home"
        result = self._install(source, home, packages="knowledge/instance")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        store = home / ".agents"
        installed = [path.relative_to(store).as_posix() for path in store.rglob("*")]
        self.assertFalse(any("ontology/engine" in path for path in installed))
        self.assertTrue((store / "modules" / "knowledge" / "instance" / "src" / "identity.py").is_file())
        self.assertTrue((store / "modules" / "knowledge" / "ontology" / "model" / "src" / "loader.py").is_file())
        self.assertFalse((store / "modules" / "knowledge" / "instance" / "engine-note.txt").exists())
        self._assert_identity_does_not_import_engine(store / "modules" / "knowledge" / "instance" / "src" / "identity.py")
        self.assertFalse((store / "skills").exists())
        result = self._install(source, home, packages="")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertFalse((store / "modules/knowledge/ontology/engine").exists())
        for name in DEFAULT_INSTALLED_SKILLS:
            skill = store / "skills" / name / "SKILL.md"
            self.assertTrue(skill.is_file(), name)
            resolved = skill.resolve()
            self.assertTrue(str(resolved).startswith(str(store.resolve()) + os.sep), resolved)
            self.assertFalse((store / "skills" / name / "agents" / "grader.md").exists())
            self.assertFalse((source / "agent" / "skills" / name / "agents" / "grader.md").exists())
        for name in DEFAULT_EXCLUDED_SKILLS:
            self.assertFalse((store / "skills" / name).exists(), name)
            self.assertFalse((store / "skills" / name).is_symlink(), name)
            self.assertFalse((home / ".codex" / "skills" / name).exists(), name)
            self.assertFalse((home / ".codex" / "skills" / name).is_symlink(), name)
        self.assertFalse((store / "skills" / "kn-agent" / "notes.txt").exists())
        self.assertTrue((store / "skills" / "agent-upgrade" / "notes.txt").is_file())
        self.assertFalse((source / "agent" / "skills" / "kn-agent" / "agents" / "grader.md").exists())

    def test_engine_dependency_or_import_is_reported(self):
        """安装闭包带上引擎，或身份模块导入引擎时，问题列表要说明。"""
        source = self._source_with_instance_and_skills()
        _write(
            source / "agent" / "modules" / "knowledge" / "instance" / "manifest.yaml",
            _manifest(
                "module",
                "knowledge/instance",
                {"knowledge/ontology/engine": "*"},
                ["src/"],
            ),
        )
        problems = verify_install(source, ["knowledge/instance"])
        self.assertTrue(any("ontology/engine" in item or "引擎" in item for item in problems))

        clean = self._source_with_instance_and_skills(suffix="-import")
        _write(
            clean / "agent" / "modules" / "knowledge" / "instance" / "src" / "identity.py",
            "import importlib.util\n"
            "from pathlib import Path\n"
            "engine = Path(__file__).resolve().parents[2] / 'ontology' / 'engine' / 'src' / 'graph.py'\n"
            "spec = importlib.util.spec_from_file_location('engine_graph', engine)\n"
            "module = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(module)\n",
        )
        imported = verify_install(clean, ["knowledge/instance"])
        self.assertTrue(any("ontology/engine" in item or "引擎" in item for item in imported))

    def test_skill_entrypoint_must_resolve_inside_root(self):
        """技能入口解析后如果离开安装根，校验要指出该技能。"""
        source = self._source_with_instance_and_skills()
        outside = self.root / "outside.md"
        outside.write_text("# outside\n", encoding="utf-8")
        link = source / "agent" / "skills" / "kn-tag" / "SKILL.md"
        link.unlink()
        link.symlink_to(outside)
        problems = verify_install(source, ["knowledge/instance"])
        self.assertTrue(any("kn-tag" in item for item in problems))

    def test_retired_skill_graders_are_absent_from_source_tree(self):
        """模型评分角色已退役，不再留在真实技能源树。"""
        for name in SKILLS:
            grader = REPO / "agent" / "skills" / name / "agents" / "grader.md"
            self.assertFalse(grader.exists(), grader)

    def test_include_drops_named_dev_files_and_removes_stale_grader(self):
        """include 点名 tests、evals 或 grader.md 时安装树仍没有这些字节，目标里的旧 grader 也会被删掉。"""
        source = self.root / "source"
        skill = source / "agent" / "skills" / "kn-agent"
        _write(skill / "SKILL.md", "# kn-agent\n")
        _write(skill / "agents" / "grader.md", "grade-secret\n")
        _write(skill / "agents" / "openai.yaml", "name: demo\n")
        _write(skill / "tests" / "case.sh", "secret-test-bytes\n")
        _write(skill / "evals" / "evals.json", "secret-eval-bytes\n")
        _write(skill / "scripts" / "run.sh", "echo ok\n")
        _write(
            skill / "manifest.yaml",
            _manifest(
                "skill",
                "kn-agent",
                {},
                ["SKILL.md", "scripts/", "agents/grader.md", "tests/", "evals/", "agents/"],
            ),
        )
        home = self.root / "home"
        store = home / ".agents"
        installed = store / "skills" / "kn-agent"
        _write(installed / "agents" / "grader.md", "stale-grader-bytes\n")
        _write(installed / "tests" / "old.sh", "old-test-bytes\n")
        _write(installed / "notes.txt", "stale-note-bytes\n")
        source_before = _snapshot(source)
        result = self._install(source, home, packages="")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertEqual(_snapshot(source), source_before)
        self.assertEqual((skill / "agents" / "grader.md").read_text(encoding="utf-8"), "grade-secret\n")
        self.assertTrue((installed / "SKILL.md").is_file())
        self.assertTrue((installed / "scripts" / "run.sh").is_file())
        self.assertTrue((installed / "agents" / "openai.yaml").is_file())
        self.assertFalse((installed / "agents" / "grader.md").exists())
        self.assertFalse((installed / "tests").exists())
        self.assertFalse((installed / "evals").exists())
        self.assertFalse((installed / "notes.txt").exists())
        blob = b"".join(
            path.read_bytes()
            for path in store.rglob("*")
            if path.is_file() and not path.is_symlink()
        )
        for secret in (
            b"grade-secret",
            b"stale-grader-bytes",
            b"secret-test-bytes",
            b"secret-eval-bytes",
            b"old-test-bytes",
            b"stale-note-bytes",
        ):
            self.assertNotIn(secret, blob)

    def _source_with_instance_and_skills(self, suffix: str = "") -> Path:
        source = self.root / f"source{suffix}"
        _write(
            source / "agent" / "modules" / "knowledge" / "ontology" / "model" / "manifest.yaml",
            _manifest("module", "knowledge/ontology/model", {}, ["src/"]),
        )
        _write(
            source / "agent" / "modules" / "knowledge" / "ontology" / "model" / "src" / "loader.py",
            "def load_model(path, expected_sha256):\n    return {}\n",
        )
        _write(
            source / "agent" / "modules" / "knowledge" / "ontology" / "engine" / "manifest.yaml",
            _manifest("module", "knowledge/ontology/engine", {"knowledge/ontology/model": "*"}, ["src/"]),
        )
        _write(
            source / "agent" / "modules" / "knowledge" / "ontology" / "engine" / "src" / "graph.py",
            "ENGINE = True\n",
        )
        _write(
            source / "agent" / "modules" / "knowledge" / "instance" / "manifest.yaml",
            _manifest("module", "knowledge/instance", {"knowledge/ontology/model": "*"}, ["src/"]),
        )
        _write(
            source / "agent" / "modules" / "knowledge" / "instance" / "src" / "identity.py",
            "def identity(entity, host) -> str:\n    return f'{host}/{entity}'\n",
        )
        _write(
            source / "agent" / "modules" / "knowledge" / "instance" / "engine-note.txt",
            "not runtime\n",
        )
        for name in SKILLS:
            skill = source / "agent" / "skills" / name
            _write(skill / "SKILL.md", f"# {name}\n")
            _write(skill / "agents" / "openai.yaml", "name: demo\n")
            _write(skill / "scripts" / "run.sh", "#!/usr/bin/env bash\n")
            _write(skill / "references" / "note.md", "note\n")
            _write(skill / "tests" / "test.sh", "#!/usr/bin/env bash\n")
            _write(skill / "evals" / "evals.json", "{}\n")
            if name != "agent-upgrade":
                _write(
                    skill / "manifest.yaml",
                    _manifest("skill", name, {}, ["SKILL.md", "scripts/", "agents/", "references/"]),
                )
            else:
                _write(skill / "notes.txt", "legacy-copy\n")
        _write(source / "agent" / "skills" / "kn-agent" / "notes.txt", "include-hides-me\n")
        return source

    def _install(self, source: Path, home: Path, packages: str, resolve_hook: str = "0") -> subprocess.CompletedProcess[str]:
        workspace = home / "workspaces"
        workspace.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy()
        env.update(
            {
                "HOME": str(home),
                "AGENT_INSTALL_PACKAGES": packages,
                "AGENT_INSTALL_RESOLVE_PACKAGES": resolve_hook,
                "PYTHONDONTWRITEBYTECODE": "1",
            }
        )
        return subprocess.run(
            [
                _bash5(),
                str(INSTALLER),
                "--meta",
                str(source),
                "--scope=m" if packages else "--scope=s",
                "--agents=cursor",
                "--workspace",
                str(workspace),
                "--target",
                str(home),
            ],
            capture_output=True,
            text=True,
            env=env,
        )

    def _assert_identity_does_not_import_engine(self, identity: Path) -> None:
        before = set(sys.modules)
        spec = importlib.util.spec_from_file_location("installed_identity_cutover_10", identity)
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        loaded = [module, *sys.modules.values()]
        for item in loaded:
            if item is not module and getattr(item, "__name__", None) in before:
                continue
            file = str(getattr(item, "__file__", "") or "").replace("\\", "/")
            self.assertNotIn("ontology/engine", file)
            if item is module:
                for value in vars(module).values():
                    nested = str(getattr(value, "__file__", "") or "").replace("\\", "/")
                    self.assertNotIn("ontology/engine", nested)


if __name__ == "__main__":
    unittest.main()
