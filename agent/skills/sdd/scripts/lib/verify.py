"""Verify a coordinator-approved scope against a stable source checkout.

Run verify --candidate SHA --target development (repeat --target for regression,
release or source-install) at the trusted candidate root. The coordinator supplies
JSON on stdin, independently checked against the complete spec and landing records:

    {"base": "<implementation SHA>", "scope": {"B01": "01", "B02": {"deferred": "ADR"}},
     "integrated": {"01": "<landing SHA>"}, "inputs": "<non-scheduling input digest>",
     "reviews": {"high": "passed", "regular": "pending"}, "blockers": [],
     "budget": 3, "busy": 1, "required": ["suite"], "history": []}

Use delivered with evidence like deferred. History contains trusted prior verify
outputs. Without a Gate, supply plan as a list of project checks for manual review.
Only the project validates receipts. Verification never authorizes delivery or
installation. Keep this checkout and its evidence for the independent decisions.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from .recovery.baseline import git


def ancestor(root, sha, head):
    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", sha):
        return False
    try:
        git(root, "merge-base", "--is-ancestor", sha, head)
        return True
    except ValueError:
        return False


def stable(root, candidate):
    return (git(root, "rev-parse", "HEAD") == candidate
            and not git(root, "status", "--porcelain", "--untracked-files=all"))


def names(items):
    return isinstance(items, list) and all(isinstance(i, str) and i.strip() for i in items)


def validate(root, data):
    head = data["candidate"]
    targets = data["targets"]
    if not names(targets) or not targets or not set(targets) <= {
            "development", "regression", "release", "source-install"}:
        raise ValueError("须指定验收目标")
    if not stable(root, head):
        raise ValueError("候选或工作树已变化")
    scope, landed = data["scope"], data["integrated"]
    if not isinstance(scope, dict) or not scope or not isinstance(landed, dict):
        raise ValueError("缺完整范围")
    if not landed:
        raise ValueError("无适用票")
    for behavior, ticket in scope.items():
        if (isinstance(ticket, dict) and set(ticket) in ({"deferred"}, {"delivered"})
                and names([behavior, *ticket.values()])):
            continue
        if not names([behavior, ticket]) or not ancestor(root, landed.get(ticket), head):
            raise ValueError(f"未确认或未集成 {behavior}")
    if set(landed) != {v for v in scope.values() if isinstance(v, str)}:
        raise ValueError("适用票与范围不一致")
    if data["blockers"] != [] or not names(data["required"]) or not names([data["inputs"]]):
        raise ValueError("存在阻断或缺少验证输入")
    if any(type(data[k]) is not int or data[k] < 0 for k in ("budget", "busy")):
        raise ValueError("资源额度无效")
    if data["budget"] <= data["busy"]:
        raise ValueError("无可用额度")


def verify(root, data):
    root = Path(root).resolve()
    result = dict(ok=False, phase="blocked", gaps=[], accepted=False)
    try:
        validate(root, data)
        evaluate(root, data, result)
    except (KeyError, TypeError, ValueError, OSError, subprocess.CalledProcessError) as exc:
        result["gaps"].append(str(exc))
    return result


def changed(root, base, head):
    if base is None:
        return None
    return git(root, "diff", "--name-only", "-z", base, head).split("\0")[:-1]


def evaluate(root, data, out):
    head, base = data["candidate"], data.get("base")
    if not ancestor(root, base, head):
        base = None
    total = changed(root, base, head)
    out.update(candidate=head, base=base, previous=None, total=total, delta=total,
               tree=str(root), inputs=data["inputs"], tickets=data["integrated"], scope=data["scope"],
               targets=list(dict.fromkeys(data["targets"])), jobs=data["budget"] - data["busy"],
               warnings=[] if base else ["实施起点未知，扩大为全量验证"])
    if not (root / "agent/dev/testing/regression.py").is_file():
        plan = data.get("plan", [])
        if not names(plan):
            raise ValueError("须按工程规范列出检查")
        out.update(phase="manual", pending=list(dict.fromkeys(plan + data["required"])))
        out["gaps"].append("无统一入口，按工程规范补验并核对证据")
        return
    project(root, data, out)


# Load the candidate's own engineering entry in its checkout, with a private
# budget and module cache. Never apply caller-supplied command strings.
_GATE = """
import json, sys
from pathlib import Path
from agent.dev.testing.regression import Gate

