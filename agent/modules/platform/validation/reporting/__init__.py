"""Reporting: offline consumption of standard validation results.

Renders JSON/terminal/Markdown (7 chapters)/optional HTML (self-contained and
escaped). Selection, filtering and redaction affect presentation only and
never alter the underlying verdict. Comparison never marks an un-rechecked
item as resolved.
"""
from __future__ import annotations

import html
import json
from typing import Any, Iterable, Mapping, Sequence

MARKDOWN_CHAPTERS = ("结论", "范围", "统计", "失败诊断", "未完成与覆盖缺口", "执行基线", "附录")
PROFILES = ("compact", "standard", "detailed")


def standard(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Return a normalized copy of a standard result; verdict untouched."""
    return json.loads(json.dumps(dict(payload), ensure_ascii=False))


def _status(payload: Mapping[str, Any]) -> str:
    return str(payload.get("status") or payload.get("result") or "UNKNOWN")


def render_json(payload: Mapping[str, Any], *, indent: int = 2) -> str:
    return json.dumps(standard(payload), ensure_ascii=False, indent=indent, sort_keys=True)


def render_terminal(payload: Mapping[str, Any], *, profile: str = "standard") -> str:
    if profile not in PROFILES:
        raise ValueError(f"非法展示 Profile: {profile}")
    lines = [f"status: {_status(payload)}"]
    for item in _checks(payload):
        lines.append(f"  [{item.get('status')}] {item.get('check')}: {item.get('reason', '')}".rstrip(": "))
    return "\n".join(lines) + "\n"


def _checks(payload: Mapping[str, Any]) -> list[dict[str, Any]]:
    value = payload.get("checks") or payload.get("results") or []
    return [dict(item) for item in value if isinstance(item, Mapping)]


def render_markdown(payload: Mapping[str, Any]) -> str:
    checks = _checks(payload)
    counts = payload.get("counts") or {}
    lines = [f"# 校验报告：{_status(payload)}", ""]
    lines += ["## 结论", "", f"- 状态：{_status(payload)}", f"- 退出码：{payload.get('exit_code', '')}", ""]
    lines += ["## 范围", "", f"- 对象数：{len(checks)}", ""]
    lines += ["## 统计", "", f"- 通过：{counts.get('pass', 0)}", f"- 失败：{counts.get('fail', 0)}",
              f"- 未完成：{counts.get('incomplete', 0)}", ""]
    lines += ["## 失败诊断", ""]
    fails = [item for item in checks if item.get("status") in ("fail", "FAIL")]
    lines += [f"- {item.get('check')}: {item.get('reason', '')}" for item in fails] or ["- 无"]
    lines += ["", "## 未完成与覆盖缺口", ""]
    incomplete = [item for item in checks if item.get("status") in ("incomplete", "NOT_RUN", "UNVERIFIED")]
    lines += [f"- {item.get('check')}: {item.get('reason', '')}" for item in incomplete] or ["- 无"]
    lines += ["", "## 执行基线", "", f"- 基线：{payload.get('baseline', '未记录')}", ""]
    lines += ["## 附录", "", "原始结论保持不变；筛选与脱敏仅影响展示。", ""]
    return "\n".join(lines) + "\n"


def render_html(payload: Mapping[str, Any], *, title: str = "校验报告") -> str:
    checks = _checks(payload)
    rows = "".join(
        f"<tr><td>{html.escape(str(item.get('check', '')))}</td>"
        f"<td>{html.escape(str(item.get('status', '')))}</td>"
        f"<td>{html.escape(str(item.get('reason', '')))}</td></tr>"
        for item in checks
    )
    return (
        "<!doctype html><html lang=\"zh\"><head><meta charset=\"utf-8\">"
        f"<title>{html.escape(title)}</title></head><body>"
        f"<h1>{html.escape(title)}：{html.escape(_status(payload))}</h1>"
        "<table><thead><tr><th>检查</th><th>状态</th><th>说明</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></body></html>\n"
    )


def render(payload: Mapping[str, Any], *, fmt: str = "json", **kwargs) -> str:
    if fmt == "json":
        return render_json(payload)
    if fmt == "terminal":
        return render_terminal(payload, **kwargs)
    if fmt == "markdown":
        return render_markdown(payload)
    if fmt == "html":
        return render_html(payload, **kwargs)
    raise ValueError(f"未知输出格式: {fmt}")


def select(payload: Mapping[str, Any], *, status: str | None = None) -> dict[str, Any]:
    """Filter displayed checks; the top-level verdict is never recomputed."""
    result = standard(payload)
    if status:
        result["checks"] = [c for c in _checks(result) if c.get("status") == status]
    return result


def redact(payload: Mapping[str, Any], *, keys: Iterable[str] = ("path", "token", "secret")) -> dict[str, Any]:
    """Minimal disclosure: mask sensitive-looking keys in displayed items."""
    hidden = {str(k).lower() for k in keys}

    def mask(value):
        if isinstance(value, Mapping):
            return {k: ("***" if str(k).lower() in hidden else mask(v)) for k, v in value.items()}
        if isinstance(value, list):
            return [mask(item) for item in value]
        return value

    return mask(standard(payload))


def compare(previous: Mapping[str, Any], current: Mapping[str, Any]) -> dict[str, Any]:
    """Offline comparison: new/resolved/persisting/unreferenced items.

    An item missing from the current run is ``unrechecked`` (never resolved).
    """
    prev = {str(item.get("check")): item for item in _checks(previous)}
    curr = {str(item.get("check")): item for item in _checks(current)}
    new = sorted(set(curr) - set(prev))
    removed = sorted(set(prev) - set(curr))
    resolved = sorted(
        name for name in set(prev) & set(curr)
        if str(prev[name].get("status")) in ("fail", "FAIL")
        and str(curr[name].get("status")) == "pass"
    )
    persisting = sorted(
        name for name in set(prev) & set(curr)
        if str(curr[name].get("status")) in ("fail", "FAIL")
    )
    return {
        "new": new,
        "resolved": resolved,
        "persisting": persisting,
        "unrechecked": removed,
    }


__all__ = [
    "MARKDOWN_CHAPTERS",
    "PROFILES",
    "compare",
    "redact",
    "render",
    "render_html",
    "render_json",
    "render_markdown",
    "render_terminal",
    "select",
    "standard",
]
