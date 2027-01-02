"""Aggregate live Spec facts without claiming or changing the workspace."""

from pathlib import Path
from types import SimpleNamespace

from .recovery.session import session_command
from .state import checkpoint
from .acceptance import acceptance_errors, feature_status
from .tickets import Snapshot, inspect_feature
from .workspace import in_consensus, is_spec_name, locked, resolve_feature


class _ArchiveSnapshot(Snapshot):
    """Resolve only enumerated archive files, never make an archive active."""

    def resolve(self, issue):
        if issue in self.paths:
            return self.paths[issue]
        if (isinstance(issue, Path) and issue.parent == self.feature / "issues"
                and issue.resolve() == issue and issue.is_file()):
            return issue
        raise ValueError("归档工单缺失或路径无效")


def archived_status(path):
    path = path.resolve()
    errors = acceptance_errors(path, snapshot=_ArchiveSnapshot(path))
    outcome = "unknown" if errors else "completed"
    return dict(ok=True, errors=[], ready=[], state="archived", stage="delivery",
                step="archived", next=None, acceptance=outcome, delivery=outcome,
                acceptance_errors=errors, discrepancies=[])


def status(workspace, *, root=None, explicit=None, context=None, associated=None,
           view=None):
    if explicit is not None and context is None and associated is None:
        path = Path(workspace) / explicit
        base = (Path(workspace) / (root if root is not None else ".sdd")).resolve()
        if (not in_consensus(base) and path.parent.name == "archive" and is_spec_name(path.name)
                and path.is_dir() and not path.is_symlink()
                and path.resolve().parent == base / "archive"):
            return _view(archived_status(path), view)
    feature = resolve_feature(workspace, root=root, explicit=explicit,
                              context=context, associated=associated)
    from .publish import check_pending, require_complete

    blocker = None
    with locked(feature, read_only=True) as acquired:
        try:
            if acquired:
                require_complete(feature, locked=True)
            else:
                check_pending(feature)
        except (ValueError, OSError) as error:
            blocker = str(error)
        snapshot = Snapshot(feature)
        graph = inspect_feature(feature, snapshot=snapshot)
    result = feature_status(feature, graph, snapshot=snapshot)
    if blocker:
        result.update(publication_blocker=blocker, ready=[], state="blocked")
    accepted = result["state"] == "completed"
    hints, differences = checkpoint(feature, graph["statuses"])
    stage = "delivery" if accepted else "development"
    if result["state"] == "draft" and hints.get("stage") in ("goal", "framework", "requirements"):
        stage = hints["stage"]
    if hints.get("stage", stage) != stage:
        differences.append(dict(stage=hints["stage"], actual=stage))
    session = session_command(SimpleNamespace(feature=feature, root=None, cannot_return=False))
    if session["action"] == "unoccupied":
        for issue, actual in graph["statuses"].items():
            if actual in ("claimed", "implemented"):
                differences.append(dict(issue=issue, expected="occupied", actual="unoccupied"))
    step = {
        "draft": "design", "ready": "claim", "implementing": "implement",
        "blocked": "unblock", "verifying": "verify", "completed": "confirm_delivery",
    }[result["state"]]
    action = step
    if differences:
        action = "reconcile"
    elif session["action"] in ("manual", "return"):
        action = session["action"]
    elif result["state"] == "draft" and "step" in hints:
        step = hints["step"]
        action = "resume"
    result.update(acceptance="completed" if accepted else "pending", delivery="pending",
                  stage=stage, step=step, discrepancies=differences,
                  session=session["action"], next=action)
    if blocker:
        result["next"] = "manual"
    return _view(result, view)


def _view(result, view):
    if view is None:
        return result
    fields = {
        "progress": ("stage", "step", "next", "session"),
        "tickets": ("statuses", "dependencies", "ready", "waiting", "unmet_dependencies", "blocked"),
        "acceptance": ("acceptance", "acceptance_errors", "delivery"),
    }
    if view not in fields:
        raise ValueError(f"未知状态视图 {view}")
    keys = ("ok", "errors", "state", "discrepancies", "publication_blocker") + fields[view]
    return {key: result[key] for key in keys if key in result}
