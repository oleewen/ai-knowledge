#!/usr/bin/env python3
"""Preview or authorize local KB initialization."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from modules.knowledge.distribution import initialization as init  # noqa: E402
from modules.knowledge.distribution.lifecycle import select_library  # noqa: E402


def main():
    parser = argparse.ArgumentParser(prog='kb-init')
    parser.add_argument('action', choices=('preview', 'apply'))
    parser.add_argument('--target')
    parser.add_argument('--name', required=True)
    parser.add_argument('--layer', choices=init.LAYERS, required=True)
    parser.add_argument('--approve')
    args = parser.parse_args()
    try:
        target = args.target if args.target is not None else select_library(Path.cwd())
        params = target, args.name, args.layer
        result = init.preview(*params) if args.action == 'preview' else init.apply(*params, args.approve)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
