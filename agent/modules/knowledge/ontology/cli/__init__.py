"""Unified docs-ontology CLI: build, validate, query and bounded SPARQL."""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
import sqlite3
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Optional, Sequence

from modules.knowledge.ontology.model.errors import ConfigError, UnsupportedRequestError
from modules.knowledge.ontology.query.formatting import emit_json, exit_code_for_status, make_envelope, render_text
from modules.knowledge.ontology.model.terms import GRAPH_ROWS

from modules.knowledge.ontology.model.status import EXIT_USAGE, ValidationReport, ValidationStatus

PROG = "knowledge-ontology"
SCHEMA_PATH = Path(__file__).resolve().parents[1] / "model/schemas/schema.json"
COMMANDS = ("schema", "generate", "build", "validate", "search", "entity", "neighbors", "path", "stats", "sparql")
REQUIRED_DEPENDENCIES = ("rdflib", "pyshacl", "owlrl", "pyparsing", "yaml")
COMMAND_CAPABILITIES = {
    "schema": ("model",),
    "generate": ("model", "engine"),
    "validate": ("model", "engine"),
    "build": ("model", "engine", "storage"),
    "search": ("query", "storage"),
    "entity": ("query", "storage"),
    "neighbors": ("query", "storage"),
    "path": ("query", "storage"),
    "stats": ("query", "storage"),
    "sparql": ("query", "storage"),
}


def required_capabilities(command: str) -> tuple[str, ...]:
    """Return the capability subset a command actually loads."""
    if command not in COMMAND_CAPABILITIES:
        raise ValueError(f"未知命令: {command}")
    return COMMAND_CAPABILITIES[command]


def query_index_gap(db_path) -> dict[str, Any]:
    """Report a missing derived index. Query must not convert itself into a build."""
    path = Path(db_path)
    if not path.is_file():
        return {
            "status": "NOT_FOUND",
            "started_build": False,
            "gap": f"缺少派生索引: {path}",
            "writes": False,
        }
    return {"status": "OK", "started_build": False, "gap": None, "writes": False}


def generate(*, as_json: bool = False) -> int:
    """Rebuild all exported artifacts from the installed model schema."""
    try:
        from modules.knowledge.ontology.cli.scripts.generate import main as generate_main
    except ImportError as exc:
        result = _missing_dependency_result("generate", {}, {}, [str(exc)])
        _emit(result, as_json=as_json)
        return exit_code_for_status(result["status"])

    return generate_main(["--json"] if as_json else [])


def validate_docs(root) -> dict[str, Any]:
    """Run read-only ontology validate against a knowledge root. Never persists."""
    root = Path(root)
    args = argparse.Namespace(
        docs_dir=str(root),
        schema=None,
        db_path=None,
        scope="all",
        no_legacy_compatibility=False,
        perspective=None,
        skip_examples=False,
        command="validate",
        json=True,
        scenario="default",
    )
    config = _config(args)
    available, missing = _dependency_gate()
    if not available:
        message = ", ".join(missing)
        return {
            "status": ValidationStatus.NOT_RUN.value,
            "messages": [message],
            "writes": False,
            "errors": [{"code": "DEPENDENCY_MISSING", "message": message}],
        }
    try:
        pipeline = importlib.import_module("modules.knowledge.ontology.engine.pipeline")
        report = pipeline.validate_direct(config)
    except (ImportError, ModuleNotFoundError) as exc:
        return {
            "status": ValidationStatus.NOT_RUN.value,
            "messages": [str(exc)],
            "writes": False,
            "errors": [{"code": "ENGINE_MISSING", "message": str(exc)}],
        }
    except Exception as exc:
        return {
            "status": "UNVERIFIED",
            "messages": [str(exc)],
            "writes": False,
            "errors": [{"code": "UNVERIFIED", "message": str(exc)}],
        }
    status = report.status.value if hasattr(report.status, "value") else str(report.status)
    messages = [str(item) for item in getattr(report, "messages", ())]
    return {
        "status": status,
        "messages": messages,
        "writes": False,
        "errors": _validation_errors(status, messages),
    }


def _value_scope(config: Any) -> str:
    if isinstance(config, Mapping):
        return str(config.get("scope") or "all")
    return "all"


