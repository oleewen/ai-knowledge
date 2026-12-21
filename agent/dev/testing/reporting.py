"""Publish results alongside the legacy TSV."""
import json
import os
import re
import sys
from pathlib import Path


def redact(text):
    for key, value in os.environ.items():
        if value and re.search(r"token|password|secret|api_?key|credential", key, re.I):
            text = text.replace(value, "[REDACTED]")
    return re.sub(r"(?im)\b(authorization|bearer|set-cookie|cookie|[\w-]*(?:token|password|secret|api[_-]?key))"
                  r"""["']?(?:\s*[:=]\s*| +).*""", r"\1 [REDACTED]", text)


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
                   diagnostics=["未执行"], artifacts=[], details={"label": label})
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
        count = re.findall(r"(?:总计: |Ran )(\d+)(?= tests?|, 通过:)", text)
        row.update(status="FAIL" if code else "PASS", duration_ms=duration,
                   diagnostics=[f"exit {code}"] if code else [], artifacts=[artifact])
        row["details"].update(exit_code=code, cases=sum(map(int, count)) if count else None)
    if batch is None:
        return
    complete = all(row["status"] != "NOT_RUN" for row in results)
    tmp = batch / ".report"
    tmp.write_text(json.dumps(dict(complete=complete, results=results), ensure_ascii=False))
    tmp.replace(batch / "report.json")


if __name__ == "__main__":
    publish(Path(sys.argv[1]) if sys.argv[1] else None, Path(sys.argv[2]))
