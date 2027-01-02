"""Internal M04 contract. Only explicitly selected parent runs in one project."""
import json
import re
import sqlite3
import time
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
from statistics import median

from . import improvement
from .cli import improvement_enabled


def compare(db, project, owners, *, versions, retro=False, history=False, details=False,
            sample_by_parent=None, current=None):
    """M04 passes resolved Scopes and (baseline, candidate) version labels after opt-in.

    Use matching sample labels (real or isolated) and inclusive elapsed windows
    including diagnostics. sample_by_parent supplies verified real/isolated labels
    for unsaved receipts only. current is the coordinator's (owner, summary)
    before persistence. Missing features preclude a speed comparison.
    expired flags known gaps, expiry_unknown flags unverifiable collection dates.
    faster describes this track only. Never extrapolate to the whole project.
    """
    if retro is not True or history is not True or not improvement_enabled(Path(project)):
        raise ValueError("unauthorized historical comparison")
    key = improvement.project_key(project)
    selected = {owner.parent: owner.requirement() for owner in owners if owner.project == key}
    result = dict(summaries=0, raw={}, expired=[], expiry_unknown=[], details=[], missing=[],
                  bias=["reviewed-only", "not-population", "success-only-durations"])
    samples = []
    uri = Path(db).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=0.2)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("BEGIN")
        now = time.time()
        for parent, owner in selected.items():
            row = conn.execute("""SELECT summary, expired OR EXISTS (
                SELECT 1 FROM improvement_runs c WHERE c.project=p.project
                AND c.parent_run=p.run AND c.version=4 AND c.expired=1)
                FROM improvement_runs p WHERE project=? AND run=?
                AND parent_run IS NULL AND spec IS NULL AND version=4
                AND NOT EXISTS (SELECT 1 FROM improvement_runs other
                    WHERE other.project=p.project AND other.outcome_task=p.outcome_task
                    AND other.run<>p.run)""", (key, parent)).fetchone()
            summary = json.loads(row[0]) if row and row[0] else None
            # Only selected, unambiguous owners reach this fallback. Persisted data wins.
            if row and summary is None and current and owner == current[0]:
                summary = current[1]
            expired = bool(row and row[1])
            if row and summary is None:
                data, expired, unknown = _unsaved(conn, owner, now, expired, details is True)
                if unknown:
                    result["expiry_unknown"].append(parent)
                if data is not None:
                    result["raw"][parent] = data
                    result["details"].append(parent)
            if expired or (summary and "expired" in summary["gaps"]):
                result["expired"].append(parent)
            if summary is not None:
                samples.append(summary)
            elif parent not in result["raw"]:
                result["missing"].append(parent)
    result["summaries"] = len(samples)
    # Only the receipt can establish a version. Never infer a sample from other runs.
    for parent, data in result["raw"].items():
        if "version" not in data or data["version"] not in versions or data["status"] not in (
                "completed", "failed", "interrupted", "terminated"):
            if "ungrouped-details" not in result["bias"]:
                result["bias"].append("ungrouped-details")
            continue
        sample = (sample_by_parent or {}).get(parent)
        samples.append(dict(data, sample=sample if sample in ("real", "isolated") else "unknown",
                            complete=False))
    tracks = defaultdict(lambda: defaultdict(list))
    for sample in samples:
        tracks[sample.get("sample") or "unknown"][sample["version"]].append(sample)
    result["tracks"] = {name: _pair(groups, versions, result["missing"] or result["details"])
                        for name, groups in tracks.items()}
    return result


def _unsaved(conn, owner, now, expired, details):
    """Check retention metadata only by default. This transaction never runs cleanup."""
    runs = conn.execute("""SELECT run, parent_run, spec, collected_at,
        outcome IS NOT NULL AS has_outcome, outcome_collected_at
        FROM improvement_runs WHERE project=? AND version=4
        AND (run=? OR parent_run=?) ORDER BY parent_run, run""",
        (owner.project, owner.parent, owner.parent)).fetchall()
    cutoff = now - improvement.LIFETIME
    unknown = False
    for row in runs:
        if not improvement.valid_binding(owner.project, row["run"], row["parent_run"], row["spec"]):
            return None, expired, True
        dates = [row["collected_at"]]
        if row["has_outcome"]:
            dates.append(row["outcome_collected_at"])
        for date in dates:
            if not isinstance(date, (float, int)) or not 0 <= date <= now:
                unknown = True
            elif date <= cutoff:
                expired = True
    if unknown or not details:
        return None, expired, unknown

    from . import delivery_metrics, retention

    events = []
    for row in runs:
        run = row["run"]
        counts = conn.execute(f"""SELECT
            (SELECT count(*) FROM spans WHERE run=?),
            (SELECT count(*) FROM span_context WHERE run=?),
            (SELECT count(*) FROM spans JOIN span_context USING({improvement.KEY}) WHERE run=?)
            """, (run, run, run)).fetchone()
        if len(set(counts)) != 1:
            return None, expired, False
        for date, in conn.execute("SELECT coalesce(start,finish) FROM spans WHERE run=?", (run,)):
            if not isinstance(date, (float, int)) or not 0 <= date <= now:
                return None, expired, True
            expired |= date <= cutoff
        events.extend(dict(event) for event in conn.execute(f"""
            SELECT * FROM spans JOIN span_context USING({improvement.KEY})
            WHERE run=? AND coalesce(start,finish)>? ORDER BY start,spans.rowid""", (run, cutoff)))
    parent = conn.execute("""SELECT run, outcome, outcome_at, outcome_clock,
        outcome_version, outcome_task FROM improvement_runs
        WHERE project=? AND run=? AND outcome IS NOT NULL AND outcome_collected_at>?""",
        (owner.project, owner.parent, cutoff)).fetchone()
    if not events and not parent:
        return None, expired, False
    parent = parent or dict(run=owner.parent, outcome=None, outcome_clock=None)
    view = retention.Snapshot(owner, parent, runs[1:], events, expired, None, "")
    data = delivery_metrics.calculate(view, full=False)
    # The query above dates the receipt independently of expired window events.
    if (parent["outcome"] and re.fullmatch(r"[0-9a-f]{64}", parent["outcome_task"] or "")
            and re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", parent["outcome_version"] or "")):
        data["version"] = parent["outcome_version"]
    return data, expired, False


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
    counts = {}
    for key in ("recoveries", "retries"):
        values = [row.get(key) for row in rows]
        counts[key] = None if None in values else sum(values)
    return dict(total=len(rows), statuses=dict(statuses), success_rate=len(successes) / len(rows),
                times=times, **counts)


def _unknown(value):
    return value is None or (isinstance(value, str) and value.strip().casefold() in ("", "unknown"))


def _mismatch(rows):
    issues = []
    for key in ("sample", "size", "risk", "dependencies", "coverage", "scope",
                "resources", "environment"):
        values = {row.get(key) for row in rows}
        if len(values) != 1 or any(map(_unknown, values)):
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
    if baseline == candidate or any(map(_unknown, stats)) or set(stats) != {baseline, candidate}:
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
