"""发行汇总：按既有公开入口核验本轮有效证据，不执行真实评测。"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import tempfile
from collections import Counter
import subprocess
import sys
from pathlib import Path

if __package__:
    from . import acceptance
    from ..receipt import read_evidence
    from ..reporting import diagnostic, log_result
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    from dev.testing.repository import acceptance
    from dev.testing.receipt import read_evidence
    from dev.testing.reporting import diagnostic, log_result

REQUIRED_CHECKS = ("full", "integration", "architecture", "install")
_OUTCOMES = frozenset({"PASS", "FAIL", "ERROR", "SKIP", "NOT_RUN"})


def _report(path: Path):
    try:
        data = json.loads(read_evidence(path).decode("utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _digest(value) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return _sha256(payload.encode("utf-8"))


def _expected_identities(report: dict) -> list[str] | None:
    planned = report.get("planned_identities")
    if not isinstance(planned, list) or not planned:
        return None
    if not all(isinstance(item, str) and item for item in planned):
        return None
    return planned


def _row_is_valid(row: dict, folder: Path, round_id: str, baseline: str) -> tuple[bool, list[str]]:
    errors: list[str] = []
    if not isinstance(row, dict):
        return False, ["结果项不是对象"]
    identity = row.get("identity")
    if not isinstance(identity, str) or not identity.strip():
        errors.append("结果项缺少 identity")
    status = row.get("status")
    details = row.get("details")
    if not isinstance(details, dict):
        return False, errors + ["结果项缺少 details"]
    outcome = details.get("outcome")
    code = details.get("exit_code")
    if status != "PASS":
        errors.append(f"status 不是 PASS: {status!r}")
    if outcome != "PASS":
        errors.append(f"结论不是 PASS: {outcome!r}")
    if type(code) is not int or code != 0:
        errors.append(f"有效 PASS 的退出码必须为 0: {code!r}")
    execution = row.get("execution")
    if not isinstance(execution, dict):
        errors.append("缺少 execution 来源")
    else:
        if execution.get("identity") != identity:
            errors.append("execution 身份与结果不一致")
        if execution.get("recorded") is not True:
            errors.append("执行来源未标记已记录")
        if type(execution.get("exit_code")) is not int or execution.get("exit_code") != code:
            errors.append("执行来源退出码与结果不一致")
        if round_id and execution.get("round_id") != round_id:
            errors.append("execution 轮次不一致")
    evidence = row.get("evidence")
    if not isinstance(evidence, dict):
        errors.append("缺少 evidence 证据")
    else:
        artifact = evidence.get("artifact")
        expected_hash = evidence.get("sha256")
        if not isinstance(artifact, str) or not artifact or Path(artifact).name != artifact:
            errors.append("缺少证据产物标识")
        elif not isinstance(expected_hash, str) or len(expected_hash) != 64:
            errors.append("缺少证据摘要")
        else:
            if row.get("artifacts") != [artifact]:
                errors.append("artifacts 与 evidence 不一致")
            path = folder / artifact
            try:
                data = read_evidence(path)
            except (OSError, ValueError):
                errors.append(f"证据产物不可读: {artifact}")
            else:
                if _sha256(data) != expected_hash:
                    errors.append(f"证据摘要不一致: {artifact}")
                text = data.decode("utf-8", errors="replace")
                if not text.strip():
                    errors.append("证据产物为空")
                elif not _processes_valid(details, identity == "integration"):
                    errors.append("进程记录不完整或失败")
                else:
                    result, cases = log_result(text, 0, details.get("processes"))
                    if ("cases" not in details or details["cases"] != cases
                            or type(details["cases"]) is not type(cases)):
                        errors.append("用例计数与证据日志不一致")
                    if result != "PASS":
                        errors.append("证据日志与 PASS 结论矛盾")
    verification = row.get("verification")
    if not isinstance(verification, dict):
        errors.append("缺少行级证据校验")
    else:
        if verification.get("valid") is not True:
            errors.append("行级证据校验未通过")
        if verification.get("evidence_matches") is not True:
            errors.append("行级证据摘要未验证")
        if verification.get("errors") != []:
            errors.append("行级证据校验包含错误")
    if baseline and row.get("baseline") != baseline:
        errors.append("结果基线不一致")
    return not errors, errors


def _validate_standard(report: dict | None, folder: Path, round_id: str, baseline: str) -> tuple[str, list[str]]:
    if report is None:
        return "NOT_RUN", ["报告缺失或不可解析"]
    errors: list[str] = []
    results = report.get("results")
    if not isinstance(results, list) or not results:
        return "NOT_RUN", ["结果为空"]
    if report.get("complete") is not True:
        errors.append("报告未标记完整")
    if report.get("evidence_valid") is not True:
        errors.append("报告整体证据校验未通过")
    verification = report.get("verification")
    if not isinstance(verification, dict) or verification.get("valid") is not True:
        errors.append("报告缺少有效整体校验")
    elif verification.get("errors") != []:
        errors.append("报告携带校验错误")
    if not isinstance(report.get("evidence_digest"), str) or report.get("evidence_digest") != _digest(results):
        errors.append("报告证据摘要不一致")
    if report.get("round_id") != round_id or not round_id:
        errors.append("报告轮次不匹配或缺失")
    if report.get("baseline") != baseline or not baseline:
        errors.append("报告基线不匹配或缺失")
    planned = _expected_identities(report)
    observed = [row.get("identity") for row in results if isinstance(row, dict)]
    if planned is None:
        errors.append("缺少预期身份清单")
    elif sorted(planned) != sorted(item for item in observed if isinstance(item, str)):
        errors.append("预期身份与实际结果不一致")
    if isinstance(report.get("status_counts"), dict):
        counts = {key: 0 for key in sorted(_OUTCOMES)}
        for row in results:
            details = row.get("details") if isinstance(row, dict) else None
            outcome_name = details.get("outcome") if isinstance(details, dict) else None
            if isinstance(outcome_name, str) and outcome_name in counts:
                counts[outcome_name] += 1
        actual = report["status_counts"]
        if actual != counts or any(type(v) is not int for v in actual.values()):
            errors.append("状态计数与结果不一致")
    else:
        errors.append("缺少状态计数")
    seen: set[str] = set()
    for row in results:
        identity = row.get("identity") if isinstance(row, dict) else None
        if isinstance(identity, str) and identity:
            if identity in seen:
                errors.append(f"重复结果身份: {identity}")
            seen.add(identity)
        valid, row_errors = _row_is_valid(row, folder, round_id, baseline)
        if not valid:
            errors.extend(row_errors)
    if errors:
        return "ERROR", errors
    return "PASS", []


def _processes_valid(details, required):
    if "processes" not in details:
        return not required and not {"collected", "skipped", "slowest"}.intersection(details)
    runs = details["processes"]
    if not isinstance(runs, list) or not runs:
        return False
    collected, skipped, timings = [], [], []
    for run in runs:
        if (not isinstance(run, dict) or type(run.get("exit_code")) is not int
                or run["exit_code"] != 0 or not run.get("collected")
                or not all(isinstance(run.get(k), list) for k in ("collected", "skipped", "timings"))):
            return False
        if not all(isinstance(name, str) and name for name in run["collected"] + run["skipped"]):
            return False
        for item in run["timings"]:
            if (not isinstance(item, dict) or item.get("id") not in run["collected"]
                    or type(item.get("passed")) is not bool
                    or type(item.get("passed_subtests")) is not int or item["passed_subtests"] < 0
                    or type(item.get("duration_ms")) not in (int, float)
                    or not 0 <= item["duration_ms"] < math.inf
                    or (item["passed"] and item["id"] in run["skipped"])):
                return False
        measured = Counter(item["id"] for item in run["timings"])
        if not measured <= Counter(run["collected"]):
            return False
        if measured != Counter(run["collected"]) and not run["skipped"]:
            return False
        for item in run["timings"]:
            if not (item["passed"] or item["passed_subtests"] or run["skipped"]):
                return False
        collected.extend(run["collected"])
        skipped.extend(run["skipped"])
        timings.extend(run["timings"])
    return (details.get("collected") == collected
            and details.get("skipped") == skipped
            and details.get("slowest") == sorted(timings, key=lambda t: -t["duration_ms"])[:10])


def validate_suite(folder, plan, round_id, baseline):
    """Compare persisted runner output with the independently selected suites."""
    if folder.is_symlink() or any((folder / name).is_symlink()
                                  for name in ("report.json", "results.tsv", "exit-code")):
        return "ERROR", ["回归证据不能为链接"]
    report = _report(folder / "report.json")
    status, errors = _validate_standard(report, folder, round_id, baseline)
    if status != "PASS":
        return status, errors
    expected = ["suite\texit_code\tlog"]
    if len(plan) != len(report["results"]):
        return "ERROR", ["套件数量不符"]
    for index, ((label, identity), row) in enumerate(zip(plan, report["results"]), 1):
        execution = row["execution"]
        details = row["details"]
        artifact = f"suite.{index}"
        if (row["identity"] != identity or execution.get("source") != identity
                or execution.get("label") != label or details.get("label") != label
                or execution.get("status_table") != "status.tsv" or not execution.get("log")
                or row["artifacts"] != [artifact] or (folder / artifact).is_symlink()
                or details.get("failure_category", "missing") is not None):
            return "ERROR", ["套件执行记录不符"]
        expected.append(f"{label}\t0\t{artifact}")
    try:
        if (read_evidence(folder / "exit-code").decode("utf-8").strip() != "0"
                or read_evidence(folder / "results.tsv").decode("utf-8").splitlines() != expected):
            return "ERROR", ["退出码或执行表不一致"]
    except (ValueError, OSError):
        return "ERROR", ["缺少执行表或退出码"]
    return "PASS", []


def _validate_architecture(report: dict | None, folder: Path, round_id: str, baseline: str) -> tuple[str, list[str]]:
    if report is None:
        return "NOT_RUN", ["架构报告缺失或不可解析"]
    if not {"findings", "existing", "new", "blind_spots"} <= set(report):
        return "ERROR", ["架构报告字段不完整"]
    findings, existing, new = (report.get("findings"), report.get("existing"), report.get("new"))
    if not all(isinstance(value, list) for value in (findings, existing, new)):
        return "ERROR", ["架构结果不是数组"]
    blind_spots = report.get("blind_spots")
    if (not isinstance(blind_spots, dict) or not isinstance(blind_spots.get("unsupported"), list)
            or not isinstance(blind_spots.get("skipped"), dict)):
        return "ERROR", ["架构盲区字段不完整"]
    if report.get("complete") is not True:
        return "ERROR", ["架构扫描未完成"]
    if report.get("round_id") != round_id or not round_id:
        return "ERROR", ["架构轮次不匹配或缺失"]
    if report.get("baseline") != baseline or not baseline:
        return "ERROR", ["架构基线不匹配或缺失"]
    payload = {key: report.get(key) for key in ("findings", "existing", "new", "blind_spots")}
    if report.get("evidence_digest") != _digest(payload):
        return "ERROR", ["架构证据摘要不一致"]
    if new:
        return "FAIL", ["架构新增违规"]
    if findings or existing:
        return "FAIL", ["架构扫描尚有违规"]
    return "PASS", []


def summarize(root: Path, *, round_id: str = "", baseline: str = "", repo=None, events=None, extra_root=None):
    """Check the same running-tree plans as CI, plus release-only evidence."""
    if __package__:
        from ..regression import Gate, SUITES
    else:
        from dev.testing.regression import Gate, SUITES

    gate = Gate(repo or Path(__file__).resolve().parents[4])
    try:
        state = gate.preview()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        state = {"error": str(exc)}
    root = Path(root)
    checks = {}
    for name in REQUIRED_CHECKS:
        begin = diagnostic("now") if events is not None else None
        folder = (root if name in SUITES else extra_root or root) / name
        if name in SUITES:
            try:
                if "error" in state:
                    raise ValueError(state["error"])
                if state["baseline"] != baseline:
                    raise ValueError("回归输入指纹不符")
                if state["round_id"] != round_id or name in state["missing"]:
                    raise ValueError("同轮回执无效或缺失")
                if root == gate.root / round_id:
                    status, errors = "PASS", []
                else:
                    # Legacy replay directories must match the verified round byte for byte.
                    if _sha256(read_evidence(folder / "report.json")) != state[name]:
                        raise ValueError("回放报告与同轮回执不符")
                    status, errors = validate_suite(folder, gate.plan(name), round_id, baseline)
            except (OSError, ValueError, subprocess.CalledProcessError) as exc:
                status, errors = "ERROR", [str(exc)]
        else:
            report = _report(folder / "report.json")
            if name == "architecture":
                status, errors = _validate_architecture(report, folder, round_id, baseline)
            else:
                status, errors = acceptance.validate(gate.repo, root, folder, report, state)
        if events is not None:
            events.append(("execute", name, begin, diagnostic("now")))
        checks[name] = dict(status=status, evidence=str(folder.relative_to(root) / "report.json"))
        if errors:
            checks[name]["errors"] = errors
    allowed = all(checks[name]["status"] == "PASS" for name in REQUIRED_CHECKS)
    return dict(checks=checks, behavior_evidence="NOT_REQUIRED", release_allowed=allowed)


def _export_full(source, output, digest):
    data = read_evidence(source / "report.json")
    if _sha256(data) != digest:
        raise ValueError("Full 报告与同轮回执不符")
    report = json.loads(data)
    for index, row in enumerate(report["results"], 1):
        name = f"suite.{index}"
        log = read_evidence(source / name)
        if _sha256(log) != row["evidence"]["sha256"]:
            raise ValueError(f"Full 证据摘要不一致: {name}")
        with (output / name).open("xb") as target:
            target.write(log)
    (output / "results.tsv").write_bytes(read_evidence(source / "results.tsv"))
    return report


def prepare(repo, events, results_dir=None):
    """Acquire the installer's round and keep each release attempt separate."""
    if __package__:
        from ..regression import Gate
    else:
        from dev.testing.regression import Gate

    gate = Gate(repo)
    state = gate.ensure(os.getenv("TEST_BASELINE") or None)
    round_id, baseline = state["round_id"], state["baseline"]
    if os.getenv("TEST_ROUND_ID") not in (None, "", round_id):
        raise ValueError("回归轮次不符")
    root = gate.root / round_id
    extra = Path(tempfile.mkdtemp(prefix="release-", dir=root))
    env = dict(os.environ, TEST_ROUND_ID=round_id, TEST_BASELINE=baseline,
               AGENT_REGRESSION_ACTIVE="1")
    env.pop("SUITE_TEST_ROOT", None)
    architecture = extra / "architecture"
    architecture.mkdir()
    with (architecture / "report.json").open("xb") as output:
        subprocess.run([sys.executable, "-B", repo / "agent/dev/architecture/cli.py"],
                       cwd=repo, env=env, stdout=output, check=True)
    install = extra / "install"
    try:
        acceptance.execute(repo, root, install, state)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        with (install / "report.json").open("x") as output:
            json.dump(dict(round_id=round_id, baseline=baseline, error=str(exc)), output)
    result = summarize(root, round_id=round_id, baseline=baseline, repo=repo,
                       events=events, extra_root=extra)
    report = _export_full(root / "full", results_dir, state["full"]) if results_dir else None
    gate.recheck(state)
    result.update(round_id=round_id, baseline=baseline, evidence_root=str(root),
                  regression_reason="同一工作树、输入、计划及同轮回执已复核")
    return result, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?")
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--round-id", default="")
    parser.add_argument("--baseline", default="")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    events = []
    start = diagnostic("now")
    if args.prepare:
        try:
            result, report = prepare(Path(__file__).resolve().parents[4], events,
                                     args.out.parent if args.out else None)
            args.round_id = result["round_id"]
        except (OSError, ValueError, subprocess.CalledProcessError) as exc:
            report = dict(complete=False, results=[])
            result = dict(release_allowed=False, errors=[str(exc)])
    elif args.root:
        result = summarize(args.root, round_id=args.round_id, baseline=args.baseline, events=events)
    else:
        parser.error("需要证据目录或 --prepare")
    diagnostic("save", Path(__file__).resolve().parents[4], "release", start, events,
                     result["release_allowed"], args.round_id)
    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8")
        if args.prepare:
            report.update(release=result, release_allowed=result["release_allowed"])
            args.out.with_name("report.json").write_text(json.dumps(report), encoding="utf-8")
    print(text, end="")
    return 0 if result["release_allowed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