class _UsageArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        self.print_usage(sys.stderr)
        self.exit(EXIT_USAGE, f"{self.prog}: error: {message}\n")


def _depth(value: str) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("depth 必须为 1 至 3") from exc
    if number < 1 or number > 3:
        raise argparse.ArgumentTypeError("depth 必须为 1 至 3")
    return number


def _perspective_names(path: Path = SCHEMA_PATH) -> tuple[str, ...]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return ()
    values = data.get("classes", {}).get("perspectives", []) if isinstance(data, dict) else []
    return tuple(item for item in values if isinstance(item, str) and item) if isinstance(values, list) else ()


def _layer_names(path: Path = SCHEMA_PATH) -> tuple[str, ...]:

    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return ()
    layers = data.get("classes", {}).get("layers", []) if isinstance(data, dict) else []
    return tuple(item for item in layers if isinstance(item, str) and item) if isinstance(layers, list) else ()


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--docs-dir", help="单库 DOC_DIR；缺省使用当前仓库四层")
    common.add_argument("--schema", default=None, help="schema.json 路径")
    common.add_argument("--db-path", default=None, help="测试/隔离数据库路径；默认 {DOC_DIR}/.knowledge-index/knowledge.sqlite3")
    common.add_argument(
        "--scope",
        choices=("meta", "domain", "asserted", "instance", "inferred", "federation", "all"),
        default="all",
        help="图谱/校验范围（默认 all）",
    )
    common.add_argument("--no-legacy-compatibility", action="store_true", help="关闭迁移期 legacy id 查询")
    common.add_argument("--scenario", choices=("default", "federation", "install"), default="default", help="验收场景")
    common.add_argument("--json", action="store_true", help="输出稳定 JSON 对象")

    build = argparse.ArgumentParser(add_help=False)
    build.add_argument("--skip-examples", action="store_true", help="跳过 *EXAMPLE* 占位实体")
    build.add_argument(
        "--perspective",
        default=None,
        choices=["business", "product", "application", "data", "technical"],
        help="SHACL 视角（validate 默认 data；build 必须校验全部视角，不接受该参数）",
    )


    parser = _UsageArgumentParser(
        prog=PROG,
        description="docs-ontology 统一校验、SQLite 构建和只读查询入口",
    )
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    schema_parser = sub.add_parser("schema", help="领域 schema 初始化")
    schema_sub = schema_parser.add_subparsers(dest="schema_command", required=True, metavar="ACTION")
    schema_init = schema_sub.add_parser("init", help="从元本体模板初始化领域 schema")
    schema_init.add_argument("--domain", required=True, help="{DOC_DIR}/ontology/schema.json 路径")
    schema_init.add_argument("--repo-dir", default=None, help="REPO_DIR；缺省读取 .docsconfig 或目录名")
    action = schema_init.add_mutually_exclusive_group()
    action.add_argument("--dry-run", action="store_true", help="只预览，不写入（默认）")
    action.add_argument("--yes", action="store_true", help="确认写入")
    schema_init.add_argument("--json", action="store_true", help="输出稳定 JSON")
    definitions = schema_sub.add_parser("definitions", help="标准输入 JSON 主定义快照，输出只读身份索引")
    definitions.add_argument("--migrate-v2", action="store_true", help="从旧系统 DS Markdown 提取 DB 身份")
    schema_validate = schema_sub.add_parser("validate", help="校验元本体或领域本体")
    schema_validate.add_argument("--domain", required=True, help="{DOC_DIR}/ontology/schema.json 路径")
    schema_validate.add_argument("--scope", choices=("meta", "domain"), default="domain")
    schema_validate.add_argument("--json", action="store_true", help="输出稳定 JSON")
    generate_parser = sub.add_parser("generate", help="从已安装模型重建派生产物")
    generate_parser.add_argument("--json", action="store_true", help="输出稳定 JSON")
    sub.add_parser("build", parents=[common, build], help="校验并原子构建 SQLite")
    sub.add_parser("validate", parents=[common, build], help="直接校验 Markdown + schema.json")
    search_parser = sub.add_parser("search", parents=[common], help="FTS5 BM25 白名单章节检索")
    search_parser.add_argument("query", help="检索词")
    search_parser.add_argument("--limit", type=int, default=10, help="返回条数（默认 10）")
    search_parser.add_argument("--type", dest="type_filter", default=None, help="实体 type 过滤")
    search_parser.add_argument("--tag", dest="tag_filter", default=None, help="实体 tag 过滤")
    search_parser.add_argument("--full", action="store_true", help="返回完整章节正文")
    entity_parser = sub.add_parser("entity", parents=[common], help="按 node_key/id/兼容 id 查看实体")
    entity_parser.add_argument("identity", help="node_key、id 或兼容模式 id")
    neighbors_parser = sub.add_parser("neighbors", parents=[common], help="查询 1–3 跳入/出/双向邻域")
    neighbors_parser.add_argument("identity", help="起点身份")
    neighbors_parser.add_argument("--depth", type=_depth, default=1, help="跳数 1–3（默认 1）")
    neighbors_parser.add_argument("--direction", choices=("in", "out", "both"), default="both", help="方向（默认 both）")
    path_parser = sub.add_parser("path", parents=[common], help="查询正向显式路径（最大 3 跳）")
    path_parser.add_argument("source", help="起点身份")
    path_parser.add_argument("target", help="终点身份")
    path_parser.add_argument("--depth", "--max-depth", dest="max_depth", type=_depth, default=3, help="最大跳数 1–3（默认 3）")
    sub.add_parser("stats", parents=[common], help="SQLite 文档、章节、实体与分图边计数")
    sparql_parser = sub.add_parser("sparql", parents=[common], help="有界、只读 SPARQL 查询")
    sparql_parser.add_argument("--query", required=True, help="SPARQL 查询文本")
    return parser


