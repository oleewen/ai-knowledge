"""安装结果校验。

verify_install 只报告问题，不写文件。依赖顺序交给 resolve_packages。
求解失败立即返回，不另写解析器。
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import yaml


DISTRIBUTION = Path(__file__).resolve().parents[2] / "modules" / "platform" / "distribution" / "src"
if str(DISTRIBUTION) not in sys.path:
    sys.path.insert(0, str(DISTRIBUTION))

from packages import PackageResolveError, resolve_packages  # noqa: E402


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
    "sdx-feature",
    "sdx-function-spec",
    "sdx-prd",
    "sdx-review",
    "sdx-solution",
    "sdx-test",
)

_DEV_PARTS = {
    "tests",
    "evals",
    "__pycache__",
    ".pytest_cache",
    ".hypothesis",
    ".DS_Store",
    "test-core.sh",
    "grader.md",
}
_README_NAMES = {"README", "README.md", "readme.md"}

_IMPORT_PROBE = """
import importlib.util
import sys
from pathlib import Path

sys.dont_write_bytecode = True
path = Path(sys.argv[1])
spec = importlib.util.spec_from_file_location("cutover_identity_probe", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
found = []

def consider(value):
    file = str(getattr(value, "__file__", "") or "").replace(chr(92), "/")
    if "ontology/engine" in file:
        found.append(file)

consider(module)
for loaded in list(sys.modules.values()):
    consider(loaded)
for value in list(vars(module).values()):
    consider(value)
sys.stdout.write(chr(10).join(found))
"""


def verify_install(root, packages) -> list[str]:
    """返回安装问题。空列表表示通过。本函数不创建、不修改文件。"""
    root_path = Path(root)
    requested = [str(item) for item in packages]
    try:
        order = resolve_packages(requested, root_path)
    except PackageResolveError as exc:
        return [f"依赖未解决: {exc.chain}"]
    except ValueError as exc:
        return [str(exc)]

    problems: list[str] = []
    if requested == ["knowledge/instance"]:
        problems.extend(_instance_problems(root_path, order))
    problems.extend(_skill_problems(root_path))
    return problems


def _instance_problems(root: Path, order: list[str]) -> list[str]:
    problems: list[str] = []
    packages = _load_packages(root)
    if "knowledge/ontology/engine" in order:
        problems.append("单独安装 knowledge/instance 时安装树含 ontology/engine")
    for name in order:
        located = packages.get(name)
        if located is None:
            problems.append(f"安装树缺少包: {name}")
            continue
        package_dir, data = located
        for path in _select(package_dir, _include(data)):
            resolved = path.resolve().as_posix()
            if "ontology/engine" in resolved:
                problems.append(f"安装树出现 ontology/engine: {resolved}")
    instance = packages.get("knowledge/instance")
    identity = instance[0] / "src" / "identity.py" if instance else None
    if identity is None or not identity.is_file():
        problems.append("无法加载实例身份")
    else:
        imported = _engine_import_problem(identity)
        if imported:
            problems.append(imported)
    return problems


def _engine_import_problem(identity: Path) -> str | None:
    text = identity.read_text(encoding="utf-8")
    if "ontology/engine" in text:
        return "加载实例身份时导入 ontology/engine"
    completed = subprocess.run(
        [sys.executable, "-B", "-c", _IMPORT_PROBE, str(identity)],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    if completed.returncode != 0:
        detail = completed.stderr.strip() or "实例身份无法加载"
        return f"加载实例身份失败: {detail}"
    if completed.stdout.strip():
        return "加载实例身份时导入 ontology/engine"
    return None


def _skill_problems(root: Path) -> list[str]:
    skill_root = _skill_root(root)
    problems: list[str] = []
    for name in SKILLS:
        if skill_root is None:
            problems.append(f"技能入口不可达: {name}")
            continue
        skill_dir = skill_root / name
        entry = skill_dir / "SKILL.md"
        if not entry.is_file():
            problems.append(f"技能入口不可达: {name}")
        elif not _inside(entry, root):
            problems.append(f"技能入口解析后不在安装根内: {name}")
        grader = skill_dir / "agents" / "grader.md"
        if not grader.is_file():
            problems.append(f"评测工具未找到 grader: {name}")
        elif not _inside(grader, root):
            problems.append(f"评测工具未找到 grader: {name}")
        for path in _projected_skill_files(skill_dir):
            if path.name == "grader.md":
                problems.append(f"运行安装纳入了 grader.md: {name}")
    return problems


def _skill_root(root: Path) -> Path | None:
    for candidate in (root / "agent" / "skills", root / "skills"):
        if candidate.is_dir():
            return candidate
    return None


def _inside(path: Path, root: Path) -> bool:
    resolved = path.resolve()
    base = root.resolve()
    return resolved == base or base in resolved.parents


def _load_packages(root: Path) -> dict[str, tuple[Path, dict]]:
    found: dict[str, tuple[Path, dict]] = {}
    for path in sorted(root.rglob("manifest.yaml")):
        if not path.is_file():
            continue
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if not isinstance(data, dict):
            continue
        name = str(data.get("name") or "")
        if name:
            found[name] = (path.parent, data)
    return found


def _include(data: dict):
    distribution = data.get("distribution")
    if not isinstance(distribution, dict) or "include" not in distribution:
        return None
    include = distribution.get("include") or []
    return include if isinstance(include, list) else None


def _projected_skill_files(skill_dir: Path) -> list[Path]:
    manifest = skill_dir / "manifest.yaml"
    if not manifest.is_file():
        return _select(skill_dir, None)
    data = yaml.safe_load(manifest.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        return _select(skill_dir, None)
    return _select(skill_dir, _include(data))


def _excluded(relative: Path) -> bool:
    if relative.name in _README_NAMES:
        return relative.as_posix() != "references/README.md"
    return any(part in _DEV_PARTS or part.endswith((".pyc", ".pyo")) for part in relative.parts)


def _select(package_dir: Path, include) -> list[Path]:
    if not package_dir.is_dir():
        return []
    candidates: list[Path] = []
    if include is None:
        candidates.extend(path for path in package_dir.rglob("*") if path.is_file())
    else:
        for item in include:
            target = package_dir / str(item)
            if target.is_file():
                candidates.append(target)
            elif target.is_dir():
                candidates.extend(path for path in target.rglob("*") if path.is_file())
    selected: list[Path] = []
    for path in candidates:
        if _excluded(path.relative_to(package_dir)):
            continue
        selected.append(path)
    return selected
