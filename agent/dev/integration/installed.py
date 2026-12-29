"""安装结果校验。

verify_install 只报告问题，不写文件。源码预览走 Install，安装树核对环境锁与清单闭包。
求解失败立即返回，不另写解析器。
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from modules.core.development import packaging
from modules.core.foundation.common.filesystem import Conflict
from modules.platform.distribution.installation import Install, managed
from modules.platform.distribution.resolution import PackageResolveError
from units import RELEASE_UNITS

SKILLS = tuple(Path(unit).name for unit in RELEASE_UNITS if unit.startswith("agent/skills/"))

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
sys.path.insert(0, str(next(parent for parent in path.parents if parent.name == "modules").parent))
spec = importlib.util.spec_from_file_location("cutover_identity_probe", path)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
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
    root_path = Path(root).resolve()
    requested = tuple(packages)
    skills = SKILLS
    try:
        if root_path.name == ".agents":
            state = managed.read(root_path.parent)
            if not state:
                return ["缺少安装记录"]
            rows = state["lock"]["packages"]
            keys = [(r["kind"], r["name"]) for r in rows]
            roots = [(r["kind"], r["name"]) for r in state["lock"]["roots"]]
            manifests = [packaging.load_v2(root_path / (kind + "s") / name) for kind, name in keys]
            if set(packaging.closure(manifests, roots)) != set(keys):
                return ["安装树与根包闭包不一致"]
            if set(requested) - {name for _, name in keys}:
                return ["安装树缺少请求包"]
            order = [name for kind, name in keys if kind == "module"]
            skills = [name for kind, name in keys if kind == "skill"]
        else:
            plan = Install(root_path, meta=root_path, packages=requested).preview()
            order = [r["name"] for r in plan["lock"]["packages"] if r["kind"] == "module"]
        problems = _skill_problems(root_path, skills)
        if requested in (("knowledge/instance",), ("knowledge/instance/identity",)):
            problems.extend(_instance_problems(root_path, order, requested[0]))
        return problems
    except PackageResolveError as exc:
        return [f"依赖未解决: {exc.chain}"]
    except (Conflict, OSError, ValueError) as exc:
        return [str(exc)]


def _instance_problems(root: Path, order: list[str], name: str) -> list[str]:
    problems: list[str] = []
    modules = (root / "agent" if (root / "agent").is_dir() else root) / "modules"
    if "knowledge/ontology/engine" in order:
        problems.append("单独安装 knowledge/instance 时安装树含 ontology/engine")
    for package in order:
        package_dir = modules / package
        data = packaging.load_v2(package_dir)
        for path in _select(package_dir, data["distribution"]["include"]):
            resolved = path.resolve().as_posix()
            if "ontology/engine" in resolved:
                problems.append(f"安装树出现 ontology/engine: {resolved}")
    # 单包旧实例夹具与拆包后的正式身份入口均须可独立加载。
    identity = modules / name / ("src/identity.py" if name == "knowledge/instance" else "__init__.py")
    if not identity.is_file():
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
        [sys.executable, "-IB", "-c", _IMPORT_PROBE, str(identity)],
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


def _skill_problems(root: Path, skills) -> list[str]:
    skill_root = _skill_root(root)
    problems: list[str] = []
    for name in skills:
        if skill_root is None:
            problems.append(f"技能入口不可达: {name}")
            continue
        skill_dir = skill_root / name
        entry = skill_dir / "SKILL.md"
        if not entry.is_file():
            problems.append(f"技能入口不可达: {name}")
            continue
        elif not _inside(entry, root):
            problems.append(f"技能入口解析后不在安装根内: {name}")
            continue
        try:
            projected = _projected_skill_files(skill_dir)
        except ValueError as exc:
            problems.append(f"{name}: {exc}")
            continue
        for path in projected:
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


def _projected_skill_files(skill_dir: Path) -> list[Path]:
    data = packaging.load_v2(skill_dir)
    return _select(skill_dir, data["distribution"]["include"])


def _excluded(relative: Path) -> bool:
    if relative.name in _README_NAMES:
        return relative.as_posix() != "references/README.md"
    return any(part in _DEV_PARTS or part.endswith((".pyc", ".pyo")) for part in relative.parts)


def _select(package_dir: Path, include) -> list[Path]:
    if not package_dir.is_dir():
        return []
    candidates: list[Path] = []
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