def _absolute(value: Optional[str], base: Path) -> Optional[Path]:
    if not value:
        return None
    path = Path(value).expanduser()
    return path if path.is_absolute() else (base / path).resolve()


def _config(args: argparse.Namespace) -> dict[str, Any]:
    schema_path = _absolute(args.schema, Path.cwd()) or SCHEMA_PATH
    if args.docs_dir:
        doc_root = _absolute(args.docs_dir, Path.cwd())
        repo_root = doc_root.parent
        config: dict[str, Any] = {
            "repo_root": repo_root,
            "doc_root": doc_root,
            "knowledge_root": doc_root / "knowledge",
            "domain_gate": True,
        }
    else:
        repo_root = Path.cwd().resolve()
        layers = _layer_names(schema_path)
        if layers and all((repo_root / layer).is_dir() for layer in layers):
            config = {
                "repo_root": repo_root,
                "doc_roots": [repo_root / layer for layer in layers],
            }
        else:
            doc_root = repo_root
            config = {
                "repo_root": repo_root,
                "doc_root": doc_root,
                "knowledge_root": doc_root / "knowledge",
            }
    config.update({
        "schema_path": schema_path,
        "perspective": getattr(args, "perspective", None) or "data",

        "skip_examples": bool(getattr(args, "skip_examples", False)),
        "compatibility_mode": not bool(getattr(args, "no_legacy_compatibility", False)),
        "scope": getattr(args, "scope", "all"),
    })
    if getattr(args, "db_path", None):
        config["db_path"] = _absolute(args.db_path, Path.cwd())
    return config


def _validation_errors(status: str, messages: Sequence[str]) -> list[dict[str, str]]:
    if str(status) in {"PASS", "NOT_APPLICABLE", "LAYER_CROSS"}:
        return []
    visible = [message for message in messages if any(token in message for token in ("FAIL", "UNVERIFIED", "NOT_RUN", "MISSING", "ERROR"))]
    return [{"code": str(status), "message": message} for message in (visible or list(messages))]


def _configured_db_path(config: Any) -> Optional[Path]:
    explicit = config.get("db_path") if isinstance(config, dict) else None
    if explicit:
        return Path(explicit)
    if isinstance(config, dict):
        root = config.get("doc_root")
        if root is None and config.get("doc_roots"):
            root = next(iter(config["doc_roots"]), None)
        if root is None:
            root = config.get("repo_root")
        if root is not None:
            return Path(root) / ".knowledge-index" / "knowledge.sqlite3"
    return None


