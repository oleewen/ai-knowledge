"""Trusted coordinator entry point. Run with -I -B from the candidate workspace."""
import sys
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
    for path in (host / "dev/testing/regression.py", skill / "scripts/lib/cli.py",
                 skill / "scripts/lib/completion_host.py"):
        if path.resolve(strict=True) != path:
            raise SystemExit("宿主适配器和技能入口须位于可信部署路径")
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
