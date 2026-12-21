#!/usr/bin/env python3
"""证据不落盘。命令保留原参数，不写证据登记，也不写操作记录。"""
import argparse
import json
from pathlib import Path


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=('check','create','update','refresh','resume'))
    p.add_argument('--doc',type=Path,required=True)
    p.add_argument('--input',type=Path,help='JSON metadata or status changes; source bodies are never persisted')
    p.add_argument('--id'); p.add_argument('--operation-id')
    mode=p.add_mutually_exclusive_group(); mode.add_argument('--apply',action='store_true'); mode.add_argument('--dry-run',action='store_true')
    p.parse_args(argv)
    print(json.dumps({'status':'SKIP','evidence':'不登记证据，也不写操作记录'},ensure_ascii=False))
    return 0

if __name__=='__main__': raise SystemExit(main())