def _query_args(args: argparse.Namespace, config: dict[str, Any]) -> dict[str, Any]:
    db_path = _configured_db_path(config)
    common = {
        "db_path": str(db_path) if db_path is not None else None,
        "scope": config.get("scope", "all"),
    }
    command = args.command
    if command in {"build", "validate"}:
        return {
            **common,
            "docs_dir": str(config.get("doc_root") or config.get("repo_root") or ""),
            "schema": str(config.get("schema_path") or ""),
            "perspective": config.get("perspective"),
            "scope": config.get("scope"),
            "skip_examples": bool(getattr(args, "skip_examples", False)),
        }
    if command == "search":
        return {
            **common,
            "text": args.query,
            "limit": args.limit,
            "type": args.type_filter,
            "tag": args.tag_filter,
            "full": bool(args.full),
        }
    if command == "entity":
        return {**common, "identity": args.identity}
    if command == "neighbors":
        return {**common, "identity": args.identity, "depth": args.depth, "direction": args.direction}
    if command == "path":
        return {**common, "source": args.source, "target": args.target, "max_depth": args.max_depth, "forward": True}
    if command == "stats":
        return common
    if command == "sparql":
        return {**common, "query": args.query}
    return common


def _failure_coverage(config: Any) -> dict[str, Any]:
    db_path = _configured_db_path(config)
    return {
        "database": str(db_path) if db_path is not None else None,
        "graphs": [name for name, _iri in GRAPH_ROWS],
        "scope": _value_scope(config),
    }


def _perspective_coverage(command: str, config: Any) -> dict[str, Any]:
    """Report which SHACL perspectives this command actually validated."""
    schema_path = config.get("schema_path") if isinstance(config, dict) else None
    perspectives = _perspective_names(Path(schema_path) if schema_path else SCHEMA_PATH)
    if command == "build":
        return {"perspectives": list(perspectives), "perspective_scope": "all"}
    requested = config.get("perspective") if isinstance(config, dict) else None
    return {"perspectives": [requested] if requested else [], "perspective_scope": "single"}


def _validation_result(
    command: str,
    report: Any,
    *,
    query: Any,
    db_path: Optional[Path] = None,
    result: Any = None,
    config: Any = None,
) -> dict[str, Any]:

    status = report.status.value if hasattr(report.status, "value") else str(report.status)
    messages = [str(item) for item in getattr(report, "messages", ())]
    item: dict[str, Any] = {"status": status, "messages": messages}
    if db_path is not None:
        item["db_path"] = str(db_path)
    if result is not None:
        for key in ("build_id", "schema_hash", "source_hash", "quad_count"):
            value = getattr(result, key, None)
            if value is not None:
                item[key] = value
    coverage = {
        "database": str(db_path) if db_path is not None else None,
        "graphs": [name for name, _iri in GRAPH_ROWS],
        "scope": _value_scope(config),
        "scenario": getattr(config, "get", lambda *_: None)("scenario") if isinstance(config, Mapping) else None,
        "required_checks": ["structure", "relations", "identity", "perspectives", "closure"] if command == "validate" else ["all_perspectives", "closure", "provenance"],
        **_perspective_coverage(command, config if config is not None else {}),
    }
    return make_envelope(
        status=status,
        command=command,
        query=query,
        results=[item],
        coverage=coverage,
        errors=_validation_errors(status, messages),
    )



def _dependency_gate() -> tuple[bool, tuple[str, ...]]:
    missing = []
    for name in REQUIRED_DEPENDENCIES:
        try:
            importlib.import_module(name)
        except (ImportError, ModuleNotFoundError):
            missing.append(name)
    return not missing, tuple(missing)


def _missing_dependency_result(command: str, query: Any, config: Any, missing: Sequence[str]) -> dict[str, Any]:
    return make_envelope(
        status=ValidationStatus.NOT_RUN.value,
        command=command,
        query=query,
        results=[],
        coverage=_failure_coverage(config),
        errors=[{"code": "DEPENDENCY_MISSING", "message": ", ".join(missing)}],
    )


def _query_failure(command: str, query: Any, code: str, message: str, config: Any) -> dict[str, Any]:
    errors = [{"code": code, "message": message}] if message else []
    return make_envelope(
        status=code,
        command=command,
        query=query,
        results=[],
        coverage=_failure_coverage(config),
        errors=errors,
    )

