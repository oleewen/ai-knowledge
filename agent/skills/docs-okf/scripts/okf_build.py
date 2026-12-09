#!/usr/bin/env python3
"""User-facing docs-okf build wrapper.

The internal ``okf-index build`` command remains a pure SQLite operation.  This
wrapper builds the index and then synchronizes the INDEX-GUIDE/AGENTS
corroboration blocks.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Optional, Sequence

from okf_index.config import ConfigError, resolve_config
from okf_index.contract import ContractError, sync_build_contract
from okf_index.db import build_index
from okf_index.graph import build_graph, load_world
from okf_index.scan import scan_documents

PROG = "okf-build"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROG,
        description="构建 docs-okf SQLite 索引并同步 INDEX-GUIDE/AGENTS 契约块。",
    )
    parser.add_argument("--repo", default=".", help="仓库根目录，默认当前目录")
    parser.add_argument("--knowledge", default=None, help="知识库目录（仓库相对路径）；默认 {DOC_DIR}/knowledge")
    parser.add_argument("--json", action="store_true", help="输出一个 JSON 对象，无 ANSI 颜色")
    return parser


def _emit_json(payload: dict) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    sys.stdout.write("\n")


def _fail(message: str, as_json: bool) -> int:
    print(message, file=sys.stderr)
    if as_json:
        _emit_json({"ok": False, "error": message})
    return 1


def _text_line(identity: str, path: str, status: str) -> str:
    return "%s\t%s\t%s" % (identity, path, status)


def _run(args: argparse.Namespace) -> int:
    config = resolve_config(Path(args.repo), knowledge=args.knowledge)
    documents = scan_documents(config)
    world = load_world(config)
    graph = build_graph(config, documents, world)
    result = build_index(config, documents, graph)
    contract = sync_build_contract(config, result, graph)
    warnings = list(result.warnings) + list(contract["warnings"])
    payload = {
        "command": "build",
        "ok": True,
        "index_db": str(result.index_db),
        "documents": result.documents,
        "concepts": result.concepts,
        "entities": result.entities,
        "edges": len(graph.relations),
        "federation": len(graph.federation),
        "warnings": warnings,
        "contract": contract,
    }
    if args.json:
        _emit_json(payload)
    else:
        print("%s\t%d" % (_text_line("documents", str(result.index_db), "PASS"), result.documents))
        print("%s\t%d" % (_text_line("concepts", str(result.index_db), "PASS"), result.concepts))
        print("%s\t%d" % (_text_line("entities", str(result.index_db), "PASS"), result.entities))
        print("%s\t%d" % (_text_line("edges", str(result.index_db), "PASS"), len(graph.relations)))
        print(_text_line("index_guide", contract["index_guide"]["path"], contract["index_guide"]["status"]))
        print(_text_line("ledger", "-", contract["ledger"]["status"]))
        print(_text_line("agents", contract["agents"]["path"], contract["agents"]["status"]))
        for warning in warnings:
            print("WARN\t%s" % warning, file=sys.stderr)
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = _parser()
    try:
        args = parser.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:
        status = exc.code
        if status is None:
            return 0
        return status if isinstance(status, int) else 1
    try:
        return _run(args)
    except (ConfigError, ContractError, FileNotFoundError, OSError, ValueError, sqlite3.Error) as exc:
        return _fail(str(exc), args.json)
    except Exception as exc:  # noqa: BLE001 - CLI must report unexpected failures
        return _fail("%s: %s" % (exc.__class__.__name__, exc), args.json)


if __name__ == "__main__":
    raise SystemExit(main())