method, options = json.load(sys.stdin)
gate = Gate(Path.cwd())
print(json.dumps(getattr(gate, method)(**options)))
"""


def run(root, out, command, payload=None):
    if not stable(root, out["candidate"]):
        raise ValueError("候选已变化")
    env = dict(os.environ, AGENT_RELEASE_JOBS=str(out["jobs"]))
    proc = subprocess.run(command, cwd=root, env=env, text=True, capture_output=True,
                          input=json.dumps(payload))
    if proc.returncode:
        raise ValueError(proc.stderr or proc.stdout or f"检查失败 {command}")
    return proc.stdout


def gate(root, out, method, **options):
    return json.loads(run(root, out, [sys.executable, "-B", "-c", _GATE], [method, options]))


def previous(root, data, out):
    valid = {}
    for record in data.get("history", []):
        if not isinstance(record, dict) or not record.get("checks") or record.get("gaps") != []:
            continue
        sha = record.get("candidate")
        if (record.get("ok") is True and record.get("phase") == "verified"
                and all(record.get(k) == out[k] for k in ("tree", "base", "inputs", "environment"))
                and "development" in record.get("targets", [])
                and all(isinstance(row, dict) and row.get("status") == "passed"
                        for row in record["checks"])
                and ancestor(root, out["base"], sha) and ancestor(root, sha, out["candidate"])):
            distance = int(git(root, "rev-list", "--count", f"{sha}..{out['candidate']}"))
            valid[sha] = distance
    return min(valid, key=valid.get, default=None)


def project(root, data, out):
    out["phase"] = "preflight"
    gate(root, out, "preflight", base=out["base"])
    targets = out["targets"].copy()
    if not out["base"] and "development" in targets:
        targets.remove("development")
        if "regression" not in targets:
            targets.append("regression")
    options = dict(targets=targets, required=data["required"], base=out["base"])
    state = gate(root, out, "inspect", **options)
    out["environment"] = {k: v for k, v in state["inputs"].items() if k != "repository"}
    out["plan"] = [row.copy() for row in state["checks"]]
    if targets == ["development"]:
        prior = previous(root, data, out)
        if prior:
            out.update(previous=prior, delta=changed(root, prior, out["candidate"]))
            options["base"] = prior
            incremental = gate(root, out, "inspect", **options)
            if incremental["baseline"] != state["baseline"] or incremental["inputs"] != state["inputs"]:
                raise ValueError("影响分析期间输入变化")
            state = incremental
    reviews = data["reviews"]
    if not isinstance(reviews, dict) or reviews.get("candidate", out["candidate"]) != out["candidate"]:
        raise ValueError("审查候选不一致")
    if reviews["high"] not in ("passed", "not_applicable") or reviews["regular"] not in (
            "passed", "pending", "not_applicable"):
        raise ValueError("须先通过高风险审查并解除阻断")
    out.update(phase="verification", reviews=reviews, checks=state["checks"])
    execute(root, out, state, options)
    if not stable(root, out["candidate"]):
        raise ValueError("验证期间候选变化")
    if not out["gaps"]:
        out.update(phase="verified", ok=True)


def complete_round(state):
    return (state["ready"] is True and not state["missing"] and not state["changes"]
            and re.fullmatch("[0-9a-f]{32}", state["round_id"])
            and all(state.get(name) and any(row["suite"] == name for row in state["checks"])
                    for name in ("full", "integration"))
            and all(row["status"] == "passed" for row in state["checks"]
                    if row["suite"] in ("full", "integration")))


def execute(root, out, state, options):
    full = options["targets"] != ["development"]
    baseline = state["baseline"]
    out.update(executed=[], pending=[], regression_ready=False, changes=state["changes"])
    if "round" in state["changes"]:
        raise ValueError("拒绝混轮回执")
    if full and not state["ready"]:
        repaired = gate(root, out, "ensure", baseline=baseline, **options)
        if repaired["inputs"] != state["inputs"]:
            raise ValueError("补验期间工程输入变化")
        state = repaired
    checks = state["checks"]
    out.update(checks=checks, baseline=baseline, round_id=state["round_id"])
    if not checks or state["scope"] != options["targets"] or state["baseline"] != baseline:
        raise ValueError("工程计划缺失或漂移")
    if set(options["required"]) - {row["identity"] for row in checks}:
        raise ValueError("工程计划遗漏定向检查")
    if full and not complete_round(state):
        raise ValueError("缺同轮全量证据")
    runner = ["bash", "agent/dev/testing/run.sh"]
    affected = runner + ["--affected", "--affected-base", options["base"]]
    for row in checks:
        if row["status"] == "passed":
            continue
        if row["suite"] == "targeted":
            command = row["command"]
        elif row["suite"] == "affected" or (
                not full and "affected" in row["required_by"]):
            command = affected
        elif not full and {"project", "targeted"}.intersection(row["required_by"]):
            command = runner + ["--suite", row["identity"]]
        else:
            out["pending"].append(row["identity"])
            continue
        row.update(source="execute", command=command, evidence="", digest="")
        if command not in out["executed"]:
            out["executed"].append(command)
            try:
                run(root, out, command)
            except (ValueError, OSError):
                row.update(status="failed", reason="execution")
                raise
        row.update(status="passed", reason="verified")
    final = gate(root, out, "inspect", **options)
    if "round" in final["changes"]:
        raise ValueError("拒绝混轮回执")
    if final["inputs"] != state["inputs"] or final["scope"] != options["targets"]:
        raise ValueError("工程输入或目标漂移")
    reused = {(row["suite"], row["identity"], row["digest"])
              for row in checks if row.get("source") == "reuse"}
    if reused:
        passed = {(row["suite"], row["identity"], row["digest"])
                  for row in final["checks"] if row["status"] == "passed" and row.get("digest")}
        if not state["round_id"] or final["round_id"] != state["round_id"] or reused - passed:
            raise ValueError("复用证据已失效")
    if final["baseline"] != baseline or (full and (
            not complete_round(final) or final["round_id"] != state["round_id"])):
        raise ValueError("验证输入或回执已变化")
    out["regression_ready"] = full and bool(complete_round(final))
    out["gaps"].extend(out["pending"])


def command(args):
    data = json.load(sys.stdin)
    if not isinstance(data, dict):
        raise ValueError("须提供协调者核实的验证范围")
    for key in ("candidate", "targets"):
        value = getattr(args, key)
        if key in data and data[key] != value:
            raise ValueError("验收范围已变化，须重新预览")
        data[key] = value
    return verify(Path.cwd(), data)


def register(commands):
    sub = commands.add_parser("verify", help="在候选源码树核验范围并执行工程检查")
    sub.add_argument("--candidate", required=True)
    sub.add_argument("--target", dest="targets", action="append", required=True)
    sub.set_defaults(handler=command)