def _emit(result: Any, *, as_json: bool) -> None:
    if as_json:
        sys.stdout.write(emit_json(result))
    else:
        sys.stdout.write(render_text(result))


def _ontology_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _docsconfig_repo_dir(start: Path) -> Optional[str]:
    for directory in (start, *start.parents):
        path = directory / ".docsconfig"
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() == "REPO_DIR":
                return value.strip().strip('"').strip("'")
    return None


def _schema_init(args: argparse.Namespace) -> int:
    from modules.knowledge.ontology.engine.compose import validate_extension
    from modules.knowledge.ontology.engine.schema import Schema, load_schema

    target = _absolute(args.domain, Path.cwd())
    if target is None:
        raise ConfigError("schema init requires --domain")
    if target.exists():
        raise ConfigError(f"domain schema already exists: {target}")
    repo_dir = args.repo_dir or _docsconfig_repo_dir(Path.cwd()) or target.parent.parent.name or Path.cwd().name
    model_root = _ontology_root() / "model"
    template_path = model_root / "templates" / "schema-template.json"
    meta_path = model_root / "schemas" / "schema.json"
    template = template_path.read_text(encoding="utf-8")
    meta_hash = hashlib.sha256(meta_path.read_bytes()).hexdigest()
    text = template.replace("{{REPO_DIR}}", repo_dir).replace("{{META_SCHEMA_HASH}}", meta_hash)
    text = text.replace("{{META_SCHEMA_SHA256}}", meta_hash)
    data = json.loads(text)

    report = validate_extension(load_schema(meta_path), Schema(data, target))
    if report.status.value != "PASS":
        raise ConfigError("generated schema seed is invalid: " + "; ".join(report.messages))
    written = bool(args.yes)
    if written:
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(f".{target.name}.tmp")
        temporary.write_text(text, encoding="utf-8")
        os.replace(temporary, target)
    payload = {
        "status": "OK",
        "command": "schema init",
        "dry_run": not written,
        "path": str(target),
        "repo_dir": repo_dir,
        "extends_sha256": meta_hash,
    }
    if args.json:
        sys.stdout.write(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")
    else:
        mode = "would write" if not written else "wrote"
        sys.stdout.write(f"{mode} {target}\n")
    return 0


def _schema_validate(args: argparse.Namespace) -> int:
    from modules.knowledge.ontology.engine.compose import validate_extension
    from modules.knowledge.ontology.engine.schema import load_domain_schema, load_schema

    meta = load_schema(_ontology_root() / "model" / "schemas" / "schema.json")
    domain_path = _absolute(args.domain, Path.cwd())
    if args.scope == "meta":
        report = ValidationReport(ValidationStatus.PASS, ())
        schema_id = str(meta["ontology_id"])
        id = schema_id
    else:
        domain = load_domain_schema(domain_path.parent.parent) if domain_path is not None else None
        report = validate_extension(meta, domain)
        schema_id = str(meta["ontology_id"])
        id = str(domain["ontology_id"]) if domain is not None else None
    item = {
        "status": report.status.value,
        "scope": args.scope,
        "schema_id": schema_id,
        "id": id,
        "messages": list(report.messages),
    }
    payload = make_envelope(
        status=report.status.value,
        command="schema validate",
        query={"scope": args.scope, "domain": str(domain_path or "")},
        results=[item],
        coverage={"graphs": [name for name, _iri in GRAPH_ROWS], "scope": args.scope},
        errors=[] if report.status.value == "PASS" else [{"code": report.status.value, "message": message} for message in report.messages],
    )
    if args.json:
        sys.stdout.write(emit_json(payload))
    else:
        sys.stdout.write(render_text(payload))
    return exit_code_for_status(report.status.value)


def _execute_command(args: argparse.Namespace, pipeline_loader=None) -> Any:
    config = _config(args)
    query = _query_args(args, config)
    available, missing = _dependency_gate()
    if not available:
        return _missing_dependency_result(args.command, query, config, missing)

    if args.command in {"build", "validate"}:
        if pipeline_loader is None:
            pipeline = importlib.import_module("modules.knowledge.ontology.engine.pipeline")
        else:
            pipeline = pipeline_loader()
        if args.command == "build":
            result = pipeline.build_database(config)
            return _validation_result(
                "build",
                result.report,
                query=query,
                db_path=result.db_path,
                result=result,
                config=config,
            )
        report = pipeline.validate_direct(config)
        return _validation_result(
            "validate",
            report,
            query=query,
            db_path=_configured_db_path(config),
            config=config,
        )


    if args.command == "sparql":
        sparql_module = importlib.import_module("modules.knowledge.ontology.query.sparql")
        parsed = sparql_module.parse_sparql(args.query)
        coverage = _failure_coverage(config)
        rejected = sparql_module.preflight_sparql(parsed, coverage=coverage)
        if rejected is not None:
            return rejected
        query_module = importlib.import_module("modules.knowledge.ontology.query.api")
        return sparql_module.execute_sparql(
            query_module.load_dataset(config),
            parsed,
            coverage=coverage,
        )

    query_module = importlib.import_module("modules.knowledge.ontology.query.api")
    if args.command == "search":
        return query_module.search(
            config,
            args.query,
            limit=args.limit,
            type_filter=args.type_filter,
            tag_filter=args.tag_filter,
            full=args.full,
        )
    if args.command == "entity":
        return query_module.entity(config, args.identity)
    if args.command == "neighbors":
        return query_module.neighbors(config, args.identity, depth=args.depth, direction=args.direction)
    if args.command == "path":
        return query_module.path(config, args.source, args.target, max_depth=args.max_depth)
    if args.command == "stats":
        return query_module.stats(config)
    raise ValueError(f"未知命令: {args.command}")


def main(argv: Optional[Sequence[str]] = None, *, pipeline_loader=None, schema_handlers=None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:
        code = exc.code
        return 0 if code is None else (code if isinstance(code, int) else 1)
    command = args.command
    if command == "generate":
        return generate(as_json=args.json)
    if command == "build" and getattr(args, "perspective", None):
        parser.print_usage(sys.stderr)
        sys.stderr.write(f"{PROG}: error: build 必须校验全部五个视角，不接受 --perspective\n")
        return EXIT_USAGE
    try:
        if command == "schema":
            if args.schema_command == "definitions":
                from modules.knowledge.ontology.model.src.definitions import migrate_v2_store, parse_snapshot

                read = migrate_v2_store if args.migrate_v2 else parse_snapshot
                try:
                    print(json.dumps(read(sys.stdin.read()), ensure_ascii=False, sort_keys=True))
                except (KeyError, TypeError, ValueError) as exc:
                    print(f"主定义校验失败 {exc}", file=sys.stderr)
                    return 1
                return 0
            handlers = schema_handlers or {"init": _schema_init, "validate": _schema_validate}
            return handlers[args.schema_command](args)
        result = _execute_command(args, pipeline_loader)

    except ConfigError as exc:
        sys.stderr.write(f"{PROG}: error: {exc}\n")
        return EXIT_USAGE
    except FileNotFoundError as exc:
        config = _config(args)
        result = _query_failure(command, _query_args(args, config), "NOT_FOUND", str(exc), config)
    except sqlite3.Error as exc:
        config = _config(args)
        result = _query_failure(command, _query_args(args, config), "UNVERIFIED", f"SQLite 查询失败: {exc}", config)
    except UnsupportedRequestError as exc:
        config = _config(args)
        result = _query_failure(command, _query_args(args, config), "UNSUPPORTED", str(exc), config)
    except ValueError as exc:
        # Internal invariant or configuration break: never report it as a
        # closed capability answer.
        config = _config(args)
        result = _query_failure(command, _query_args(args, config), "UNVERIFIED", str(exc), config)

    except (OSError, UnicodeError, TypeError, RuntimeError) as exc:
        config = _config(args)
        result = _query_failure(command, _query_args(args, config), "UNVERIFIED", str(exc), config)
    _emit(result, as_json=bool(getattr(args, "json", False)))
    status = result.get("status") if isinstance(result, dict) else getattr(result, "status", None)
    if command in {"validate", "build"}:
        if str(status).upper() in {"FAIL", "UNVERIFIED", "NOT_RUN", "INCOMPLETE"}:
            return 0 if str(status).upper() in {"PASS", "NOT_APPLICABLE", "LAYER_CROSS"} else (1 if str(status).upper() == "FAIL" else 2)
    return exit_code_for_status(status)


if __name__ == "__main__":
    raise SystemExit(main())
