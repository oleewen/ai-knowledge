"""Read-only regression diagnostics. All intervals use seconds on one clock."""
from __future__ import annotations

import json
import os
import platform
import sys
import time
import uuid
from pathlib import Path
import logging
import math
from contextlib import suppress
from functools import wraps
from collections import defaultdict


def _union(spans):
    total = 0
    right = None
    for start, end in sorted(spans):
        left = start if right is None else max(start, right)
        total += max(0, end - left)
        right = max(left, end)
    return total


def _optional(func):
    @wraps(func)
    def collect(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception as exc:
            with suppress(Exception):  # A failing log handler is also diagnostic only.
                logging.warning("计时未知 %s: %s", func.__name__, exc)
            return None
    return collect


@_optional
def summary(start, end, events):
    if not (math.isfinite(start) and math.isfinite(end) and start <= end):
        raise ValueError("invalid window")
    events = list(events)
    spans = defaultdict(list)
    for kind, identity, begin, finish in events:
        if kind not in ("execute", "retry", "wait", "reuse") or not start <= begin <= finish <= end:
            raise ValueError(identity)
        spans[kind].append((begin, finish))
    running = spans.get("execute", []) + spans.get("retry", [])
    return dict(elapsed=end - start, busy=_union(running),
                work=sum(b - a for a, b in running),
                wait=_union(spans["wait"]) if "wait" in spans else None,
                groups={k: (len(v), _union(v)) for k, v in spans.items()},
                events=events)


@_optional
def _start():
    import cProfile
    import sys

    if sys.getprofile() is not None:
        raise RuntimeError("profiler already active")
    profiler = cProfile.Profile()
    profiler.enable()
    return profiler


@_optional
def _finish(profiler, emit):
    profiler.disable()
    selected = {"setUp", "place", "copy_meta_tree", "isolated_install", "rollback",
                "run", "_execute_child", "communicate", "safe_load", "loads", "copytree"}
    steps = {}
    for entry in profiler.getstats():
        code = entry.code
        if getattr(code, "co_name", None) in selected:
            filename = code.co_filename.rsplit("/", 1)[-1]
            steps[f"{filename}:{code.co_name}:{code.co_firstlineno}"] = (
                entry.callcount, entry.totaltime)
    emit(steps)


def diagnose(emit, operation, *args, **kwargs):
    """Opt-in inclusive timings for one synchronous operation."""
    profiler = _start()
    try:
        return operation(*args, **kwargs)
    finally:
        if profiler is not None:
            _finish(profiler, emit)


@_optional
def collect(report, status_lines, start, end, extra, conditions):
    """Join a published report to its transient status.tsv before cleanup."""
    rows = {row["execution"]["label"]: row for row in report["results"]
            if row["details"]["outcome"] != "NOT_RUN"}
    events = list(extra)
    timings = []
    for line in status_lines:
        label, _, _, begin, finish = line.rstrip().split("\t")
        row = rows.pop(label)
        identity = row["identity"]
        events.append(("execute", identity, float(begin), float(finish)))
        for process in row["details"].get("processes", []):
            for case in process["timings"]:
                timings.append((identity, case["id"], case["duration_ms"]))
    if rows:
        raise ValueError("missing suite intervals")
    data = summary(start, end, events)
    if data is not None:
        data.update(conditions=conditions,
                    slowest_ms=sorted(timings, key=lambda t: -t[2])[:10])
    return data


@_optional
def now():
    return time.time()


@_optional
def save(repo, phase, start, events, outcome, round_id="", *, report=None, work=None, jobs=None):
    """Keep diagnostics outside evidence, without following output directory links."""
    end = now()
    conditions = dict(machine=platform.platform(), tools=sys.version, jobs=jobs,
                      load=os.getloadavg()[0] if hasattr(os, "getloadavg") else None,
                      outcome=outcome, sample=[event[1] for event in events])
    if report is None:
        data = summary(start, end, events)
    else:
        conditions["sample"] = [row["identity"] for row in report["results"]]
        data = collect(report, (work / "status.tsv").read_text().splitlines(),
                       float(start), end, events, conditions)
    if data is None:
        return
    data.update(phase=phase, round_id=round_id, start=float(start), end=end, conditions=conditions)
    if work and (work / "files.tsv").is_file():
        files = []
        for line in (work / "files.tsv").read_text().splitlines():
            name, slots, begin, finish = line.split("\t")
            files.append(dict(name=name, jobs=int(slots), start=float(begin), end=float(finish)))
        data["files"] = sorted(files, key=lambda row: row["start"])
    if work:
        # File intervals replace their enclosing integration span in this count.
        spans = [(a, b) for kind, identity, a, b in data["events"]
                 if kind == "execute" and not (identity == "integration" and "files" in data)]
        spans.extend((row["start"], row["end"]) for row in data.get("files", []))
        edges = [(point, delta) for a, b in spans if a < b for point, delta in ((a, 1), (b, -1))]
        active = peak = 0
        for _, delta in sorted(edges):
            active += delta
            peak = max(peak, active)
        data["peak_jobs"] = peak
    payload = json.dumps(data, allow_nan=False)
    root = Path(repo) / ".agent-regression"
    root.mkdir(exist_ok=True)
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    parent = os.open(root, flags)
    try:
        with suppress(FileExistsError):
            os.mkdir("measurements", 0o700, dir_fd=parent)
        directory = os.open("measurements", flags, dir_fd=parent)
        try:
            name = f"{phase}-{uuid.uuid4().hex}.json"
            fd = os.open(name, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600, dir_fd=directory)
            with os.fdopen(fd, "w") as stream:
                stream.write(payload)
        finally:
            os.close(directory)
    finally:
        os.close(parent)


@_optional
def suites(work, start, results):
    save(Path(__file__).resolve().parents[3], "suite", start, [],
         [row["details"]["outcome"] for row in results], os.getenv("TEST_ROUND_ID", ""),
         report={"results": results}, work=work, jobs=int(os.environ["TEST_JOBS"]))


@_optional
def compare(rows):
    """Describe a single phase and cache group. Never infer speedup."""
    from statistics import median

    if len(rows) < 6 or len(rows) % 2:
        raise ValueError("need at least three pairs")
    phase, temperature = rows[0]["phase"], rows[0]["temperature"]
    if not isinstance(phase, str) or not phase.strip() or temperature not in ("cold", "warm"):
        raise ValueError("unverified sample group")
    conditions = rows[0]["conditions"]
    if (not all(conditions.get(k) for k in ("machine", "tools", "jobs", "load", "sample"))
            or conditions.get("outcome") != "PASS" or conditions.get("isolated") is not True):
        raise ValueError("unverified conditions")
    values = {"on": [], "off": []}
    previous = None
    for row in rows:
        mode, seconds = row["mode"], row["seconds"]
        if (mode == previous or row["conditions"] != conditions
                or row["phase"] != phase or row["temperature"] != temperature
                or not math.isfinite(seconds) or seconds < 0):
            raise ValueError("unmatched samples")
        values[mode].append(seconds)
        previous = mode
    return {mode: dict(raw=v, median=median(v), low=min(v), high=max(v))
            for mode, v in values.items()}
