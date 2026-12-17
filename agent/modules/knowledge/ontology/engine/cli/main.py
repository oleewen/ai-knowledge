"""语义引擎命令：validate、generate、build、query。validate 只读。"""
from __future__ import annotations

import argparse
import importlib
import json
import sys
from pathlib import Path

EXIT_USAGE = 3
_BOOTED = False


def _repo_root() -> Path:
    here = Path(__file__).resolve()
    direct = (
        Path("modules")
        / "knowledge"
        / "ontology"
        / "model"
        / "schemas"
        / "schema.json"
    )
    nested = Path("agent") / direct
    for parent in here.parents:
        if (parent / nested).is_file():
            return parent
    for parent in here.parents:
        if (parent / direct).is_file():
            return parent
    raise RuntimeError(f"repository root not found from {here}")


REPO_ROOT = _repo_root()
AGENT_ROOT = REPO_ROOT / "agent" if (REPO_ROOT / "agent").is_dir() else REPO_ROOT
SCHEMA_PATH = (
    AGENT_ROOT
    / "modules"
    / "knowledge"
    / "ontology"
    / "model"
    / "schemas"
    / "schema.json"
)
_SRC = Path(__file__).resolve().parents[1] / "src"
_SCRIPTS = AGENT_ROOT / "skills" / "docs-ontology" / "scripts"


def _boot() -> None:
    global _BOOTED
    if _BOOTED:
        return
    for path in (_SCRIPTS, _SRC):
        text = str(path)
        if text in sys.path:
            sys.path.remove(text)
        sys.path.insert(0, text)
    _BOOTED = True


class _UsageArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        self.print_usage(sys.stderr)
        self.exit(EXIT_USAGE, f"{self.prog}: error: {message}\n")


def _layer_names(path: Path = SCHEMA_PATH) -> tuple[str, ...]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return ()
    layers = data.get("classes", {}).get("layers", []) if isinstance(data, dict) else []
    if not isinstance(layers, list) or not all(isinstance(item, str) and item for item in layers):
        return ()
    return tuple(layers)


def _config(args: argparse.Namespace) -> dict:
    if args.docs_dir:
        doc_root = Path(args.docs_dir).expanduser().resolve()
        return {
            "repo_root": doc_root.parent,
            "doc_root": doc_root,
            "knowledge_root": doc_root / "knowledge",
            "schema_path": args.schema,
            "perspective": args.perspective,
            "skip_examples": args.skip_examples,
        }
    schema_path = Path(args.schema) if args.schema else SCHEMA_PATH
    return {
        "repo_root": REPO_ROOT,
        "doc_roots": [REPO_ROOT / layer for layer in _layer_names(schema_path)],
        "schema_path": schema_path,
        "perspective": args.perspective,
        "skip_examples": args.skip_examples,
    }


def _dependency_gate() -> tuple[bool, tuple[str, ...]]:
    try:
        pipeline = importlib.import_module("ontology.pipeline")
    except (ImportError, ModuleNotFoundError) as exc:
        return False, (str(exc),)
    return pipeline.dependencies_available()


def _print_report(report, *, as_json: bool) -> None:
    if as_json:
        print(json.dumps({
            "status": report.status.value,
            "exit_code": report.exit_code,
            "messages": list(report.messages),
            "error_code": "DEPENDENCY_MISSING" if any("DEPENDENCY_MISSING" in message for message in report.messages) else None,
        }, ensure_ascii=False, sort_keys=True))
        return
    print(f"[{report.status.value}] exit_code={report.exit_code}")
    for message in report.messages:
        print(message)


def _print_fail(message: str, *, as_json: bool) -> None:
    if as_json:
        print(json.dumps({
            "status": "FAIL",
            "exit_code": 1,
            "error_code": None,
            "messages": [message],
        }, ensure_ascii=False, sort_keys=True))
        return
    print("[FAIL] exit_code=1")
    print(message)


def _missing(as_json: bool, missing: tuple[str, ...]) -> int:
    if as_json:
        print(json.dumps({
            "status": "NOT_RUN",
            "exit_code": 2,
            "error_code": "DEPENDENCY_MISSING",
            "missing": list(missing),
        }, ensure_ascii=False, sort_keys=True))
    else:
        print(f"[NOT_RUN] DEPENDENCY_MISSING: {', '.join(missing)}", file=sys.stderr)
    return 2


