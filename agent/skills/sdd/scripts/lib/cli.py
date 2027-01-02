import argparse
import json
import os
import sys
from pathlib import Path

from ..api import status
from .workspace import is_spec_name, read_record, resolve_feature, snapshot


def read(args):
    result = status(Path.cwd(), explicit=args.feature, root=args.root)
    if getattr(args, "startup_status", False) and result["ok"] and result["state"] != "archived":
        feature = resolve_feature(Path.cwd(), explicit=args.feature, root=args.root)
        lease = feature / ".sdd-owner"
        owner = read_record(lease, snapshot(lease))
        if owner and owner.get("startup"):
            from .startup import progress
            progress(feature, owner, result)
    return result


def session_preflight(args):
    from .recovery.preflight import preflight
    return preflight(args)


def abandon_command(args):
    from .recovery.abandon import abandon
    return abandon(args)


def archive_command(args):
    from .archive import archive
    return archive(args)


def planning_command(args):
    from .dispatch import command
    return command(args, read(args) if args.feature is not None else None)


def dispatch_command(args):
    from .ownership import dispatch
    return dispatch(args)


def execution_command(args):
    from .recovery.baseline import execution
    return execution(args)


def startup_command(args):
    from .startup import command
    return command(args)


def review_command(args):
    from .review import command
    return command(args)


def register_verify(commands):
    sub = commands.add_parser("verify", help="在候选源码树核验范围并执行工程检查")
    sub.add_argument("feature")
    sub.add_argument("--root")
    sub.add_argument("--apply", action="store_true")
    sub.add_argument("--candidate")
    sub.add_argument("--target", dest="targets", action="append")
    sub.set_defaults(handler=startup_command, operation="verify", cannot_return=False)


def register_startup(commands):
    register_verify(commands)
    for name in ("prepare", "start", "integrate", "complete"):
        sub = commands.add_parser(name)
        sub.add_argument("feature")
        if name in ("start", "integrate"):
            sub.add_argument("issue")
        sub.add_argument("--root")
        sub.add_argument("--apply", action="store_true")
        sub.set_defaults(handler=startup_command, operation=name, cannot_return=False)


TIMED_COMMANDS = {
    **dict.fromkeys(("acquire", "release", "claim", "update", "single-claim",
                     "single-update", "recover", "abandon", "session-recover"), "dispatch"),
    "baseline": "verification", "evidence-append": "verification",
    "archive": "delivery", "evidence-cleanup": "cleanup",
}


def improvement_enabled(project):
    from .config import load_preferences
    return load_preferences(project).get("process_improvement") is True


def canonical_directory(path):
    directory = Path(path).resolve(strict=True)
    if not directory.is_dir() or directory != Path(os.path.abspath(path)):
        raise ValueError("计时目录归属不明确")
    return directory


def registered_worktree(project, feature, workspace):
    """Require both exact checkout roots, a shared Git directory and registered paths."""
    from .recovery.baseline import git

    if Path(git(feature, "rev-parse", "--show-toplevel")).resolve(strict=True) != project:
        return False
    if Path(git(workspace, "rev-parse", "--show-toplevel")).resolve(strict=True) != workspace:
        return False
    common = ("rev-parse", "--path-format=absolute", "--git-common-dir")
    if git(project, *common) != git(workspace, *common):
        return False
    entries = git(project, "worktree", "list", "--porcelain", "-z").split("\0\0")
    roots = {entry.partition("\0")[0] for entry in entries}
    return {f"worktree {project}", f"worktree {workspace}"} <= roots


def timing_project(args, *, archived=False):
    """Never infer project ownership from the caller's working directory alone."""
    try:
        workspace = getattr(args, "workspace", None)
        if workspace is not None:
            workspace = canonical_directory(workspace)
        if not getattr(args, "feature", None):
            return workspace if workspace == Path.cwd() else None

        root = getattr(args, "root", None)
        feature = Path(args.feature)
        if feature.parent == Path("."):
            feature = Path(root or ".sdd") / feature
        if feature.parent.name == "issues":
            resolve_feature(Path.cwd(), explicit=feature, root=root)
            feature = feature.parent.parent
        feature = canonical_directory(feature)
        if not is_spec_name(feature.name):
            return None
        folder = feature.parent
        if root is not None and canonical_directory(root) != folder:
            return None
        if archived and folder.name == "archive":
            folder = folder.parent
        if folder.name == ".sdd":
            project = folder.parent
            if workspace is None or workspace == project:
                return project
            if getattr(args, "action", None) == "baseline" and registered_worktree(project, feature, workspace):
                return project
            return None
        # For custom roots require both explicit arguments to agree.
        if root is not None and workspace == folder.parent:
            return workspace
    except (OSError, ValueError, RuntimeError):
        pass
    return None


class TimingParser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid timing arguments. See --help.\n")


