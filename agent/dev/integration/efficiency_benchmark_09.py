"""B15. Read a JSON array from stdin and print a local assessment.

Use reviewed records only. first_s and release_s are Unix seconds for first
ticket start and acceptance release. wait_s is included. spec_s and cleanup_s
are separate optional durations. evidence identifies the reviewed source.
Gates are attestations (explained means no unexplained failures). This tool
does not authenticate evidence or authorize deployment.
"""
import hashlib
import json
from statistics import median
import sys


GATES = ("authorized", "protected", "prior_verified", "coverage_ok",
         "independent", "explained", "passed")
PROFILE = ("scale", "hardware", "cache", "version", "coverage", "concurrency")


def validate(rows):
    seen = set()
    profile = None
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict) or row.get("kind") != "real":
            yield f"{index}: 非真实运行"
            continue
        for key in ("run", "evidence", *PROFILE[:-1]):
            value = row.get(key)
            if not isinstance(value, str) or not value.strip() or value.strip() != value:
                yield f"{index}: 缺失或无效 {key}"
        for key in ("run", "evidence", "first_s"):
            identity = key, str(row.get(key))
            if identity in seen:
                yield f"{index}: 重复 {key}"
            seen.add(identity)
        current = [row.get(key) for key in PROFILE]
        if profile is None:
            profile = current
        elif profile != current:
            yield f"{index}: 不可比"
        for key in ("spec_s", "cleanup_s"):
            if row.get(key) is not None and (type(row[key]) is not int or row[key] < 0):
                yield f"{index}: 无效 {key}"
        required = ("first_s", "release_s", "wait_s", "concurrency")
        if any(type(row.get(k)) is not int or row[k] < 0 for k in required):
            yield f"{index}: 时间或并发缺失或无效"
        elif not row["concurrency"] or not row["wait_s"] <= row["release_s"] - row["first_s"] > 0:
            yield f"{index}: 时间或并发越界"


def evaluate(rows):
    errors = list(validate(rows)) if isinstance(rows, list) else ["需要数组"]
    stopped = False
    for index, row in enumerate(rows if isinstance(rows, list) else [], 1):
        if isinstance(row, dict):
            for key in GATES:
                if row.get(key) is not True:
                    stopped |= row.get(key) is False
                    errors.append(f"{index}: {key} 未通过或未核实")
    if errors:
        rows = []
    runs = [{"spec_s": None, "cleanup_s": None, **row,
             "elapsed_s": row["release_s"] - row["first_s"]} for row in rows]
    times = [row["elapsed_s"] for row in runs]
    middle = median(times) if times else None
    performance = "未验证"
    if len(times) >= 3:
        performance = "达标" if middle <= 5400 else "未达标"
    decision = {"未验证": "待验", "达标": "待复核", "未达标": "不推广"}[performance]
    functional = "通过" if runs else "未验证"
    return dict(errors=errors, count=len(times), runs=runs, median_s=middle,
                slowest_s=max(times, default=None), performance=performance,
                functional="未通过" if stopped else functional,
                decision="停止推广" if stopped else decision)


if __name__ == "__main__":
    raw = sys.stdin.buffer.read()
    try:
        result = evaluate(json.loads(raw.strip() or b"[]"))
    except (ValueError, RecursionError):
        sys.exit("无效 JSON，未验证")
    result["input_sha256"] = hashlib.sha256(raw).hexdigest()
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