def _model_path(config: dict) -> Path:
    value = config.get("schema_path")
    return Path(value) if value else SCHEMA_PATH


def _domain_file(config: dict) -> Path | None:
    """单库才有领域扩展文件。四层校验不在这里拦截。"""
    doc_root = config.get("doc_root")
    if doc_root is None:
        return None
    domain = Path(doc_root) / "ontology" / "schema.json"
    return domain if domain.is_file() else None


def _reject_bad_domain_digest(config: dict, domain: Path, *, as_json: bool) -> int | None:
    """摘要失配在导入图引擎之前失败，并且不写目录。"""
    from schema import check_domain_model

    try:
        check_domain_model(_model_path(config), domain)
    except _loader_error() as exc:
        _print_fail(str(exc), as_json=as_json)
        return 1
    return None


def _read_model_source(config: dict) -> None:
    from ontology.schema import Schema
    from graph import read_sources

    read_sources(Schema({}, _model_path(config)), REPO_ROOT)


def _validate_parser() -> _UsageArgumentParser:
    parser = _UsageArgumentParser(description="语义引擎直接校验（Markdown + schema.json）")
    parser.add_argument("--skip-examples", action="store_true", help="跳过 *EXAMPLE* 占位实体")
    parser.add_argument(
        "--perspective",
        default="data",
        choices=["business", "product", "application", "data", "technical"],
        help="SHACL 视角（默认 data）",
    )
    parser.add_argument("--docs-dir", help="单库 DOC_DIR；缺省校验仓库四层")
    parser.add_argument("--schema", help="schema.json 路径")
    parser.add_argument("--build-db", action="store_true", help="校验通过后原子构建 SQLite")
    parser.add_argument("--json", action="store_true", help="输出稳定 JSON")
    return parser


def _validate(argv: list[str], *, persist: bool = False) -> int:
    parser = _validate_parser()
    args = parser.parse_args(argv)
    config = _config(args)
    domain = _domain_file(config)
    if domain is not None:
        rejected = _reject_bad_domain_digest(config, domain, as_json=args.json)
        if rejected is not None:
            return rejected
    available, missing = _dependency_gate()
    if not available:
        return _missing(args.json, missing)
    try:
        if domain is not None:
            _read_model_source(config)
        pipeline = importlib.import_module("ontology.pipeline")
        if persist or args.build_db:
            report = pipeline.build_database(config).report
        else:
            report = pipeline.validate_direct(config)
        _print_report(report, as_json=args.json)
        return report.exit_code
    except _loader_error() as exc:
        _print_fail(str(exc), as_json=args.json)
        return 1
    except (OSError, UnicodeError, ValueError, TypeError, RuntimeError) as exc:
        if args.json:
            print(json.dumps({
                "status": "NOT_RUN",
                "exit_code": EXIT_USAGE,
                "error": str(exc),
            }, ensure_ascii=False, sort_keys=True))
        else:
            print(f"[ERROR] {exc}", file=sys.stderr)
        return EXIT_USAGE


def _loader_error():
    from schema import _loader

    return _loader().ModelIntegrityError


def _generate(argv: list[str]) -> int:
    parser = _UsageArgumentParser(description="只把派生产物写到 --output")
    parser.add_argument("--output", required=True, help="派生产物目录")
    parser.add_argument("--schema", help="schema.json 路径")
    args = parser.parse_args(argv)
    available, missing = _dependency_gate()
    if not available:
        return _missing(False, missing)
    schema_path = Path(args.schema) if args.schema else SCHEMA_PATH
    try:
        from schema import derive_artifacts

        derive_artifacts(schema_path, args.output)
    except (OSError, UnicodeError, ValueError, TypeError, RuntimeError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return EXIT_USAGE
    return 0


def _query(argv: list[str]) -> int:
    from query import dispatch

    return dispatch(argv)


def main(argv=None) -> int:
    """validate、generate、build、query。validate 默认不写目录。"""
    _boot()
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0].startswith("-"):
        args = ["validate", *args]
    command, rest = args[0], args[1:]
    if command == "validate":
        return _validate(rest, persist=False)
    if command == "generate":
        return _generate(rest)
    if command == "build":
        return _validate(rest, persist=True)
    if command == "query":
        return _query(rest)
    print(f"[ERROR] 未知命令: {command}", file=sys.stderr)
    return EXIT_USAGE


if __name__ == "__main__":
    raise SystemExit(main())
