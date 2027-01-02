"""Internal SDD coordinator handoff. No native invocation or policy changes."""
from hashlib import sha256
from pathlib import Path


def _has_receipt(db, owner, task_key):
    """Check parent metadata before opening any event snapshot, including on resume."""
    import sqlite3
    from contextlib import closing

    uri = Path(db).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=0.2)) as conn:
        # Older databases may already contain multiple aliases for the same task.
        matches = conn.execute("""SELECT run, parent_run IS NULL AND
            (outcome='completed' OR summary IS NOT NULL) FROM improvement_runs
            WHERE project=? AND outcome_task=? LIMIT 2""", (owner.project, task_key))
        return matches.fetchall() == [(owner.parent, 1)]


def _summary(data, parent, labels):
    fields = ("status", "main_seconds", "full_seconds", "main_net_seconds", "full_net_seconds")
    result = {key: data[key] for key in fields}
    for key in ("size", "risk", "dependencies", "resources", "coverage", "environment",
                "sample", "scope", "recoveries", "retries"):
        result[key] = labels.get(key)
    result["version"] = labels.get("version") or parent["outcome_version"] or "unknown"
    result["gaps"] = list(data["gaps"])
    return result


def run(project, db, alias, *, request, action, task, available, output, analyze,
        labels=None, history=False, owners=(), versions=(), details=False, sample_by_parent=None):
    """Consume closeout.retro_action's handoff once, or resume a verified completed task."""
    if request != "/sdd /retro":
        return None
    from .cli import improvement_enabled
    project = Path(project)
    if not improvement_enabled(project):
        return "未开启过程改进。"
    if action not in ("handoff", "resume"):
        return action
    if available is not True:
        return "缺少 retro 入口。"

    try:
        from .improvement import resolve_scope
        owner = resolve_scope(db, project, alias).requirement()
        task_key = sha256(task.encode()).hexdigest()
        if not _has_receipt(db, owner, task_key):
            return "缺少唯一匹配的交付完成记录。"

        from .retention import snapshot, save_summary
        view = snapshot(db, project, owner, retro=True)
        status = view.summary["status"] if view.summary else view.parent["outcome"]
        if status != "completed" or view.parent["outcome_task"] != task_key:
            return "缺少匹配的交付完成记录。"

        from .delivery_metrics import calculate
        if view.summary is None:
            data = calculate(view)
            summary = _summary(data, view.parent, labels or {})
        else:
            summary = view.summary
            data = dict(summary, gaps=[*summary["gaps"], "summary-only"])
        if output(data) is not True:
            return "摘要输出未完成。"
        if history is True:
            from collections import Counter
            from .history import compare
            owners = tuple(owners)
            if (view.summary is None and not summary["sample"]
                    and any(item.requirement() == owner for item in owners)):
                sample = (sample_by_parent or {}).get(owner.parent)
                if sample in ("real", "isolated"):
                    summary["sample"] = sample
            comparison = compare(db, project, owners, versions=versions, retro=True,
                                 history=True, details=details, sample_by_parent=sample_by_parent,
                                 current=(owner, summary) if view.summary is None else None)
            comparison["detail_statuses"] = dict(Counter(
                row["status"] for row in comparison["raw"].values()))
            if output(comparison) is not True:
                return "对比输出未完成。"
        if analyze() is not True:
            return "复盘输出未完成。"
        save_summary(db, project, view, summary, retro=True, output_success=True)
        return "复盘摘要已保存。"
    except Exception:
        return "复盘统计、输出或保存清理未完成，请核对后重试。"
