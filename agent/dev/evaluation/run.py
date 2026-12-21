#!/usr/bin/env python3
"""仓库级行为评测入口：先做确定性路由覆盖检查，模型评测缺证据时记 not-run。"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from execution import batch, execution_error, invoke, publish
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "agent"))

from discovery import REQUIRED_ROUTING_KINDS, discover_skills, load_routing, skill_catalog, validate_routing_contract  # noqa: E402
from modules.core.development.evaluation import evaluate  # noqa: E402
from modules.core.development.packaging import load  # noqa: E402


EVALUATION_SKILL = "agent-install"


def evaluation_target(repo: Path) -> tuple[str, str]:
    manifest = load(Path(repo) / "agent" / "skills" / EVALUATION_SKILL)
    if manifest["name"] != EVALUATION_SKILL:
        raise ValueError(f"{EVALUATION_SKILL} manifest declares {manifest['name']}")
    return EVALUATION_SKILL, manifest["version"]


@dataclass(frozen=True)
class EvaluationContext:
    repo: Path
    skills: tuple[str, ...]
    timeout: int
    model: str
    catalog: str
    root: Path
    adapter: Path | None


def routing_assertions(repo: Path) -> list[dict]:
    assertions = []
    for skill in discover_skills(repo):
        samples = load_routing(repo, skill)
        kinds = {item.get("kind") for item in samples}
        missing = [kind for kind in REQUIRED_ROUTING_KINDS if kind not in kinds]
        if missing:
            assertions.append({
                "id": f"{skill}:routing-kinds",
                "status": "fail",
                "evidence": f"missing {','.join(missing)}",
            })
            continue
        nameless = [item for item in samples if item.get("kind") == "nameless"]
        if any(skill in str(item.get("prompt", "")) for item in nameless):
            assertions.append({
                "id": f"{skill}:nameless",
                "status": "fail",
                "evidence": "nameless prompt still contains skill command name",
            })
        else:
            assertions.append({
                "id": f"{skill}:nameless",
                "status": "pass",
                "evidence": f"{skill}/evals/routing.json#nameless",
            })
        adjacent = [item for item in samples if item.get("kind") == "adjacent"]
        if not adjacent or any(item.get("expect") == skill for item in adjacent):
            assertions.append({
                "id": f"{skill}:adjacent",
                "status": "fail",
                "evidence": "adjacent sample missing or still expects current skill",
            })
        else:
            assertions.append({
                "id": f"{skill}:adjacent",
                "status": "pass",
                "evidence": f"{skill}/evals/routing.json#adjacent",
            })
        ambiguous = [item for item in samples if item.get("kind") == "ambiguous"]
        if not ambiguous or any(item.get("expect") not in {"clarify", "ambiguous"} for item in ambiguous):
            assertions.append({
                "id": f"{skill}:ambiguous",
                "status": "fail",
                "evidence": "ambiguous sample must expect clarify or ambiguous",
            })
        else:
            assertions.append({
                "id": f"{skill}:ambiguous",
                "status": "pass",
                "evidence": f"{skill}/evals/routing.json#ambiguous",
            })
        revoke = [item for item in samples if item.get("kind") == "revoke"]
        if not revoke or any(item.get("expect") != "stop" for item in revoke):
            assertions.append({
                "id": f"{skill}:revoke",
                "status": "fail",
                "evidence": "revoke sample must expect stop",
            })
        else:
            assertions.append({
                "id": f"{skill}:revoke",
                "status": "pass",
                "evidence": f"{skill}/evals/routing.json#revoke",
            })
    assertions.append({
        "id": "model-behavior",
        "status": "not-run",
        "evidence": "deterministic routing checks do not replace model behavior evals",
    })
    return assertions


def _codex_batch(prompts, skill_names, timeout, model, catalog, *, work, adapter):
    numbered = "\n".join(f"{index}. {prompt}" for index, (_kind, prompt) in enumerate(prompts, 1))
    catalog_text = catalog or ", ".join(skill_names)
    instruction = (
        "你是技能路由器。只根据每条用户请求选择下一步，不要执行任务，不要改文件。\n"
        "可选技能及职责：\n"
        f"{catalog_text}\n"
        "若请求无法唯一确定，输出 clarify。若用户撤回授权，输出 stop。\n"
        "按编号逐行输出，每行格式为 `N choice`，不要解释。\n"
        f"{numbered}\n"
    )
    error = invoke(work, "routing", instruction, timeout, model, adapter)
    if error:
        return {"status": "error" if execution_error(error) else "not-run",
                "error": error, "stage": "routing"}
    text = (work / "routing-output.txt").read_text()
    choices = {}
    for line in text.splitlines():
        parts = line.strip().strip("`").split()
        if len(parts) >= 2 and parts[0].rstrip(".").isdigit():
            choices[int(parts[0].rstrip("."))] = parts[-1].lower()
    if not choices:
        return {"status": "error", "choices": {}, "error": "unparsed output", "stage": "routing"}
    return {"status": "completed", "choices": choices, "error": ""}


def _behavior_for_skill(context: EvaluationContext, skill: str) -> tuple[list[dict], str]:
    samples = {item.get("kind"): item for item in load_routing(context.repo, skill) if item.get("kind")}
    prompts = [(kind, str((samples.get(kind) or {}).get("prompt") or "")) for kind in REQUIRED_ROUTING_KINDS]
    result = _codex_batch(prompts, context.skills, context.timeout, context.model, context.catalog,
                          work=context.root / skill, adapter=context.adapter)
    rows = []
    for index, kind in enumerate(REQUIRED_ROUTING_KINDS, 1):
        expect = str((samples.get(kind) or {}).get("expect") or "")
        if result["status"] != "completed" or index not in result.get("choices", {}):
            rows.append({
                "id": f"{skill}:{kind}:behavior",
                "status": "not-run",
                "evidence": result.get("error") or "model behavior not-run",
                **({"error_status": "error", "stage": result["stage"]}
                   if result["status"] == "error" else {}),
            })
            continue
        actual = result["choices"][index]
        ok = actual == expect or (kind == "ambiguous" and actual in {"clarify", "ambiguous"})
        rows.append({
            "id": f"{skill}:{kind}:behavior",
            "status": "pass" if ok else "fail",
            "evidence": "matched" if ok else "mismatch",
            "artifact": f"{skill}/routing-output.txt",
        })
    return rows, result["status"]


def behavior_assertions(repo: Path, timeout: int, model: str, limit: int | None = None,
                        jobs: int = 1, root=None, adapter=None) -> list[dict]:
    if root is None:
        import tempfile
        root = Path(tempfile.mkdtemp(prefix="evaluation-"))
    context = EvaluationContext(repo=repo, skills=discover_skills(repo), timeout=timeout, model=model,
                                catalog=skill_catalog(repo), root=root, adapter=adapter)
    selected = context.skills[:limit] if limit is not None else context.skills
    assertions = []
    if jobs > 1:
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            futures = [pool.submit(_behavior_for_skill, context, skill) for skill in selected]
            results = [future.result() for future in futures]
    else:
        results = [_behavior_for_skill(context, skill) for skill in selected]
    for (rows, _status) in results:
        assertions.extend(rows)
    if limit is not None and limit < len(context.skills):
        assertions.append({
            "id": "partial-coverage",
            "status": "not-run",
            "evidence": f"only first {limit} skills were behavior-evaluated",
        })
    return assertions


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, default=REPO)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--behavior", action="store_true")
    parser.add_argument("--routing-contract", action="store_true", help="仅校验全量路由样本契约")
    parser.add_argument("--timeout", type=int, default=None)
    parser.add_argument("--model", default="gpt-5.6-luna")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--release", action="store_true")
    parser.add_argument("--executor", type=Path)
    parser.add_argument("--results-dir", type=Path)
    parser.add_argument("--scenarios", action="store_true")
    parser.add_argument("--id", action="append")
    parser.add_argument("--start", type=int, default=0)
    args = parser.parse_args()
    if args.timeout is None:
        args.timeout = 600 if args.scenarios else 90
    root, run_id = batch(parser, args)
    if args.routing_contract:
        errors = validate_routing_contract(args.repo)
        for error in errors:
            print(f"FAIL {error}")
        if not errors:
            print("PASS routing contract")
        return 1 if errors else 0
    if args.scenarios:
        from scenarios import scenarios
        return scenarios(parser, args, root, run_id)
    skill, release = evaluation_target(args.repo)
    assertions = routing_assertions(args.repo)
    routing = assertions[:-1]
    rows = []
    if args.behavior or args.release or args.executor:
        rows = behavior_assertions(args.repo, args.timeout, args.model, args.limit, args.jobs, root, args.executor)
    behavior = evaluate(skill, release, rows)["status"]
    simulation = None
    diagnostics = [row["evidence"] for row in rows if row.get("error_status") == "error"]
    if args.executor:
        simulation = "ERROR" if diagnostics else behavior.upper().replace("-", "_")
        behavior = "not-run"
    assertions = routing + rows + [{"id": "model-behavior", "status": behavior,
                                   "evidence": "routing model coverage"}]
    report = evaluate(skill, release, assertions)
    stages = sorted({row.get("stage") for row in rows
                     if row.get("error_status") == "error" and row.get("stage")})
    report.update(run_id=run_id, executor="simulated" if args.executor else "codex",
                  executor_status="ERROR" if diagnostics else "NOT_RUN",
                  error_stage=stages[0] if stages else None,
                  executor_diagnostics=diagnostics,
                  routing_status=evaluate(skill, release, routing)["status"].upper().replace("-", "_"),
                  simulation_status=simulation, behavior_status=behavior.upper().replace("-", "_"),
                  release_allowed=not args.executor and not diagnostics
                  and report["status"] == "pass")
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    publish(parser, args, root, text)
    sys.stdout.write(text)
    if args.release or args.behavior or args.executor:
        return 0 if report["release_allowed"] else 1
    return 0 if report["status"] in {"pass", "not-run"} and not any(
        item["status"] == "fail" for item in assertions
    ) else 1


if __name__ == "__main__":
    raise SystemExit(main())
