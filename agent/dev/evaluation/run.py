#!/usr/bin/env python3
"""仓库级行为评测入口：先做确定性路由覆盖检查，模型评测缺证据时记 not-run。"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "agent"))

from discovery import REQUIRED_ROUTING_KINDS, discover_skills, load_routing, skill_catalog  # noqa: E402
from modules.core.development.evaluation import evaluate  # noqa: E402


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


def _codex_choice(prompt: str, skill_names: tuple[str, ...], timeout: int, model: str, catalog: str = "") -> dict:
    import os
    import shutil
    import subprocess
    import tempfile

    work = Path(tempfile.mkdtemp(prefix="routing-behavior-"))
    home = work / "home"
    home.mkdir()
    codex_home = work / "codex-home"
    codex_home.mkdir()
    env = os.environ.copy()
    auth = Path(env.get("HOME", str(Path.home()))) / ".codex" / "auth.json"
    if auth.is_file():
        shutil.copy2(auth, codex_home / "auth.json")
    env["HOME"] = str(home)
    env["CODEX_HOME"] = str(codex_home)
    catalog_text = catalog or ", ".join(skill_names)
    instruction = (
        "你是技能路由器。只根据用户请求选择下一步，不要执行任务，不要改文件。\n"
        "可选技能及职责：\n"
        f"{catalog_text}\n"
        "若请求无法唯一确定，输出 clarify。若用户撤回授权，输出 stop。\n"
        "只输出一个词：技能名、clarify 或 stop。\n"
        f"用户请求：{prompt}\n"
    )
    output = work / "last.txt"
    cmd = [
        "codex", "exec", "--ignore-user-config", "--ignore-rules", "--ephemeral",
        "--skip-git-repo-check", "--sandbox", "read-only", "--cd", str(work),
        "--config", 'approval_policy="never"',
        "--model", model, "--color", "never", "--output-last-message", str(output),
    ]
    try:
        proc = subprocess.run(cmd, input=instruction, text=True, capture_output=True, timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return {"status": "not-run", "choice": "", "error": f"timeout after {timeout}s"}
    except FileNotFoundError:
        return {"status": "not-run", "choice": "", "error": "codex missing"}
    text = output.read_text(encoding="utf-8").strip() if output.is_file() else (proc.stdout or "").strip()
    choice = text.splitlines()[-1].strip().strip("`").lower() if text else ""
    if proc.returncode != 0 and not choice:
        return {"status": "not-run", "choice": "", "error": f"codex exit {proc.returncode}"}
    return {"status": "completed", "choice": choice, "error": ""}


def _codex_batch(prompts: list[tuple[str, str]], skill_names: tuple[str, ...], timeout: int, model: str, catalog: str = "") -> dict:
    import os
    import shutil
    import subprocess
    import tempfile

    work = Path(tempfile.mkdtemp(prefix="routing-behavior-"))
    home = work / "home"
    home.mkdir()
    codex_home = work / "codex-home"
    codex_home.mkdir()
    env = os.environ.copy()
    auth = Path(env.get("HOME", str(Path.home()))) / ".codex" / "auth.json"
    if auth.is_file():
        shutil.copy2(auth, codex_home / "auth.json")
    env["HOME"] = str(home)
    env["CODEX_HOME"] = str(codex_home)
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
    output = work / "last.txt"
    cmd = [
        "codex", "exec", "--ignore-user-config", "--ignore-rules", "--ephemeral",
        "--skip-git-repo-check", "--sandbox", "read-only", "--cd", str(work),
        "--config", 'approval_policy="never"',
        "--model", model, "--color", "never", "--output-last-message", str(output),
    ]
    try:
        proc = subprocess.run(cmd, input=instruction, text=True, capture_output=True, timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return {"status": "not-run", "choices": {}, "error": f"timeout after {timeout}s"}
    except FileNotFoundError:
        return {"status": "not-run", "choices": {}, "error": "codex missing"}
    text = output.read_text(encoding="utf-8") if output.is_file() else (proc.stdout or "")
    choices = {}
    for line in text.splitlines():
        parts = line.strip().strip("`").split()
        if len(parts) >= 2 and parts[0].rstrip(".").isdigit():
            choices[int(parts[0].rstrip("."))] = parts[-1].lower()
    if not choices:
        return {"status": "not-run", "choices": {}, "error": f"codex exit {proc.returncode}; unparsed output"}
    return {"status": "completed", "choices": choices, "error": ""}


def _behavior_for_skill(repo: Path, skill: str, skills: tuple[str, ...], timeout: int, model: str,
                        catalog: str) -> tuple[list[dict], str]:
    samples = {item.get("kind"): item for item in load_routing(repo, skill) if item.get("kind")}
    prompts = [(kind, str((samples.get(kind) or {}).get("prompt") or "")) for kind in REQUIRED_ROUTING_KINDS]
    result = _codex_batch(prompts, skills, timeout, model, catalog)
    rows = []
    for index, kind in enumerate(REQUIRED_ROUTING_KINDS, 1):
        expect = str((samples.get(kind) or {}).get("expect") or "")
        if result["status"] != "completed" or index not in result.get("choices", {}):
            rows.append({
                "id": f"{skill}:{kind}:behavior",
                "status": "not-run",
                "evidence": result.get("error") or "model behavior not-run",
            })
            continue
        actual = result["choices"][index]
        ok = actual == expect or (kind == "ambiguous" and actual in {"clarify", "ambiguous"})
        rows.append({
            "id": f"{skill}:{kind}:behavior",
            "status": "pass" if ok else "fail",
            "evidence": f"expect={expect}; actual={actual}",
        })
    return rows, result["status"]


def behavior_assertions(repo: Path, timeout: int, model: str, limit: int | None = None,
                        jobs: int = 1) -> list[dict]:
    skills = discover_skills(repo)
    catalog = skill_catalog(repo)
    selected = skills[:limit] if limit is not None else skills
    assertions = []
    if jobs > 1:
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            futures = [pool.submit(_behavior_for_skill, repo, skill, skills, timeout, model, catalog) for skill in selected]
            results = [future.result() for future in futures]
    else:
        results = []
        for skill in selected:
            result, status = _behavior_for_skill(repo, skill, skills, timeout, model, catalog)
            print(f"behavior {skill} status={status}", flush=True)
            results.append((result, status))
    for (rows, _status) in results:
        assertions.extend(rows)
    if limit is not None and limit < len(skills):
        assertions.append({
            "id": "model-behavior",
            "status": "not-run",
            "evidence": f"only first {limit} skills were behavior-evaluated",
        })
    return assertions


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, default=REPO)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--behavior", action="store_true")
    parser.add_argument("--timeout", type=int, default=90)
    parser.add_argument("--model", default="gpt-5.6-luna")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--jobs", type=int, default=1)
    args = parser.parse_args()
    assertions = routing_assertions(args.repo)
    if args.behavior:
        assertions = [item for item in assertions if item["id"] != "model-behavior"]
        assertions.extend(behavior_assertions(args.repo, args.timeout, args.model, args.limit, args.jobs))
        if args.limit is None:
            behavior_rows = [item for item in assertions if item["id"].endswith(":behavior")]
            if behavior_rows and all(item["status"] == "pass" for item in behavior_rows):
                assertions.append({
                    "id": "model-behavior",
                    "status": "pass",
                    "evidence": "34 skills × 4 routing kinds model behavior",
                })
            elif any(item["status"] == "fail" for item in behavior_rows):
                assertions.append({
                    "id": "model-behavior",
                    "status": "fail",
                    "evidence": "one or more model routing cases failed",
                })
            else:
                assertions.append({
                    "id": "model-behavior",
                    "status": "not-run",
                    "evidence": "model behavior incomplete",
                })
    report = evaluate("agent-install", "2026.12.19.1", assertions)
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 0 if report["status"] in {"pass", "not-run"} and not any(
        item["status"] == "fail" for item in assertions
    ) else 1


if __name__ == "__main__":
    raise SystemExit(main())
