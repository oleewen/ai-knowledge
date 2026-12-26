import argparse
import json
from pathlib import Path

from .ownership import dispatch
from .tickets import inspect_feature
from .workspace import resolve_feature


def read(args):
    feature = resolve_feature(Path.cwd(), explicit=args.feature, root=args.root)
    return inspect_feature(feature)


def main(argv=None):
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(required=True)
    for name in ("check", "status"):
        sub = commands.add_parser(name)
        sub.add_argument("feature")
        sub.add_argument("--root")
        sub.set_defaults(handler=read)
    for name in ("acquire", "release", "claim", "update"):
        sub = commands.add_parser(name)
        sub.add_argument("feature")
        sub.add_argument("--root")
        if name == "acquire":
            sub.add_argument("--workspace", required=True)
            sub.add_argument("--run", required=True)
        if name in ("claim", "update"):
            sub.add_argument("issue")
            sub.add_argument("--worker", required=True)
        if name == "update":
            sub.add_argument("--from", dest="previous", required=True)
            sub.add_argument("--to", required=True)
            sub.add_argument("--mtime-ns", required=True)
            sub.add_argument("--sha256", required=True)
            sub.add_argument("--reason")
            sub.add_argument("--unblock-when")
        if name == "claim":
            sub.add_argument("--base", required=True)
            sub.add_argument("--branch")
        sub.set_defaults(handler=dispatch, action=name)
    args = parser.parse_args(argv)
    try:
        result = args.handler(args)
    except (OSError, ValueError) as exc:
        result = {"ok": False, "errors": [{"code": "input", "message": str(exc)}], "ready": []}
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["ok"] else 1
