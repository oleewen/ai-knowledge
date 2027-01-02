"""Explicit retrospective only. Durations are in seconds for one requirement."""
import math

from .timing import ANNOTATIONS, MILESTONES, metrics, normalize, union


def _clip(rows, start, end):
    for row in rows:
        left, right = row["start"], row["finish"]
        if left is not None and left > end or right is not None and right < start:
            continue
        yield dict(row, start=max(start, left) if left is not None else None,
                   finish=min(end, right) if right is not None else None)


def _window(rows, start, end):
    exclusive, blockers, uncertain = [], [], []
    for row in rows:
        if row["stage"] in ANNOTATIONS:
            continue
        left, right = row["start"], row["finish"]
        if left is None or right is None:
            # A missing endpoint may hide concurrent activity up to the window edge.
            uncertain.append((start if left is None else left, end if right is None else right))
            continue
        pair = left, right
        if (row["stage"] == "approval" and row["result"] == "ok"
                and row["resource"] == "user-exclusive" and row["evidence"]):
            exclusive.append(pair)
        else:
            blockers.append(pair)
    # |A minus B| = |A union B| - |B|, even across concurrent child runs.
    excluded = blockers + uncertain
    elapsed = end - start
    remaining = max(0, elapsed - union(blockers))
    deducted = min(remaining, max(0, union(exclusive + excluded) - union(excluded)))
    # Known work and other waits remain known even under an open span.
    unknown = remaining - deducted
    detail = metrics(rows, True, per_ticket=True)
    return dict(seconds=elapsed, deducted_seconds=deducted, net_seconds=elapsed - deducted,
                work_seconds=detail["work"], critical_path_seconds=detail["critical_path"],
                unknown_seconds=unknown)


def calculate(view, *, full=True):
    """Consume retention.snapshot without mutating the input used by save_summary."""
    if view.summary is not None:
        return view.summary
    rows = list(normalize(view.events))
    parent = view.parent
    end = parent["outcome_at"] if parent["outcome"] == "completed" else None
    gaps = []
    data = {"deliveries": int(parent["outcome"] == "completed"),
            "status": parent["outcome"] or "unknown", "gaps": gaps}
    changes = dict(addition=0, omission=0, deviation=0, unknown=0)
    for row in rows:
        if row["stage"] == "rework":
            reason = row["resource"]
            changes[reason if row["evidence"] and reason in changes else "unknown"] += 1
    changes["rework"] = changes["omission"] + changes["deviation"]
    data["changes"] = changes
    if changes["unknown"]:
        gaps.append("unknown-change")
    if view.expired:
        gaps.append("expired")
    if not isinstance(end, (int, float)) or not math.isfinite(end):
        gaps.append("missing-end")
        end = None
    if any(r["start"] is None or r["finish"] is None for r in rows):
        gaps.append("incomplete")
    clock = parent["outcome_clock"]
    events = [r for r in rows if r["stage"] not in MILESTONES]
    mixed = any(r["clock_id"] != clock for r in events)
    if mixed:
        gaps.append("mixed-clocks")

    # Drill down over the full window when available, otherwise the main window.
    detail_rows = []
    for name, marker in (("main", "consensus-confirmed"), ("full", "run-start")):
        mark = next((r for r in rows
                     if r["run"] == parent["run"] and r["stage"] == marker), None)
        values = dict.fromkeys(("seconds", "deducted_seconds", "net_seconds",
                                "work_seconds", "critical_path_seconds", "unknown_seconds"))
        if mark is None or mark["start"] is None:
            gaps.append("missing-" + marker)
        elif mark["clock_id"] != clock:
            gaps.append(name + "-clock")
        elif not mixed and not view.expired and end is not None:
            start = mark["start"]
            if start > end:
                gaps.append(name + "-reversed")
            else:
                detail_rows = list(_clip(events, start, end))
                values = _window(detail_rows, start, end)
        data.update({name + "_" + key: value for key, value in values.items()})

    if full:
        grouped = {}
        for row in detail_rows:
            grouped.setdefault(row["run"], []).append(row)
        data["specs"] = {
            child["spec"]: metrics(grouped.get(child["run"], []), True)
            for child in view.children if child["spec"]
        }
    return data
