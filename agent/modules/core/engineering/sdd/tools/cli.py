import argparse
import json
from pathlib import Path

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
    args = parser.parse_args(argv)
    try:
        result = args.handler(args)
    except (OSError, ValueError) as exc:
        result = {"ok": False, "errors": [{"code": "input", "message": str(exc)}], "ready": []}
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["ok"] else 1
