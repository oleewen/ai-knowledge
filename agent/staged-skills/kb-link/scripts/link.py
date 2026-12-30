#!/usr/bin/env python3
"""Read-only relation inspection and authorized KB relation maintenance."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

AGENT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(AGENT))
from modules.knowledge.distribution.lifecycle import select_library  # noqa: E402
from modules.knowledge.federation import relationships  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(prog='kb-link')
    parser.add_argument('command', choices=(
        'view', 'preview', 'apply', 'reference-preview', 'reference-apply'))
    parser.add_argument('--doc')
    parser.add_argument('--action')
    parser.add_argument('--child')
    parser.add_argument('--parent')
    parser.add_argument('--consumer')
    parser.add_argument('--target')
    parser.add_argument('--side')
    parser.add_argument('--approve')
    args = parser.parse_args(argv)
    try:
        if args.command == 'view':
            root = Path(args.doc) if args.doc else select_library(Path.cwd())
            result = relationships.view(root)
        elif args.command in ('preview', 'apply'):
            if not args.child or not args.parent:
                raise ValueError('须提供 --child 与 --parent')
            action = args.action or 'link'
            if args.command == 'preview':
                result = relationships.preview(
                    args.child, args.parent, action=action, side=args.side)
            else:
                result = relationships.apply(
                    args.child, args.parent, args.approve,
                    action=action, side=args.side)
        else:
            if not args.consumer or not args.target:
                raise ValueError('须提供 --consumer 与 --target')
            action = args.action or 'add'
            if args.command == 'reference-preview':
                result = relationships.preview_reference(
                    args.consumer, args.target, action=action)
            else:
                result = relationships.apply_reference(
                    args.consumer, args.target, args.approve, action=action)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except relationships.PartialWriteError as exc:
        print(str(exc), file=sys.stderr)
        print(json.dumps(exc.result, ensure_ascii=False, sort_keys=True))
        return 1
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
