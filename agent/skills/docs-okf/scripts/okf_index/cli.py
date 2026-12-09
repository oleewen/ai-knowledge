"""Command-line entrypoint for okf-index.

Subcommands are ``build``, ``search``, ``entity``, ``neighbors``, ``path``,
``stats`` and ``validate``. ``--direction`` defaults to ``both`` so a
neighborhood includes incoming and outgoing edges. ``--depth`` is 1–3 and
defaults to 1. JSON output is one object with stable keys and no ANSI color.
Text output is one result per line.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any, Callable, Optional, Sequence

from okf_index.config import ConfigError, IndexConfig, resolve_config
from okf_index.db import build_index
from okf_index.graph import build_graph, find_path, load_world, neighbors
from okf_index.query import SearchHit, search
from okf_index.scan import scan_documents
from okf_index.trust import aggregate_status, score_entity
from okf_index.validate import validate as validate_index

PROG = "okf-index"
_DESCRIPTION = (
    "为四层知识库建立文件级 OKF concept 校验、SQLite 全文/实体/关系索引与查询入口，"
    "且不生成 OKF bundle。"
)
_TRUST_STATUSES = frozenset({"PASS", "UNVERIFIED", "FAIL", "NOT_RUN", "NOT_APPLICABLE", "LAYER_CROSS"})
_OFFICIAL_TIER = "unverified"


def _depth(value: str) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("depth 必须为 1 至 3") from exc
    if number < 1 or number > 3:
        raise argparse.ArgumentTypeError("depth 必须为 1 至 3")
    return number


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--repo", default=".", help="仓库根目录，默认当前目录")
    common.add_argument("--knowledge", default=None, help="知识库目录（仓库相对路径）；默认 {DOC_DIR}/knowledge")
    common.add_argument("--json", action="store_true", help="输出一个 JSON 对象，无 ANSI 颜色")

    query = argparse.ArgumentParser(add_help=False)
    query.add_argument("--limit", type=int, default=10, help="结果条数，默认 10")
    query.add_argument("--full", action="store_true", help="返回完整正文，默认片段 160 字")
    query.add_argument("--depth", type=_depth, default=1, help="图跳数 1–3，默认 1")
    query.add_argument(
        "--direction",
        choices=("in", "out", "both"),
        default="both",
        help="遍历方向 in、out 或 both（默认 both，同时包含入边与出边）",
    )
    query.add_argument("--type", default=None, help="按文档 type 过滤")
    query.add_argument("--tag", default=None, help="按 tag 过滤")

    parser = argparse.ArgumentParser(prog=PROG, description=_DESCRIPTION)
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    sub.add_parser("build", parents=[common], help="扫描文档并原子写入 SQLite 索引")
    search_parser = sub.add_parser("search", parents=[common, query], help="全文与身份检索")
    search_parser.add_argument("query", help="检索词")
    entity_parser = sub.add_parser("entity", parents=[common, query], help="按 id 或 node_key 查看实体与信任分")
    entity_parser.add_argument("identity", help="实体 id、full_id 或 node_key")
    neighbors_parser = sub.add_parser("neighbors", parents=[common, query], help="查看邻域，默认 both")
    neighbors_parser.add_argument("identity", help="起点 id、full_id 或 node_key")
    path_parser = sub.add_parser("path", parents=[common, query], help="查找有向路径")
    path_parser.add_argument("source", help="起点身份")
    path_parser.add_argument("target", help="终点身份")
    sub.add_parser("stats", parents=[common], help="文档、concept、实体与边计数")
    validate_parser = sub.add_parser("validate", parents=[common], help="运行本地与官方校验")
    validate_parser.add_argument("--official-validator", default=None, help="官方 OKF validator 路径")
    validate_parser.add_argument("--consumer-root", action="append", default=[], help="本地校验消费声明扫描根，可重复")
    return parser


def _emit_json(payload: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    sys.stdout.write("\n")


def _emit_lines(lines: list[str]) -> None:
    for line in lines:
        sys.stdout.write(line)
        sys.stdout.write("\n")


def _text_line(identity: Optional[str], type_: Optional[str], path: Optional[str], status: Optional[str], trust: Optional[int]) -> str:
    return "%s\t%s\t%s\t%s\t%s" % (
        identity or "",
        type_ or "",
        path or "",
        status or "",
        "" if trust is None else trust,
    )


def _fail(message: str, *, as_json: bool, code: int = 1) -> int:
    print(message, file=sys.stderr)
    if as_json:
        _emit_json({"ok": False, "error": message})
    return code


def _config_from_args(args: argparse.Namespace) -> IndexConfig:
    return resolve_config(Path(args.repo), knowledge=args.knowledge)


def _guard(args: argparse.Namespace, func: Callable[[], int]) -> int:
    try:
        return func()
    except ConfigError as exc:
        return _fail(str(exc), as_json=args.json)
    except FileNotFoundError as exc:
        return _fail(str(exc), as_json=args.json)
    except (OSError, ValueError, sqlite3.Error) as exc:
        return _fail(str(exc), as_json=args.json)
    except Exception as exc:
        return _fail("%s: %s" % (exc.__class__.__name__, exc), as_json=args.json)


def _connect(config: IndexConfig) -> sqlite3.Connection:
    if not config.index_db.is_file():
        raise FileNotFoundError("索引不存在: %s" % config.index_db)
    connection = sqlite3.connect(str(config.index_db))
    connection.row_factory = sqlite3.Row
    return connection


def _known_status(status: Optional[str]) -> str:
    if status in _TRUST_STATUSES:
        return str(status)
    return "UNVERIFIED"


def _relation_status(connection: sqlite3.Connection, node_key: str) -> str:
    rows = connection.execute(
        "SELECT status FROM relations WHERE source_key = ? OR target_key = ?",
        (node_key, node_key),
    ).fetchall()
    return aggregate_status([_known_status(row["status"]) for row in rows])


def _trust(identity_status: Optional[str], relation_status: str, timestamp: Optional[str]):
    return score_entity(
        _known_status(identity_status),
        _known_status(relation_status),
        "NOT_RUN",
        timestamp,
        _OFFICIAL_TIER,
    )


def _lookup_entities(connection: sqlite3.Connection, identity: str) -> list[sqlite3.Row]:
    for column in ("node_key", "full_id", "id"):
        rows = connection.execute(
            "SELECT * FROM entities WHERE %s = ?" % column,
            (identity,),
        ).fetchall()
        if rows:
            return list({row["node_key"]: row for row in rows}.values())
    return []


def _edge_payload(edge: Any) -> dict[str, Any]:
    return {
        "source_key": edge.source_key,
        "verb": edge.verb,
        "target_key": edge.target_key,
        "target_id": edge.target_id,
        "section": edge.section,
        "status": edge.status,
        "origin": edge.origin,
    }


def _node_payload(node: Any) -> dict[str, Any]:
    return {
        "node_key": node.node_key,
        "id": node.id,
        "full_id": node.full_id,
        "path": node.path,
        "layer": node.layer,
        "type": node.type,
        "perspective": node.perspective,
        "hierarchy": node.hierarchy,
        "layer_scope": node.layer_scope,
        "identity_status": node.identity_status,
        "available": node.available,
    }


def _validation_exit(report: Any) -> int:
    official = report.official
    local = report.local
    official_status = str(official.get("status") or "")
    local_failed = (not local.get("ok")) or local.get("status") == "FAIL"
    if official_status == "NOT_RUN":
        return 1 if local_failed else 2
    if (not official.get("ok")) or official_status == "FAIL":
        return 1
    if local_failed:
        return 1
    return 0


def _cmd_build(args: argparse.Namespace) -> int:
    def run() -> int:
        config = _config_from_args(args)
        documents = scan_documents(config)
        world = load_world(config)
        graph = build_graph(config, documents, world)
        result = build_index(config, documents, graph)
        payload = {
            "command": "build",
            "ok": True,
            "index_db": str(result.index_db),
            "documents": result.documents,
            "concepts": result.concepts,
            "entities": result.entities,
            "edges": len(graph.relations),
            "federation": len(graph.federation),
            "warnings": list(result.warnings),
        }
        if args.json:
            _emit_json(payload)
        else:
            _emit_lines([
                _text_line("documents", None, str(result.index_db), "PASS", result.documents),
                _text_line("concepts", None, str(result.index_db), "PASS", result.concepts),
                _text_line("entities", None, str(result.index_db), "PASS", result.entities),
                _text_line("edges", None, str(result.index_db), "PASS", len(graph.relations)),
            ])
        return 0

    return _guard(args, run)


def _search_fields(connection: sqlite3.Connection, hit: SearchHit) -> tuple[str, Optional[int]]:
    if not hit.node_key:
        return hit.kind, None
    row = connection.execute(
        "SELECT identity_status, timestamp FROM entities WHERE node_key = ?",
        (hit.node_key,),
    ).fetchone()
    if row is None:
        return hit.kind, None
    trust = _trust(row["identity_status"], _relation_status(connection, hit.node_key), row["timestamp"])
    return row["identity_status"] or "UNVERIFIED", trust.score


def _cmd_search(args: argparse.Namespace) -> int:
    def run() -> int:
        config = _config_from_args(args)
        hits = search(
            config,
            args.query,
            limit=args.limit,
            type_filter=args.type,
            tag_filter=args.tag,
            full=args.full,
        )
        connection = _connect(config)
        try:
            results = []
            lines = []
            for hit in hits:
                status, trust_score = _search_fields(connection, hit)
                results.append({
                    "node_key": hit.node_key,
                    "id": hit.id,
                    "full_id": hit.full_id,
                    "path": hit.path,
                    "type": hit.type,
                    "title": hit.title,
                    "description": hit.description,
                    "snippet": hit.snippet,
                    "score": hit.score,
                    "kind": hit.kind,
                    "status": status,
                    "trust_score": trust_score,
                })
                lines.append(_text_line(hit.id or hit.node_key or hit.title, hit.type, hit.path, status, trust_score))
        finally:
            connection.close()
        payload = {
            "command": "search",
            "query": args.query,
            "kind": "search",
            "limit": args.limit,
            "full": bool(args.full),
            "results": results,
        }
        if args.json:
            _emit_json(payload)
        else:
            _emit_lines(lines)
        return 0

    return _guard(args, run)


def _cmd_entity(args: argparse.Namespace) -> int:
    def run() -> int:
        config = _config_from_args(args)
        connection = _connect(config)
        try:
            matches = _lookup_entities(connection, args.identity)
            if len(matches) != 1:
                status = "not_found" if not matches else "ambiguous"
                payload = {
                    "command": "entity",
                    "query": args.identity,
                    "found": False,
                    "status": status,
                    "node_key": None,
                    "id": None,
                    "full_id": None,
                    "path": None,
                    "identity_status": None,
                    "trust_score": None,
                    "trust_label": None,
                    "official_trust_tier": _OFFICIAL_TIER,
                }
                if args.json:
                    _emit_json(payload)
                else:
                    _emit_lines([_text_line(args.identity, None, None, status, None)])
                return 0 if status == "not_found" else 1

            row = matches[0]
            relation_status = _relation_status(connection, row["node_key"])
            trust = _trust(row["identity_status"], relation_status, row["timestamp"])
            relations = []
            for edge in connection.execute(
                "SELECT source_key, verb, target_key, target_id, section, status, origin "
                "FROM relations WHERE source_key = ? OR target_key = ? "
                "ORDER BY source_key, verb, target_key, section",
                (row["node_key"], row["node_key"]),
            ):
                direction = "out" if edge["source_key"] == row["node_key"] else "in"
                relations.append({
                    "direction": direction,
                    "source_key": edge["source_key"],
                    "verb": edge["verb"],
                    "target_key": edge["target_key"],
                    "target_id": edge["target_id"],
                    "section": edge["section"],
                    "status": edge["status"],
                    "origin": edge["origin"],
                })
        finally:
            connection.close()

        payload = {
            "command": "entity",
            "query": args.identity,
            "found": True,
            "node_key": row["node_key"],
            "id": row["id"],
            "full_id": row["full_id"],
            "path": row["path"],
            "layer": row["layer"],
            "type": row["type"],
            "perspective": row["perspective"],
            "hierarchy": row["hierarchy"],
            "layer_scope": row["layer_scope"],
            "timestamp": row["timestamp"],
            "identity_status": row["identity_status"],
            "relation_status": relation_status,
            "relations": relations,
            "trust_score": trust.score,
            "trust_label": trust.label,
            "official_trust_tier": trust.official_trust_tier,
        }
        if args.json:
            _emit_json(payload)
        else:
            _emit_lines([
                _text_line(row["id"] or row["node_key"], row["type"], row["path"], row["identity_status"], trust.score),
            ])
        return 0

    return _guard(args, run)


def _cmd_neighbors(args: argparse.Namespace) -> int:
    def run() -> int:
        config = _config_from_args(args)
        result = neighbors(config, args.identity, depth=args.depth, direction=args.direction)
        start_key = None
        for node in result.nodes:
            if args.identity in (node.node_key, node.full_id, node.id):
                start_key = node.node_key
                break
        outgoing = [_edge_payload(edge) for edge in result.edges if start_key is not None and edge.source_key == start_key]
        incoming = [_edge_payload(edge) for edge in result.edges if start_key is not None and edge.target_key == start_key]
        payload = {
            "command": "neighbors",
            "identity": args.identity,
            "depth": result.depth,
            "direction": result.direction,
            "status": result.status,
            "nodes": [_node_payload(node) for node in result.nodes],
            "edges": [_edge_payload(edge) for edge in result.edges],
            "outgoing": outgoing,
            "incoming": incoming,
            "warnings": list(result.warnings),
        }
        if args.json:
            _emit_json(payload)
        else:
            lines = [
                _text_line(edge["target_id"] or edge["target_key"], edge["verb"], edge["target_key"], edge["status"], None)
                for edge in outgoing
            ]
            lines.extend(
                _text_line(edge["target_id"] or edge["source_key"], edge["verb"], edge["source_key"], edge["status"], None)
                for edge in incoming
            )
            _emit_lines(lines)
        return 0

    return _guard(args, run)


def _cmd_path(args: argparse.Namespace) -> int:
    def run() -> int:
        config = _config_from_args(args)
        result = find_path(config, args.source, args.target, max_depth=args.depth)
        if result.found:
            status = result.status
        else:
            status = "not_found"
        payload = {
            "command": "path",
            "source": args.source,
            "target": args.target,
            "found": result.found,
            "status": status,
            "max_depth": result.max_depth,
            "path": list(result.path),
            "identities": list(result.identities),
            "nodes": [_node_payload(node) for node in result.nodes],
            "edges": [_edge_payload(edge) for edge in result.edges],
            "warnings": list(result.warnings),
        }
        if args.json:
            _emit_json(payload)
        else:
            if not result.found:
                _emit_lines([_text_line(args.source, None, None, "not_found", None)])
            else:
                _emit_lines([
                    _text_line(node.id or node.node_key, node.type, node.path, node.identity_status, None)
                    for node in result.nodes
                ])
        return 0

    return _guard(args, run)


def _cmd_stats(args: argparse.Namespace) -> int:
    def run() -> int:
        config = _config_from_args(args)
        connection = _connect(config)
        try:
            documents = connection.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
            concepts = connection.execute("SELECT COUNT(*) FROM documents WHERE is_concept = 1").fetchone()[0]
            entities = connection.execute("SELECT COUNT(*) FROM entities").fetchone()[0]
            edges = connection.execute("SELECT COUNT(*) FROM relations").fetchone()[0]
        finally:
            connection.close()
        payload = {
            "command": "stats",
            "documents": documents,
            "concepts": concepts,
            "entities": entities,
            "edges": edges,
        }
        if args.json:
            _emit_json(payload)
        else:
            _emit_lines([
                _text_line("documents", None, None, "PASS", documents),
                _text_line("concepts", None, None, "PASS", concepts),
                _text_line("entities", None, None, "PASS", entities),
                _text_line("edges", None, None, "PASS", edges),
            ])
        return 0

    return _guard(args, run)


def _cmd_validate(args: argparse.Namespace) -> int:
    def run() -> int:
        config = _config_from_args(args)
        validator = Path(args.official_validator) if args.official_validator else None
        report = validate_index(config, validator, consumer_roots=args.consumer_root)
        code = _validation_exit(report)
        payload = {
            "command": "validate",
            "ok": code == 0,
            "local": report.local,
            "official": report.official,
            "official_path": report.official_path,
        }
        if args.json:
            _emit_json(payload)
        else:
            _emit_lines([
                _text_line("local", None, report.official_path, str(report.local.get("status") or ""), None),
                _text_line("official", None, report.official_path, str(report.official.get("status") or ""), None),
            ])
        return code

    return _guard(args, run)


_HANDLERS = {
    "build": _cmd_build,
    "search": _cmd_search,
    "entity": _cmd_entity,
    "neighbors": _cmd_neighbors,
    "path": _cmd_path,
    "stats": _cmd_stats,
    "validate": _cmd_validate,
}


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:
        status = exc.code
        if status is None:
            return 0
        return status if isinstance(status, int) else 1
    handler = _HANDLERS.get(args.command)
    if handler is None:
        parser.print_help(sys.stderr)
        return 2
    return handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
