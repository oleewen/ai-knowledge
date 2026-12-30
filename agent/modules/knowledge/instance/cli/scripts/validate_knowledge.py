#!/usr/bin/env python3
"""Unified read-only knowledge validation CLI."""
import argparse
import json
from pathlib import Path
from knowledge_validation.core import validate, render, Report


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def validate_definitions(text):
    from modules.knowledge.ontology.model.src.definitions import decode_snapshot, preview

    report = Report()
    warnings = []
    try:
        snapshot = decode_snapshot(text)
        if isinstance(snapshot, dict) and isinstance(snapshot.get("model"), str):
            report.context["model"] = snapshot["model"]
        graph = preview(snapshot)
    except ValueError as exc:
        report.add("definitions", "FAIL", "stdin", "definitions.preview", str(exc))
    else:
        report.add("definitions", "PASS", "stdin", "definitions.preview",
                   f"主定义预览通过，可见身份 {len(graph)} 个",
                   ["仅校验输入快照，不验证生产库或实际执行"])
        if snapshot["model"] == "definitions-2":
            for key, item in sorted(graph.items()):
                if item["type"] == "BSD" and item.get("authorization") == "UNVERIFIED":
                    report.add("definitions", "UNVERIFIED", key, "definitions.bsd.authorization",
                               "可见范围内缺少核实业务子域授权所需的证据")
                if item["type"] in ("DC", "UC"):
                    rule = "definitions.dc.dependency_cycle" if item["type"] == "DC" else "definitions.uc.dc_paths"
                    for message in item.get("warnings", []):
                        warnings.append(dict(object=key, rule=rule, evidence=message))
    result = dict(report.finish(), scenario="definitions", required_checks=["definitions"])
    if warnings:
        result["warnings"] = warnings
    return result


def main(argv=None):
    import sys
    argv = sys.argv[1:] if argv is None else argv
    parser=Parser(description=__doc__)
    parser.add_argument('--definitions', action='store_true', help='仅从 stdin 只读校验候选主定义快照')
    parser.add_argument('--repo',type=Path,default=Path.cwd())
    parser.add_argument('--bundle')
    parser.add_argument('--layer')
    parser.add_argument('--file',action='append',default=[])
    parser.add_argument('--scope',action='append',default=[],help='文档根内的目录，可重复')
    parser.add_argument('--consumer-root',action='append',default=[],help='追加消费库文档根，可重复；递归已登记 child')
    parser.add_argument('--move-identity',help='只读预览需要变更归属的 MS/API 完整身份')
    parser.add_argument('--to-owner',help='迁移预览的新 APP 或完整 MS 身份')
    parser.add_argument('--json',action='store_true',help='stdout 仅输出一个 JSON 报告')
    parser.add_argument('--scenario', choices=('default','federation','install'), default='default', help='验收场景')
    parser.add_argument('--write', action='store_true', help='已废弃；校验全程只读')
    parser.add_argument('--build-db', action='store_true', help='已废弃；构建请用 kn-ontology build')
    parser.add_argument('--generate', action='store_true', help='已废弃；派生请用 kn-ontology generate')
    try:
        args=parser.parse_args(argv)
        if args.definitions:
            if set(argv) - {"--definitions", "--json"}:
                raise ValueError("--definitions 只能单用或与 --json 同用")
            result = validate_definitions(sys.stdin.read())
            print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else render(result))
            if not args.json:
                for warning in result.get("warnings", []):
                    print(f"[WARNING] {warning['rule']} {warning['object']}: {warning['evidence']}")
            return {"PASS": 0, "FAIL": 1, "INCOMPLETE": 2}[result["status"]]
        if args.write or args.build_db or args.generate:
            raise ValueError('校验入口只读；构建用 knowledge_ontology.py build，派生用 generate.py')
        if bool(args.move_identity)!=bool(args.to_owner):
            raise ValueError('--move-identity 与 --to-owner 必须同时给出')
        result=validate(args.repo,args.bundle,args.layer,args.file,args.scope,args.consumer_root,args.move_identity,args.to_owner)
        result['scenario']=args.scenario
        result['scope']={'directories':list(args.scope),'files':list(args.file),'consumer_roots':list(args.consumer_root),'partial':bool(args.scope or args.file or args.consumer_root)}
        result['required_checks'] = ['structure','relations','identity'] if args.scenario == 'default' else ['structure','relations','identity','federation']
        if args.scenario == 'install':
            result['required_checks'].append('install')
            checks = result.setdefault('checks', [])
            if not any(str(item.get('domain') or item.get('check') or '') == 'install' for item in checks if isinstance(item, dict)):
                checks.append({
                    'domain': 'install',
                    'status': 'NOT_RUN',
                    'object': str(args.repo),
                    'rule': 'install.required',
                    'evidence': '安装验收检查项未提供；影响当前结论，按未完成报告',
                    'limits': [],
                })
                summary = result.setdefault('summary', {})
                summary['NOT_RUN'] = int(summary.get('NOT_RUN', 0) or 0) + 1
                result['status'] = 'INCOMPLETE'
        # Keep out-of-scope gaps separate from the current evidence.
        result.setdefault('out_of_scope_gaps', [])
        if args.scope or args.file:
            result['out_of_scope_gaps'].append({'scope': args.scope or args.file, 'covered': False, 'reason': '当前范围外未执行全联邦覆盖'})
    except (ValueError, RuntimeError) as exc:
        report=Report(); report.add('context','FAIL','CLI','context.arguments',str(exc)); result=report.finish()
    if result.get('status') == 'FAIL' or result.get('summary',{}).get('FAIL'):
        code = 1
    elif result.get('status') in ('INCOMPLETE','NOT_RUN') or result.get('summary',{}).get('UNVERIFIED') or result.get('summary',{}).get('NOT_RUN'):
        code = 2
    else:
        code = 0
    print(json.dumps(result,ensure_ascii=False,indent=2) if '--json' in argv else render(result))
    return code


if __name__=='__main__':
    raise SystemExit(main())
