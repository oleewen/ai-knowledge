"""编排外层注入的领域检查器。

只提供 run_checks(context, checks)。不导入其他 agent 包，也不导入命令行入口。
检查器由调用方注入，无参数，返回 check、status、location、reason。
"""
from __future__ import annotations

from pathlib import Path


_STATUSES = {"pass", "fail", "incomplete"}
_RANK = {"fail": 0, "incomplete": 1, "pass": 2}


def run_checks(context, checks):
    """按清单发现检查器名，并执行外层注入的实现。"""
    root = Path(context["root"])
    discovered = _validators(root / "manifest.yaml")
    required = [str(name) for name in context.get("required") or []]
    required_set = set(required)
    provided = checks if isinstance(checks, dict) else {}
    results = []
    seen = set()
    for name in [*discovered, *required]:
        if name in seen:
            continue
        seen.add(name)
        fn = provided.get(name)
        if callable(fn):
            results.append(_project(name, fn()))
        elif name in required_set:
            results.append(
                {
                    "check": name,
                    "status": "incomplete",
                    "location": "",
                    "reason": "缺少必要检查器",
                }
            )
    return _prefer_fail(results)


def _prefer_fail(results):
    """同一检查名保留失败项。有 fail 时失败排在 incomplete 之前，且不改写失败项。"""
    chosen = {}
    order = []
    for item in results:
        name = item["check"]
        if name not in chosen:
            order.append(name)
            chosen[name] = item
            continue
        if _RANK.get(item["status"], 9) < _RANK.get(chosen[name]["status"], 9):
            chosen[name] = item
    ordered = [chosen[name] for name in order]
    return sorted(ordered, key=lambda item: _RANK.get(item["status"], 9))


def _project(name, raw):
    if not isinstance(raw, dict):
        raw = {}
    status = raw.get("status")
    if status not in _STATUSES:
        status = "incomplete"
    location = raw.get("location")
    reason = raw.get("reason")
    return {
        "check": name,
        "status": status,
        "location": "" if location is None else str(location),
        "reason": "" if reason is None else str(reason),
    }


def _validators(path: Path) -> list[str]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        return []
    for index, line in enumerate(lines):
        if line[:1] in {" ", "\t", "#"} or not line.startswith("validators:"):
            continue
        rest = line.split(":", 1)[1].strip()
        if rest.startswith("[") and rest.endswith("]"):
            return [item for item in (_clean(part) for part in rest[1:-1].split(",")) if item]
        found = []
        for follower in lines[index + 1 :]:
            if not follower.strip():
                continue
            if follower[0] not in {" ", "\t"}:
                break
            stripped = follower.strip()
            if not stripped.startswith("- "):
                break
            name = _clean(stripped[2:])
            if name:
                found.append(name)
        return found
    return []


def _clean(value: str) -> str:
    text = value.strip()
    if " #" in text:
        text = text.split(" #", 1)[0].strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in {"'", '"'}:
        text = text[1:-1]
    return text.strip()
