#!/usr/bin/env python3
"""Preview, authorize, apply or roll back legacy KB structure migration."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

AGENT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(AGENT))
from modules.knowledge.federation import migration  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(prog='kb-migrate')
    parser.add_argument('command', choices=('preview', 'apply', 'rollback'))
    parser.add_argument('--doc', '--target', dest='target')
    parser.add_argument('--approve')
    args = parser.parse_args(argv)
    target = Path(args.target) if args.target else Path.cwd()
    try:
        if args.command == 'preview':
            result = migration.preview(target)
        elif args.command == 'apply':
            result = migration.apply(target, args.approve)
        else:
            result = migration.rollback(target, args.approve)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except migration.MigrationError as exc:
        print(str(exc), file=sys.stderr)
        if exc.result:
            print(json.dumps(exc.result, ensure_ascii=False, sort_keys=True))
        return 1
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
