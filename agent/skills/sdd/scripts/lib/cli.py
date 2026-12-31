import argparse
import json
import sys
from pathlib import Path

from .tickets import inspect_feature
from .workspace import is_spec_name, resolve_feature


def read(args):
    from .acceptance import feature_status
    from .tickets import Snapshot

    path = Path(args.feature)
    root = Path(args.root or ".sdd").resolve()
    if (path.parent.name == "archive" and is_spec_name(path.name)
            and path.is_dir() and not path.is_symlink()
            and path.resolve().parent == root / "archive"):
        from .status import archived_status
        return archived_status(path)
    feature = resolve_feature(Path.cwd(), explicit=args.feature, root=args.root)
    snapshot = Snapshot(feature)
    graph = inspect_feature(feature, snapshot=snapshot)
    return feature_status(feature, graph, snapshot=snapshot)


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


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "timing":
        from . import timing
        return timing.main(argv[1:]) or 0
    parser = argparse.ArgumentParser()
    from .evidence_core.stage import register
    commands = parser.add_subparsers(required=True)
    commands.add_parser("timing", help="事件计时与统计")
    register(commands)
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
    sub.add_argument("--cannot-return", action="store_true")
    sub.set_defaults(handler=session_command)
    for name in ("check", "status"):
        sub = commands.add_parser(name)
        sub.add_argument("feature")
        sub.add_argument("--root")
        sub.set_defaults(handler=read)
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
    sub.add_argument("--cannot-return", action="store_true")
    mode = sub.add_mutually_exclusive_group()
    mode.add_argument("--approve")
    mode.add_argument("--auto", action="store_true")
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
    from . import timing
    event = timing.begin_command(argv[0], args)
    try:
        if hasattr(args, "issue") and Path(args.feature).parent.name == "issues":
            args.feature = resolve_feature(Path.cwd(), root=args.root,
                                           explicit=args.feature, issue=args.issue)
        result = args.handler(args)
    except (OSError, ValueError) as exc:
        result = {"ok": False, "errors": [{"code": "input", "message": str(exc)}], "ready": []}
    except BaseException:
        timing.finish_command(event, "interrupted")
        raise
    timing.finish_command(event, "ok" if result["ok"] else "failed")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["ok"] else 1
