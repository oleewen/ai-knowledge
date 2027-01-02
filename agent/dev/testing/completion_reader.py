"""Trusted coordinator entry point. Run with -I -B from the candidate workspace."""
import sys
from importlib.machinery import all_suffixes
from pathlib import Path


def read_completion_state(root, suite_plans):
    """Replay verified E10 plans without invoking the candidate runner."""
    from dev.testing.regression import Gate

    class Replay(Gate):
        def plan(self, name):
            return [tuple(row) for row in suite_plans[name]]

    return Replay(root).preview()


def deployment_root(path):
    for directory in (path, *path.parents):
        if (directory / ".git").exists():
            return directory
    return path


def check_modules(directory, recursive=True):
    """Check package contents before imports, including lazy imports and bytecode."""
    if directory.is_symlink():
        raise SystemExit(f"模块须位于可信部署路径: {directory}")
    for path in directory.iterdir():
        if path.is_symlink():
            raise SystemExit(f"模块须位于可信部署路径: {path}")
        if path.name.isidentifier() and (recursive or path.name == "__pycache__") and path.is_dir():
            check_modules(path)


def main():
    if not sys.flags.isolated or not sys.dont_write_bytecode:
        raise SystemExit("宿主须使用 python -I -B")
    if sys.argv[1:2] not in (["complete"], ["status"]):
        raise SystemExit("宿主仅支持 complete 和 status")
    host = Path(__file__).resolve().parents[2]
    skill = (host / "skills/sdd").resolve(strict=True)
    workspace = Path.cwd().resolve()
    roots = (deployment_root(host), deployment_root(skill))
    if any(path.is_relative_to(workspace) or workspace.is_relative_to(path) for path in roots):
        raise SystemExit("宿主和技能须独立于候选工作区")
    # Namespace packages can be shadowed by a regular package on another import path.
    install = skill.parents[1]
    packages = {"scripts": skill, "dev": host, "modules": install}
    module_names = {name + suffix for name in packages for suffix in all_suffixes()}
    for directory in set(packages.values()):
        for path in directory.iterdir():
            if path.name in packages and directory != packages[path.name]:
                shadows = path.is_symlink() or path.is_dir()
            elif path.name in module_names:
                shadows = path.is_symlink() or path.is_file()
            else:
                continue
            if shadows:
                raise SystemExit(f"同名包遮蔽可信部署路径: {path}")
    for entry in (host / "dev/testing/regression.py", skill / "scripts/lib/cli.py",
                  skill / "scripts/lib/completion_host.py"):
        if not entry.is_file():
            raise SystemExit(f"可信部署路径缺少入口: {entry}")
    check_modules(skill / "scripts")
    check_modules(host / "dev", recursive=False)
    check_modules(host / "dev/testing")
    modules = (install / "modules").resolve(strict=True)
    root = deployment_root(modules)
    if root.is_relative_to(workspace) or workspace.is_relative_to(root):
        raise SystemExit("共享模块须独立于候选工作区")
    for directory in (modules, modules / "core", modules / "core/foundation"):
        check_modules(directory, recursive=False)
    check_modules(modules / "core/foundation/common")
    sys.path[:0] = [str(host), str(skill)]
    from scripts.lib.cli import main as dispatch
    from scripts.lib.completion_host import register_reader

    def read_workspace(root, suite_plans):
        if root != workspace:
            raise ValueError("票据工作区须与启动目录一致")
        return read_completion_state(root, suite_plans)

    register_reader(read_workspace)
    return dispatch()


if __name__ == "__main__":
    sys.exit(main())
