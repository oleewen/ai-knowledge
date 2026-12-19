"""Instance commands: identity, check/preview, export and validate.

Thin command adapter over the three core Instance packages. It never loads
Ontology Engine/Storage/Query, Federation, skills or dev tooling.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Optional, Sequence

from modules.knowledge.instance import identity as identity_api
from modules.knowledge.instance.document import (
    BaselineConflict,
    DocumentError,
    Preview,
    apply_preview,
    preview_body,
    preview_fields,
    preview_section,
    snapshot,
    view,
)
from modules.knowledge.instance.exchange import (
    Batch,
    BatchError,
    build_batch,
    entity_from_text,
    read_batch,
    validate_batch,
    write_batch,
)

PROG = "knowledge-instance"
PROTOCOL_VERSION = "1"
EXIT_OK = 0
EXIT_USAGE = 3


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        self.print_usage(sys.stderr)
        self.exit(EXIT_USAGE, f"{self.prog}: error: {message}\n")


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog=PROG, description="knowledge instance 身份、文档、批次命令")
    parser.add_argument("--json", action="store_true", help="输出稳定 JSON")
    common = _Parser(add_help=False)
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="输出稳定 JSON")
    sub = parser.add_subparsers(dest="command", required=True)
    identity_parser = sub.add_parser("identity", parents=[common], help="解析限定身份")
    identity_parser.add_argument("entity", help="局部 ID")
    identity_parser.add_argument("--host", default="", help="已核实宿主链（如 APP-1 或 APP-1/MS-1）")

    check_parser = sub.add_parser("check", parents=[common], help="只读检查文档字段与结构")
    check_parser.add_argument("path", help="文档路径")

    preview_parser = sub.add_parser("preview", parents=[common], help="预览字段或正文局部变更（不写文件）")
    preview_parser.add_argument("path")
    preview_parser.add_argument("--field", action="append", default=[], help="字段=值（JSON 值）")
    preview_parser.add_argument("--section", default=None, help="章节标题")
    preview_parser.add_argument("--body", default=None, help="替换正文内容（配合 --section）")

    apply_parser = sub.add_parser("apply", parents=[common], help="按基线原子应用已预览字段变更")
    apply_parser.add_argument("path")
    apply_parser.add_argument("--field", action="append", default=[])

    export_parser = sub.add_parser("export", parents=[common], help="导出标准实体批次")
    export_parser.add_argument("output", help="输出目录")
    export_parser.add_argument("--entity", action="append", default=[], help="实体 Markdown 路径")

    validate_parser = sub.add_parser("validate", parents=[common], help="只读核验标准批次目录")
    validate_parser.add_argument("directory")
    return parser


def _json_scalar(text: str) -> Any:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def _field_changes(items: Sequence[str]) -> dict[str, Any]:
    output: dict[str, Any] = {}
    for item in items:
        key, sep, value = item.partition("=")
        if not sep or not key:
            raise DocumentError(f"字段变更格式应为 key=value: {item}")
        output[key] = _json_scalar(value)
    return output


def _emit(payload: dict[str, Any], as_json: bool) -> int:
    if as_json:
        sys.stdout.write(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")
    else:
        sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    return EXIT_OK


def _fail(code: str, message: str, as_json: bool) -> int:
    payload = {"status": code, "exit_code": EXIT_USAGE, "error": message}
    if as_json:
        sys.stdout.write(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")
    else:
        sys.stderr.write(f"{PROG}: {message}\n")
    return EXIT_USAGE


def _command_identity(args) -> dict[str, Any]:
    try:
        scoped = identity_api.identity(args.entity, args.host)
    except identity_api.IdentityError as exc:
        return {"status": "UNVERIFIED", "entity": args.entity, "host": args.host, "error": str(exc)}
    return {"status": "PASS", "id": scoped, "local_id": identity_api.local_id(scoped)}


def _command_check(args) -> dict[str, Any]:
    path = Path(args.path)
    if not path.is_file():
        raise DocumentError(f"文件不存在: {path}")
    text = path.read_text(encoding="utf-8")
    parsed = view(text)
    fields = parsed.fields
    required = ("id", "type", "title", "description", "hierarchy")
    missing = [name for name in required if not str(fields.get(name) or "").strip()]
    return {
        "status": "PASS" if not missing else "FAIL",
        "path": str(path),
        "id": fields.get("id"),
        "hierarchy": fields.get("hierarchy"),
        "missing": missing,
        "fields": sorted(parsed.metadata.keys()),
        "body_bytes": len(parsed.body.encode("utf-8")),
        "body_start": parsed.body_start,
    }


def _preview_for(args) -> Preview:
    path = Path(args.path)
    text = path.read_text(encoding="utf-8")
    if args.section is not None:
        return preview_section(text, args.section, args.body or "")
    if args.body is not None:
        parsed = view(text)
        raw = text.encode("utf-8")
        return preview_body(text, parsed.body_start, len(raw), args.body)
    changes = _field_changes(args.field)
    return preview_fields(text, changes)


def _command_preview(args) -> dict[str, Any]:
    preview = _preview_for(args)
    payload = preview.to_dict()
    payload["status"] = "PASS"
    payload["path"] = args.path
    return payload


def _command_apply(args) -> dict[str, Any]:
    path = Path(args.path).resolve()
    root = path.parent
    relative = path.name
    text = path.read_text(encoding="utf-8")
    preview = preview_fields(text, _field_changes(args.field))
    snapshot_state, _current = snapshot(root, relative)
    state = apply_preview(root, relative, preview, snapshot_state)
    return {"status": "PASS", "path": str(path), "digest": state.digest, "mtime_ns": state.mtime_ns}


def _command_export(args) -> dict[str, Any]:
    entities = []
    for item in args.entity:
        path = Path(item)
        if not path.is_file():
            raise BatchError(f"实体不存在: {path}")
        entities.append(entity_from_text(path.read_text(encoding="utf-8"), source_path=str(path)))
    batch = build_batch(entities, coverage={"scope": [str(Path(item).parent) for item in args.entity]})
    written = write_batch(batch, Path(args.output))
    return {"status": "PASS", "directory": args.output, "files": [str(p) for p in written],
            "entities": len(entities), "batch_digest": batch.batch_digest}


def _command_validate(args) -> dict[str, Any]:
    batch = read_batch(Path(args.directory))
    return {"status": "PASS", "directory": args.directory, "entities": len(batch.entities),
            "sources": len(batch.sources), "batch_digest": batch.batch_digest}


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:
        code = exc.code
        return 0 if code is None else (code if isinstance(code, int) else 1)
    try:
        if args.command == "identity":
            payload = _command_identity(args)
        elif args.command == "check":
            payload = _command_check(args)
        elif args.command == "preview":
            payload = _command_preview(args)
        elif args.command == "apply":
            payload = _command_apply(args)
        elif args.command == "export":
            payload = _command_export(args)
        elif args.command == "validate":
            payload = _command_validate(args)
        else:
            return _fail("UNSUPPORTED", f"未知命令: {args.command}", args.json)
    except BaselineConflict as exc:
        if args.json:
            sys.stdout.write(json.dumps({"status": "CONFLICT", "exit_code": EXIT_USAGE, "error": str(exc)},
                                        ensure_ascii=False, sort_keys=True) + "\n")
            return EXIT_USAGE
        return _fail("CONFLICT", str(exc), False)
    except (DocumentError, BatchError, identity_api.IdentityError, OSError, ValueError) as exc:
        return _fail("UNSUPPORTED", str(exc), bool(getattr(args, "json", False)))
    return _emit(payload, bool(getattr(args, "json", False)))


__all__ = ["PROTOCOL_VERSION", "build_parser", "main"]