def timing_command(argv, retro):
    query = argv and argv[0] in ("summary", "report")
    project = Path.cwd()
    if query:
        parser = TimingParser(allow_abbrev=False)
        commands = parser.add_subparsers(dest="action", required=True)
        summary = commands.add_parser("summary", allow_abbrev=False)
        summary.add_argument("feature")
        summary.add_argument("--project-report", type=Path)
        summary.add_argument("--full", action="store_true")
        report = commands.add_parser("report", allow_abbrev=False)
        report.add_argument("db")
        report.add_argument("run")
        args = parser.parse_args(argv)
        if args.action == "summary":
            project = timing_project(args, archived=True)
    try:
        if project is None or not improvement_enabled(project):
            if retro is True:
                print("项目未开启过程改进")
                return 0
            return 1
    except (ValueError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 1
    if query and retro is not True:
        return 1
    from . import timing
    if query:
        return timing.query(args, parser, project) or 0
    return timing.write_command(argv, TimingParser) or 0


def main(argv=None, *, retro=False):
    """Only the SDD coordinator can supply explicit retrospective context."""
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "timing":
        return timing_command(argv[1:], retro)
    parser = argparse.ArgumentParser()
    from .evidence_core.stage import register
    commands = parser.add_subparsers(required=True)
    commands.add_parser("timing", help="事件计时与统计")
    register(commands)
    register_startup(commands)
    sub = commands.add_parser("review", help="核对审查依据或按审查结果启动正式验证")
    sub.add_argument("feature")
    sub.add_argument("--verify", action="store_true")
    sub.set_defaults(handler=review_command)
    for name in ("schedule", "dispatch"):
        sub = commands.add_parser(name)
        sub.add_argument("feature", nargs="?")
        sub.add_argument("--root")
        sub.add_argument("--limit", type=int, required=name == "schedule")
        mode = sub.add_mutually_exclusive_group()
        mode.add_argument("--preflight", action="store_true")
        if name == "dispatch":
            mode.add_argument("--accept", nargs="?", const="", metavar="APPROVAL")
        sub.set_defaults(handler=planning_command, preview=name == "schedule", accept=None)
    sub = commands.add_parser("publish")
    if argv and argv[0] == "publish":
        from . import publish
        publish.arguments(sub)
        sub.set_defaults(handler=publish.command)
    from .recovery.session import session_command
    sub = commands.add_parser("session")
    sub.add_argument("feature")
    sub.add_argument("--root")
    sub.add_argument("--cannot-return", action="store_true",
                     help="已废弃，保留兼容；不再要求返回原会话")
    sub.set_defaults(handler=session_command)
    for name in ("check", "status"):
        sub = commands.add_parser(name)
        sub.add_argument("feature")
        sub.add_argument("--root")
        sub.set_defaults(handler=read, startup_status=name == "status")
    for name in ("acquire", "release", "claim", "update", "single-claim", "single-update"):
        sub = commands.add_parser(name)
        sub.add_argument("feature")
        sub.add_argument("--root")
        if name in ("acquire", "single-claim"):
            sub.add_argument("--workspace", required=True)
            sub.add_argument("--run", required=name == "acquire")
        if name.endswith(("claim", "update")):
            sub.add_argument("issue", nargs="?" if name == "single-claim" else None)
            sub.add_argument("--worker", required=True)
            sub.add_argument("--mtime-ns", required=True)
            sub.add_argument("--sha256", required=True)
        if name.endswith("update"):
            sub.add_argument("--from", dest="previous", required=True)
            sub.add_argument("--to", required=True)
            sub.add_argument("--reason")
            sub.add_argument("--unblock-when")
        if name.endswith("claim"):
            sub.add_argument("--base", required=name == "claim")
            sub.add_argument("--branch")
        sub.set_defaults(handler=dispatch_command, action=name)
    for name in ("baseline", "recover"):
        sub = commands.add_parser(name)
        sub.add_argument("feature")
        sub.add_argument("issue")
        sub.add_argument("--root")
        if name == "baseline":
            sub.add_argument("--workspace", required=True)
            sub.add_argument("--evidence", required=True)
        else:
            sub.add_argument("--exited-worker")
        sub.set_defaults(handler=execution_command, action=name)
    sub = commands.add_parser("session-recover")
    sub.add_argument("feature")
    sub.add_argument("--root")
    sub.add_argument("--owned", action="append", default=[])
    sub.add_argument("--cannot-return", action="store_true",
                     help="已废弃，保留兼容；不再要求返回原会话")
    mode = sub.add_mutually_exclusive_group()
    mode.add_argument("--approve", help="按已展示的现场摘要执行人工授权换权")
    mode.add_argument("--auto", action="store_true", help="已禁用，固定拒绝自动换权")
    sub.set_defaults(handler=session_preflight)
    sub = commands.add_parser("abandon")
    sub.add_argument("feature")
    sub.add_argument("issue")
    sub.add_argument("--root")
    sub.add_argument("--continuation", required=True)
    sub.add_argument("--exited-worker")
    sub.add_argument("--dispatcher-exited", action="store_true")
    sub.add_argument("--approve")
    sub.set_defaults(handler=abandon_command)
    sub = commands.add_parser("archive")
    sub.add_argument("feature")
    sub.add_argument("--root")
    mode = sub.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="只读预检（默认）")
    mode.add_argument("--apply", action="store_true", help="重新预检后移动")
    sub.set_defaults(handler=archive_command)
    args = parser.parse_args(argv)
    event = None
    capture = None
    try:
        if argv[0] in TIMED_COMMANDS:
            project = timing_project(args)
            if project is not None and improvement_enabled(project):
                from . import timing
                if argv[0] == "evidence-append":
                    capture = timing.capture_delivery
                event = timing.begin_command(argv[0], args, TIMED_COMMANDS[argv[0]], project)
        if hasattr(args, "issue") and Path(args.feature).parent.name == "issues":
            args.feature = resolve_feature(Path.cwd(), root=args.root,
                                           explicit=args.feature, issue=args.issue)
        result = args.handler(args)
    except (OSError, ValueError) as exc:
        result = {"ok": False, "errors": [{"code": "input", "message": str(exc)}], "ready": []}
    except BaseException:
        if event:
            timing.finish_command(event, "interrupted")
        raise
    if capture and not args.dry_run and result["ok"] and "written" in result:
        capture(project, result)
    if event:
        timing.finish_command(event, "ok" if result["ok"] else "failed")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["ok"] else 1
