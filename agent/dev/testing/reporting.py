'''Publish structured reports alongside the legacy TSV.'''
from __future__ import annotations

from contextlib import suppress
import hashlib
import json
import os
import re
import sys
from pathlib import Path


_CREDENTIAL = (r"authorization|bearer|set-cookie|[\w-]*(?:token|password|secret|api[_-]?key)")
_ASSIGNMENT = r'''["']?(?:\s*[:=]\s*| +)'''
_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_AGGREGATE = re.compile(r"(?m)^总计:\s*(\d+),\s*通过:\s*(\d+),\s*失败:\s*(\d+)")
_PYTEST = re.compile(r"(?mi)^=*\s*((?:\d+ (?:passed|skipped|failed|errors?|xfailed|"
                     r"xpassed|deselected|warnings?)(?:, )?)+)(?= in |[ =]*$)")
_OUTCOMES = ("PASS", "FAIL", "SKIP", "ERROR", "NOT_RUN")


def diagnostic(operation, *args, **kwargs):
    """Even a broken optional module must not block evidence or preflight."""
    try:
        if __package__:
            from . import measurement
        else:
            import measurement
        return getattr(measurement, operation)(*args, **kwargs)
    except Exception as error:
        with suppress(Exception):
            print(f"计时未知 {operation}: {error}", file=sys.stderr)
        return None


def log_result(text, code, processes=None):
    """发布与复核使用相同的日志和计数口径，保留原始证据。"""
    text = "\n".join(line.strip() for line in _ANSI.sub("", text).splitlines())
    if (not text.strip() or re.search(
            r"(?mi)^(?:\[(?:ERROR|FATAL)\]|(?:ERROR|FATAL)\b)|\bexecutor failed\b|"
            r"Traceback \(most recent call last\)", text)):
        return "ERROR", None
    if code or re.search(r"(?mi)^(?:\[FAIL(?:ED)?\]|FAIL(?:ED)?\b)", text):
        return "FAIL", None

    totals = [tuple(map(int, row)) for row in _AGGREGATE.findall(text)]
    if any(failed or passed > total for total, passed, failed in totals):
        return "FAIL", None
    # 文件复制工具也会输出 [skip] /path。
    if totals and all(total == passed > 0 for total, passed, _ in totals):
        text = re.sub(r"(?m)^\[skip\] /.*$", "", text)
    ran = sum(map(int, re.findall(r"(?m)^Ran (\d+) tests?\b", text)))
    skipped = sum(map(int, re.findall(r"(?m)^OK \(.*?skipped=(\d+)", text)))
    passed = max(0, ran - skipped)
    if processes is not None:
        # Ran 只数父用例，skipped 也数子测试，二者不能直接相减。
        timings = [item for run in processes for item in run["timings"]]
        if ran != len(timings) or skipped != sum(len(run["skipped"]) for run in processes):
            return "ERROR", ran
        passed = sum(item["passed"] or item["passed_subtests"] > 0 for item in timings)
        if not passed:
            return "SKIP", ran
    cases = ran
    summaries = _PYTEST.findall(text)
    # pytest -qq 省略摘要，有摘要时不能重复计数。
    progress = "".join(re.findall(r"(?m)^([.sxXFE]+)[ \t]*\[[ \t]*\d{1,3}%\]$", text))
    if "F" in progress or "E" in progress:
        return "FAIL", None
    if not summaries:
        cases += len(progress)
        passed += progress.count(".")
    for summary in summaries:
        for count, name in re.findall(r"(\d+) (\w+)", summary.lower()):
            if name in ("failed", "error", "errors") and int(count):
                return "FAIL", None
            if name == "passed":
                passed += int(count)
            if name in ("passed", "skipped", "xfailed", "xpassed"):
                cases += int(count)
    if totals:
        cases = sum(total for total, _, _ in totals)
        passed = sum(ok for _, ok, _ in totals)
    if re.search(r"(?mi)^(?:\[SKIP\]|SKIP\b)", text):
        return "SKIP", cases or None
    if not passed and (totals or summaries or progress or skipped or re.search(
            r"(?mi)^(?:Ran \d+ tests?\b|=*\s*no tests ran\b)", text)):
        return "SKIP", cases
    return "PASS", cases or None


def outcome(text, code):
    return log_result(text, code)[0]


def failure_category(text, code):
    if not code:
        return None
    if re.search(r"(?mi)^\[ERROR\]|\bERROR\b|executor failed|Traceback", text):
        return "execution"
    if re.search(r"FAILED|AssertionError|failures=", text):
        return "assertion"
    return "exit_code"


