"""Internal M04 contract. Only explicitly selected parent runs in one project."""
import json
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
from statistics import median

from . import improvement
from .cli import improvement_enabled


def compare(db, project, owners, *, versions, retro=False, history=False, details=False):
    """M04 passes resolved Scopes and (baseline, candidate) version labels after opt-in.

    Use matching sample labels (real or isolated) and inclusive elapsed windows
    including diagnostics. Raw views lack comparison features: report separately.
    faster describes this track only. Never extrapolate to the whole project.
    """
    if retro is not True or history is not True or not improvement_enabled(Path(project)):
        raise ValueError("unauthorized historical comparison")
    key = improvement.project_key(project)
    selected = {owner.parent: owner.requirement() for owner in owners if owner.project == key}
    result = dict(summaries=0, raw={}, expired=[], details=[], missing=[],
                  bias=["reviewed-only", "not-population", "success-only-durations"])
    samples = []
    uri = Path(db).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=0.2)) as conn:
        for parent, owner in selected.items():
            row = conn.execute("""SELECT summary, expired OR EXISTS (
                SELECT 1 FROM improvement_runs c WHERE c.project=p.project
                AND c.parent_run=p.run AND c.version=4 AND c.expired=1)
                FROM improvement_runs p WHERE project=? AND run=?
                AND parent_run IS NULL AND spec IS NULL AND version=4""", (key, parent)).fetchone()
            summary = json.loads(row[0]) if row and row[0] else None
            expired = bool(row and row[1])
            if row and summary is None and details is True:
                from . import delivery_metrics, retention
                view = retention.snapshot(db, project, owner, retro=True)
                summary, expired = view.summary, view.expired
                if summary is None and (view.events or view.parent["outcome"]):
                    result["raw"][parent] = delivery_metrics.calculate(view, full=False)
                    result["details"].append(parent)
            if expired or (summary and "expired" in summary["gaps"]):
                result["expired"].append(parent)
            if summary is not None:
                samples.append(summary)
            elif parent not in result["raw"]:
                result["missing"].append(parent)
    result["summaries"] = len(samples)
    if result["details"]:
        result["bias"].append("ungrouped-details")
    tracks = defaultdict(lambda: defaultdict(list))
    for sample in samples:
        tracks[sample.get("sample") or "unknown"][sample["version"]].append(sample)
    result["tracks"] = {name: _pair(groups, versions, result["missing"] or result["details"])
                        for name, groups in tracks.items()}
    return result


WINDOWS = ("main_seconds", "full_seconds", "main_net_seconds", "full_net_seconds")


def _group(rows):
    statuses = Counter(row["status"] for row in rows)
    successes = [row for row in rows if row["status"] == "completed"]
    times = {}
    for field in WINDOWS:
        values = [row[field] for row in successes if row.get(field) is not None]
        if values:
            times[field] = dict(n=len(values), median=median(values),
                                spread=max(values) - min(values), worst=max(values))
    recoveries = [row.get("recoveries") for row in rows]
    return dict(total=len(rows), statuses=dict(statuses), success_rate=len(successes) / len(rows),
                recoveries=None if None in recoveries else sum(recoveries), times=times)


def _mismatch(rows):
    issues = []
    for key in ("sample", "size", "risk", "dependencies", "coverage", "scope",
                "resources", "environment"):
        values = {row.get(key) for row in rows}
        if len(values) != 1 or values.intersection({None, "unknown"}):
            issues.append(key)
    if any(row.get("complete") is False or row["gaps"] for row in rows):
        issues.append("gaps")
    if any(row["status"] not in ("completed", "terminated", "failed", "interrupted")
           for row in rows):
        issues.append("status")
    successes = [row for row in rows if row["status"] == "completed"]
    for field in WINDOWS:
        present = sum(row.get(field) is not None for row in successes)
        if (present or field in WINDOWS[:2]) and present != len(successes):
            issues.append(field)
    return issues


def _pair(groups, versions, incomplete):
    baseline, candidate = versions
    stats = {version: _group(rows) for version, rows in groups.items()}
    pair = dict(groups=stats, comparable=False, faster=False, investigate=[], median_delta={})
    if baseline == candidate or set(stats) != {baseline, candidate}:
        pair["mismatch"] = ["version"]
        return pair
    pair["mismatch"] = _mismatch(groups[baseline] + groups[candidate])
    if incomplete:
        pair["mismatch"].append("missing-samples")
    if pair["mismatch"]:
        return pair
    pair["comparable"] = True
    before, after = stats[baseline], stats[candidate]
    if after["success_rate"] < before["success_rate"]:
        pair["investigate"].append("reliability")
    for field in WINDOWS:
        if field in before["times"] and field in after["times"]:
            pair["median_delta"][field] = (after["times"][field]["median"]
                                           - before["times"][field]["median"])
            if any(after["times"][field][k] > before["times"][field][k]
                   for k in ("median", "worst", "spread")):
                pair["investigate"].append(field)
    pair["faster"] = (not pair["investigate"]
                      and pair["median_delta"].get("full_seconds", 0) < 0)
    return pair
