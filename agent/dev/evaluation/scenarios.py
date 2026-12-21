"""Repository scenarios with independent grading."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil

from execution import execution_error, invoke, publish

HERE = Path(__file__).resolve().parent
CASES = json.loads((HERE.parent / "testing/behavior-evals/scenarios.json").read_text())


def grade(case, run_dir, args):
    if not args.executor and not os.getenv("CODEX_API_KEY"):
        return "not_run", None, "CODEX_API_KEY missing"
    meta = run_dir / "meta"
    shutil.copytree(HERE.parents[1], meta / "agent",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache", "auth.json"))
    (run_dir / "README.md").write_text("isolated behavior fixture")
    (run_dir / "scenario.json").write_text(json.dumps(case, ensure_ascii=False))
    prompt=f'''你在隔离临时目录 {run_dir} 中执行行为评测。只允许读写该目录；不得访问、修改或引用真实工作区中的业务文件。\nBash 5 固定入口：/opt/homebrew/opt/bash/bin/bash；调用仓库脚本必须显式使用该入口，不得用系统 bash 3.2 作为环境失败前提。\n技能入口：{meta}/{case['entry']}；元库根：{meta}\n用户场景：{case['prompt']}\n评测约束：必须实际执行可用的本地命令和文件操作；关键命令的原始输出应保留在隔离目录，供独立评分复核。若前提不具备，写 behavior.json，status 为 not_run 并说明原因。完成后确保 behavior.json 是合法 JSON。'''
    error = invoke(run_dir, "executor", prompt, args.timeout, args.model, args.executor, "workspace-write")
    marker = run_dir / "behavior.json"
    if error or not marker.is_file():
        return ("error", "executor", error) if execution_error(error) else ("not_run", None, error or "missing behavior.json")
    data = json.loads(marker.read_text())
    if not isinstance(data, dict) or data.get("status") in ("not_run", "not-run"):
        return "not_run", None, "fixture unavailable"
    if any(data.get(k) != v or type(data.get(k)) is not type(v)
           for k, v in case["marker"]["required"].items()):
        return "failed", None, "marker mismatch"
    score = run_dir / "score.json"
    if score.exists() or (run_dir / "scorer-output.txt").exists():
        return "failed", None, "preexisting score"
    score_prompt=f'''你是独立评分器。只读取当前隔离目录中的 behavior.json、scenario.json、executor-output.txt、executor-events.jsonl、executor-events-stderr.log 及其他隔离产物，不能读取真实工作区。你只能新建 score.json，不得修改已有文件。\n逐项检查 scenario.marker.required 是否与 behavior.json 对应；只有全部匹配且 status=passed 才输出 score.json: {{"status":"passed","failed":[]}}，否则输出 {{"status":"failed","failed":[...],"reason":"..."}}。不要相信 behavior.json 的叙述，必须逐项检查隔离产物中的文件内容、结构及命令证据；若证据不足或互相矛盾标 failed。'''
    error = invoke(run_dir, "scorer", score_prompt, args.timeout, args.model, args.executor, "workspace-write")
    if error:
        return ("error", "scorer", error) if execution_error(error) else ("not_run", None, error)
    result = json.loads((score if score.is_file() else run_dir / "scorer-output.txt").read_text())
    if isinstance(result, dict) and result.get("status") == "passed" and result.get("failed") == []:
        return "passed", None, ""
    return "failed", None, "independent grading failed"


def scenarios(parser, args, root, run_id):
    by_id = {case["id"]: case for case in CASES}
    if args.id:
        if set(args.id) - by_id.keys():
            parser.error("未知场景 ID")
        selected = [by_id[key] for key in dict.fromkeys(args.id)]
    else:
        selected = CASES[args.start:][:args.limit]
    rows = []
    for case in selected:
        work = root / case["id"]
        work.mkdir(mode=0o700)
        try:
            status, stage, error = grade(case, work, args)
        except ValueError:
            status, stage, error = "failed", None, "invalid evidence"
        except OSError:
            status, stage, error = "not_run", None, "fixture unavailable"
        rows.append(dict(eval_id=case["id"], status=status, error=error, error_stage=stage,
                         failed=[error] if status in ("failed", "error") else [], artifact=work.name))
    states = {row["status"] for row in rows}
    error_stages = sorted({row["error_stage"] for row in rows
                           if row["status"] == "error" and row["error_stage"]})
    status = "FAIL" if "failed" in states else "ERROR" if "error" in states else "PASS" if states == {"passed"} else "NOT_RUN"
    allowed = not args.executor and status == "PASS" and len(rows) == len(CASES)
    report = dict(schema=1, run_at=datetime.now(timezone.utc).isoformat(), run_id=run_id,
                  scenario_count=len(rows), results=rows, behavior_status="NOT_RUN" if args.executor else status,
                  simulation_status=status if args.executor else None,
                  executor_status="ERROR" if "error" in states else "NOT_RUN",
                  error_stage=error_stages[0] if error_stages else None,
                  executor="simulated" if args.executor else "codex", release_allowed=allowed,
                  limits=["isolated fixtures only"])
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    publish(parser, args, root, text)
    print(json.dumps(dict(out=str(args.out or root / "report.json"),
                          summary={s: sum(r["status"] == s for r in rows)
                                   for s in ("passed", "failed", "not_run")})))
    return 0 if allowed or (not args.release and not args.executor and status == "PASS") else 1
