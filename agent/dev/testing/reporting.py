"""Publish results alongside the legacy TSV."""
import json
import os
import re
import sys
from pathlib import Path


_CREDENTIAL = (r"authorization|bearer|set-cookie|[\w-]*(?:token|password|secret|api[_-]?key)")
_ASSIGNMENT = r"""["']?(?:\s*[:=]\s*| +)"""
_AGGREGATE_TOTAL = re.compile(r"(?:总计: )(\d+)(?=, 通过:)")
_UNITTEST_COUNT = re.compile(r"(?:Ran )(\d+)(?= tests?)")
_OUTCOMES = ("PASS", "FAIL", "SKIP", "ERROR", "NOT_RUN")


def outcome(text, code):
    """从公开日志推断详细结果，不改变旧 status 的退出码语义。"""
    if re.search(r"(?mi)^\[SKIP\]|\bSKIP\b|skipped", text):
        return "SKIP"
    if re.search(r"(?mi)^\[ERROR\]|\bERROR\b|executor failed|Traceback", text):
        return "ERROR"
    return "FAIL" if code else "PASS"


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


def publish(batch, work):
    results = []
    rows = {}
    for line in (work / "status.tsv").read_text().splitlines():
        label, code, log, start, end = line.split("\t")
        rows[label] = int(code), Path(log), max(0, round((float(end) - float(start)) * 1000))
    for line in sorted((work / "plan").read_text().splitlines()):
        if not line:
            continue
        label, identity = line.split()
        row = dict(identity=identity, status="NOT_RUN", duration_ms=0,
                   diagnostics=["未执行"], artifacts=[],
                   details={"label": label, "outcome": "NOT_RUN"})
        results.append(row)
        if label not in rows:
            continue
        code, log, duration = rows[label]
        text = redact(log.read_text(errors="replace"))
        log.write_text(text)
        if batch is None:
            continue
        artifact = f"suite.{len(results)}"
        (batch / artifact).write_text(text)
        with (batch / "results.tsv").open("a") as stream:
            print(label, code, artifact, sep="\t", file=stream)
        counts = _AGGREGATE_TOTAL.findall(text) or _UNITTEST_COUNT.findall(text)
        detail = outcome(text, code)
        diagnostics = [f"exit {code}"] if code else []
        if detail == "ERROR":
            errors = re.findall(r"(?m)(?:\[ERROR\]|ERROR|executor failed|Traceback).*", text)
            diagnostics.extend(errors[:3])
        row.update(status="FAIL" if code else "PASS", duration_ms=duration,
                   diagnostics=diagnostics, artifacts=[artifact])
        row["details"].update(exit_code=code, cases=sum(map(int, counts)) if counts else None,
                              outcome=detail, failure_category=failure_category(text, code))
    if batch is None:
        return
    complete = all(row["status"] != "NOT_RUN" for row in results)
    tmp = batch / ".report"
    counts = {key: sum(row["details"]["outcome"] == key for row in results) for key in _OUTCOMES}
    tmp.write_text(json.dumps(dict(complete=complete, results=results, status_counts=counts),
                              ensure_ascii=False))
    tmp.replace(batch / "report.json")


if __name__ == "__main__":
    publish(Path(sys.argv[1]) if sys.argv[1] else None, Path(sys.argv[2]))
