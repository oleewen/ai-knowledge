"""Read optional recovery hints. Never use them as credentials or evidence."""

import yaml

from .evidence_core.requirements import TicketLoader
from .workspace import snapshot, verify


def checkpoint(feature, statuses):
    path = feature / "state.yaml"
    version = snapshot(path)
    if version is None:
        return {}, []
    try:
        hints = yaml.load(path.read_bytes(), Loader=TicketLoader)
    except yaml.YAMLError as exc:
        raise ValueError("state.yaml 无法解析") from exc
    verify(path, version)
    fields = {"stage", "step", "issue", "expected_status"}
    if not isinstance(hints, dict) or any(
            not isinstance(hints[key], str) or not hints[key].strip()
            for key in fields.intersection(hints)):
        raise ValueError("state.yaml 恢复线索格式错误")
    issue = hints.get("issue")
    expected = hints.get("expected_status")
    differences = []
    if issue is not None or expected is not None:
        actual = statuses.get(issue)
        if actual is None or expected is not None and expected != actual:
            differences.append(dict(issue=issue, expected=expected, actual=actual))
    return hints, differences
