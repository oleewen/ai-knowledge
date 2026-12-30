#!/usr/bin/env python3
"""Thin kn-distill orchestration over Distill, Overview and Federation public APIs."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[3]
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))

from modules.knowledge.authoring.authoring import overview  # noqa: E402
from modules.knowledge.authoring.production import distill  # noqa: E402
from modules.knowledge.instance import document  # noqa: E402


def _digest(payload: dict) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _candidate(raw: str) -> distill.DistillCandidate:
    key, text, layer, owner = raw.split("|", 3)
    return distill.DistillCandidate(key, text, layer, owner=owner)


def _overrides(items):
    result = {}
    for item in items:
        if "=" not in item:
            raise ValueError("--source 须为 子库ID=来源")
        key, value = item.split("=", 1)
        key, value = key.strip(), value.strip()
        if not key or not value or key in result:
            raise ValueError("--source 子库 ID 重复或为空")
        result[key] = value
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kn-distill")
    parser.add_argument("action", choices=("preview", "apply"))
    parser.add_argument("--doc", required=True)
    parser.add_argument("--target-layer")
    parser.add_argument("--source-layer")
    parser.add_argument("--candidate", action="append", default=[])
    parser.add_argument("--receipt", type=Path, help="应用回执 JSON 数组，由系统库核对")
    parser.add_argument("--rule", type=Path, help="系统门槛规则 JSON，按身份、入口和生效时间核对")
    parser.add_argument("--overview")
    parser.add_argument("--target", help="回执对应的副标题链接")
    parser.add_argument("--approve")
    parser.add_argument("--source", action="append", default=[],
                        help="显式子库来源，重复给出 子库ID=local|分支|提交|path:目录")
    parser.add_argument("--scope", action="append", default=[],
                        help="明确局部提炼范围，可重复或逗号分隔子库 ID")
    parser.add_argument("--workspace", help="本地工作副本搜索根目录")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--formal", dest="mode", action="store_const", const=True)
    mode.add_argument("--local", dest="mode", action="store_const", const=False)
    args = parser.parse_args(argv)
    try:
        formal = True if args.mode is None else args.mode
        overrides = _overrides(args.source)
        scope = distill.attribution_scope(
            args.doc, receipt=args.receipt, formal=formal, sources=overrides,
            scope=args.scope, workspace=args.workspace)
        new_scope = scope.get("structure") == "knowledge-v1"
        if new_scope:
            target_layer = scope.get("target_layer") or args.target_layer
            source_layer = scope.get("source_layer") or args.source_layer
            if args.target_layer and scope.get("target_layer") and args.target_layer != scope["target_layer"]:
                raise ValueError("目标层与知识库元数据不符")
            if args.source_layer and scope.get("source_layer") and args.source_layer != scope["source_layer"]:
                raise ValueError("源层与知识库元数据不符")
        else:
            target_layer, source_layer = args.target_layer, args.source_layer
        if not target_layer or not source_layer:
            raise ValueError("缺少 --target-layer / --source-layer")
        candidates = [_candidate(item) for item in args.candidate]
        if new_scope:
            owner_map = scope.get("owner_map", {})
            candidates = [
                distill.DistillCandidate(item.key, item.text, item.source_layer,
                                         owner=owner_map.get(item.owner, item.owner))
                for item in candidates
            ]
        if args.receipt:
            root = Path(args.doc).resolve()
            if candidates or (source_layer, target_layer) != ("application", "system"):
                raise ValueError("回执仅允许应用到系统，不能混用普通候选")
            if args.action == "apply" and Path.cwd() != root:
                raise ValueError("请在系统文档根目录确认回执")
            source = args.receipt.resolve()
            receipt_state, receipt_bytes = document.snapshot(source.parent, source.name)
            rows = json.loads(receipt_bytes)
            inputs = {str(source): receipt_state}
            rule = None
            if args.rule:
                rule_path = str(args.rule.resolve().relative_to(root))
                inputs[rule_path], rule_bytes = document.snapshot(root, rule_path)
                rule = json.loads(rule_bytes)
                if not isinstance(rule, dict):
                    raise ValueError("规则须为 JSON 对象")
            candidates, reports, gaps = distill.review_receipts(rows, scope, rule)
        elif args.rule:
            raise ValueError("规则须配合应用回执")
        state = None
        existing = {}
        table = None
        overview_text = ""
        if args.overview:
            if args.receipt:
                relative = str(Path(args.overview).resolve().relative_to(root))
                if Path(relative).name != "overview.md":
                    raise ValueError("回执只能写入系统 overview.md")
                state, raw = document.snapshot(root, relative)
                overview_text = raw.decode("utf-8")
            else:
                path = Path(args.overview)
                root, relative = path.parent, path.name
                state, raw = document.snapshot(root, relative)
                overview_text = raw.decode()
            table = overview.parse_table(overview_text)
            existing = {
                item.key: distill.DistillCandidate(item.key, item.text, source_layer)
                for item in table.items
            }
        plan = distill.compare(
            target_layer, source_layer, candidates, existing,
            scope=set(scope["owners"]), readable=bool(scope["readable"]),
        )
        payload = {
            "writes": False,
            "scope": list(plan.scope),
            "replace_keys": list(plan.replace_keys),
            "preserved_keys": list(plan.preserved_keys),
            "gaps": list(plan.gaps),
            "writable": plan.writable,
            "owners": scope["owners"],
        }
        if new_scope:
            payload["structure"] = "knowledge-v1"
            payload["partial"] = bool(scope.get("partial"))
            payload["coverage"] = scope.get("coverage")
            payload["sources"] = scope.get("sources", [])
            payload["warnings"] = scope.get("warnings", [])
            payload["gaps"].extend(
                gap for gap in scope.get("gaps", []) if gap not in payload["gaps"])
            payload["writable"] = plan.writable
        if args.target and (not args.receipt or not overview.linked(overview_text)):
            raise ValueError("--target 仅用于链接表回执")
        if overview.linked(overview_text):
            updated, payload["review"] = overview.append_entries(overview_text, [
                (args.target or c.key, overview.marked(c.text, "U")) for c in candidates if c.owner in plan.scope])
        if args.receipt:
            payload["receipts"] = reports
            payload["gaps"].extend(gaps)
            payload["writable"] = plan.writable and bool(candidates)
        payload["approval"] = _digest(dict(
            plan=payload, root=str(root), inputs=locals().get("inputs"),
            link=args.target,
            target=relative if args.overview else None, baseline=state,
        )) if args.receipt else _digest(dict(
            plan=payload, candidates=args.candidate,
            target=str(Path(args.overview).resolve()) if args.overview else None,
            baseline=overview_text,
        ))
        if args.action == "preview":
            print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
            return 0
        if not payload["writable"]:
            print("覆盖不完整，拒绝写入", file=sys.stderr)
            return 1
        if not args.approve or args.approve != payload["approval"]:
            print("缺少批准摘要或摘要失配", file=sys.stderr)
            return 1
        if not args.overview or table is None:
            print("缺少 overview 写入目标", file=sys.stderr)
            return 1
        if not overview.linked(overview_text):
            by_key = {item.key: item for item in candidates if item.owner in plan.scope}
            incoming = []
            for key in plan.replace_keys:
                candidate = by_key[key]
                if args.receipt and key in existing and candidate.text == existing[key].text:
                    continue
                incoming.append(overview.OverviewItem(key, candidate.text, ("U",) if key in existing else ("A",)))
            merged = overview.merge_delta(table.items, incoming) if incoming else table
            updated = overview.replace_table(overview_text, merged) if incoming else overview_text
        change = document.preview_body(overview_text, 0, len(raw), updated)
        if change.changed:
            document.apply_preview(root, relative, change, state)
        payload["writes"] = change.changed
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