def redact(text):
    for key, value in os.environ.items():
        if value and re.search(r"token|password|secret|api_?key|credential", key, re.I):
            text = text.replace(value, "[REDACTED]")
    text = re.sub(r"(?im)\b(?:" + _CREDENTIAL + r")" + _ASSIGNMENT + r".*",
                  lambda match: re.match(r"\S+", match.group(0)).group(0) + " [REDACTED]", text)
    return re.sub(r"(?im)\b(cookie|set-cookie)\s*:.*", r"\1: [REDACTED]", text)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _evidence_digest(results: list[dict]) -> str:
    payload = json.dumps(results, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return _sha256(payload.encode("utf-8"))


def _parse_plan(path: Path, errors: list[str]) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    labels: set[str] = set()
    identities: set[str] = set()
    try:
        raw_lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as error:
        errors.append(f"无法读取 plan: {error}")
        return rows
    for line_no, raw in enumerate(raw_lines, 1):
        if not raw.strip():
            continue
        fields = raw.split()
        if len(fields) != 2:
            errors.append(f"plan 第 {line_no} 行格式错误")
            continue
        label, identity = fields
        if label in labels or identity in identities:
            errors.append(f"plan 重复执行身份: {label} {identity}")
            continue
        labels.add(label)
        identities.add(identity)
        rows.append((label, identity))
    if not rows:
        errors.append("plan 为空")
    return rows


def _parse_status(path: Path, errors: list[str]) -> dict[str, tuple[int, Path, int]]:
    rows: dict[str, tuple[int, Path, int]] = {}
    try:
        raw_lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as error:
        errors.append(f"无法读取 status.tsv: {error}")
        return rows
    for line_no, raw in enumerate(raw_lines, 1):
        if not raw.strip():
            continue
        fields = raw.split("\t")
        if len(fields) != 5:
            errors.append(f"status.tsv 第 {line_no} 行格式错误")
            continue
        label, code, log, start, end = fields
        if label in rows:
            errors.append(f"status.tsv 重复执行记录: {label}")
            continue
        try:
            duration = max(0, round((float(end) - float(start)) * 1000))
            rows[label] = int(code), Path(log), duration
        except ValueError:
            errors.append(f"status.tsv 第 {line_no} 行数值错误")
    return rows


def _row_status_errors(outcome_name: str, code: int | None, status: str) -> list[str]:
    if outcome_name not in _OUTCOMES:
        return [f"未知结果状态: {outcome_name}"]
    if outcome_name == "NOT_RUN":
        return [] if code is None else ["NOT_RUN 不应带退出码"]
    if code is None:
        return ["已执行记录缺少退出码"]
    expected_legacy = "FAIL" if code else "PASS"
    errors = []
    if status != expected_legacy:
        errors.append(f"status {status} 与退出码 {code} 矛盾")
    if outcome_name in ("PASS", "SKIP") and code != 0:
        errors.append(f"结论 {outcome_name} 与退出码 {code} 矛盾")
    if outcome_name in ("FAIL", "ERROR") and code == 0:
        errors.append(f"结论 {outcome_name} 与退出码 {code} 矛盾")
    return errors


def publish(batch, work, start=None):
    """发布报告；保留旧 status/TSV 语义，并增加逐行证据校验。"""
    work = Path(work)
    structural_errors: list[str] = []
    planned = _parse_plan(work / "plan", structural_errors)
    rows = _parse_status(work / "status.tsv", structural_errors)
    planned_labels = {label for label, _identity in planned}
    for label in sorted(set(rows) - planned_labels):
        structural_errors.append(f"status.tsv 存在未计划记录: {label}")

    results = []
    row_errors: list[str] = []
    for label, identity in planned:
        row = dict(
            identity=identity,
            status="NOT_RUN",
            duration_ms=0,
            diagnostics=["未执行"],
            artifacts=[],
            execution={
                "source": identity,
                "label": label,
                "identity": identity,
                "status_table": "status.tsv",
                "recorded": label in rows,
                "exit_code": None,
            },
            evidence={"artifact": None, "sha256": None},
            details={"label": label, "outcome": "NOT_RUN", "exit_code": None},
            verification={"valid": False, "evidence_matches": False,
                          "errors": ["没有与计划匹配的执行记录"]},
        )
        results.append(row)
        if label not in rows:
            row_errors.append(f"{label}: 没有与计划匹配的执行记录")
            continue
        code, log_source, duration = rows[label]
        try:
            text = redact(log_source.read_text(encoding="utf-8", errors="replace"))
        except OSError as error:
            structural_errors.append(f"{label}: 无法读取证据日志: {error}")
            row["verification"]["errors"] = [f"无法读取证据日志: {error}"]
            row_errors.append(f"{label}: 无法读取证据日志")
            continue
        log_source.write_text(text, encoding="utf-8")
        case_dir = Path(f"{log_source}.cases")
        runs = ([json.loads(path.read_text()) for path in sorted(case_dir.iterdir())]
                if case_dir.is_dir() else None)
        detail, cases = log_result(text, code, runs)
        legacy_status = "FAIL" if code else "PASS"
        diagnostics = [f"exit {code}"] if code else []
        if detail == "ERROR":
            diagnostics.extend(re.findall(
                r"(?m)(?:\[ERROR\]|ERROR|executor failed|Traceback).*", text)[:3])
        artifact = sha256 = None
        evidence_matches = False
        row_verification_errors = _row_status_errors(detail, code, legacy_status)
        if batch is not None:
            batch = Path(batch)
            artifact = f"suite.{len(results)}"
            artifact_path = batch / artifact
            encoded = text.encode("utf-8")
            artifact_path.write_bytes(encoded)
            sha256 = _sha256(encoded)
            evidence_matches = _sha256(artifact_path.read_bytes()) == sha256
            if not evidence_matches:
                row_verification_errors.append("证据写入后摘要不一致")
            with (batch / "results.tsv").open("a", encoding="utf-8") as stream:
                print(label, code, artifact, sep="\t", file=stream)
        else:
            row_verification_errors.append("未配置证据目录")
        row.update(
            status=legacy_status,
            duration_ms=duration,
            diagnostics=diagnostics,
            artifacts=[artifact] if artifact else [],
            execution={
                "source": identity,
                "label": label,
                "identity": identity,
                "status_table": "status.tsv",
                "recorded": True,
                "exit_code": code,
                "log": str(log_source),
            },
            evidence={"artifact": artifact, "sha256": sha256},
        )
        row["details"].update(
            exit_code=code,
            cases=cases,
            outcome=detail,
            failure_category=failure_category(text, code),
        )
        if runs is not None:
            for run in runs:
                for field in ("collected", "skipped"):
                    run[field] = [redact(name) for name in run[field]]
                for item in run["timings"]:
                    item["id"] = redact(item["id"])
            timings = [item for run in runs for item in run["timings"]]
            row["details"].update(
                processes=runs,
                collected=[name for run in runs for name in run["collected"]],
                skipped=[name for run in runs for name in run["skipped"]],
                slowest=sorted(timings, key=lambda item: -item["duration_ms"])[:10],
            )
        valid = not row_verification_errors and evidence_matches
        row["verification"] = {
            "valid": valid,
            "evidence_matches": evidence_matches,
            "errors": row_verification_errors,
        }
        if not valid:
            row_errors.extend(f"{label}: {item}" for item in row_verification_errors)

    if batch is None:
        if start is not None:
            diagnostic("suites", work, start, results)
        return not structural_errors
    counts = {key: sum(row["details"]["outcome"] == key for row in results) for key in _OUTCOMES}
    executed = {row["execution"]["label"] for row in results
                if row["execution"].get("recorded")}
    complete = bool(planned) and not structural_errors and executed == planned_labels
    evidence_valid = (bool(planned) and not structural_errors
                      and all(row["verification"]["valid"] for row in results))
    verification_errors = sorted(set(structural_errors + row_errors))
    document = {
        "complete": complete,
        "results": results,
        "status_counts": counts,
        "evidence_valid": evidence_valid,
        "planned_identities": sorted(identity for _label, identity in planned),
        "verification": {
            "valid": evidence_valid,
            "errors": verification_errors,
        },
    }
    for key in ("round_id", "baseline"):
        value = os.environ.get("TEST_" + key.upper())
        if value:
            document[key] = value
    for row in results:
        if "round_id" in document:
            row["execution"]["round_id"] = document["round_id"]
        if "baseline" in document:
            row["baseline"] = document["baseline"]
    document["evidence_digest"] = _evidence_digest(results)
    tmp = Path(batch) / ".report"
    tmp.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    tmp.replace(Path(batch) / "report.json")
    if start is not None:
        diagnostic("suites", work, start, results)
    return not structural_errors


if __name__ == "__main__":
    batch = Path(sys.argv[1]) if sys.argv[1] else None
    clean = publish(batch, Path(sys.argv[2]), *sys.argv[3:])
    raise SystemExit(0 if clean else 1)
