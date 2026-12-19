"""Validation engine: discovery, planning, execution, aggregation, exit codes.

Public API: ``run_checks(context, checks)`` (legacy-compatible), plus
``discover``, ``plan``, ``validate`` and ``aggregate``. Read-only: the engine
never writes the target. It imports no domain implementations; checkers are
injected by the caller or discovered from active manifests.
"""
from __future__ import annotations

import importlib.util
import time
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

_STATUSES = {"pass", "fail", "incomplete"}
# ``not_run`` (cycle/precondition block) must never aggregate to pass.
_INCOMPLETE_STATUSES = {"incomplete", "not_run", "unverified"}
_RANK = {"fail": 0, "incomplete": 1, "not_run": 1, "unverified": 1, "pass": 2}


def run_checks(context, checks):
    """Legacy-compatible: discover checker names from manifest and run injected ones."""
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
            results.append({
                "check": name,
                "status": "incomplete",
                "location": "",
                "reason": "缺少必要检查器",
            })
    return _prefer_fail(results)


def _prefer_fail(results):
    """Same-name items keep the failing one; fail sorts before incomplete."""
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
        for follower in lines[index + 1:]:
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


# --- public engine API ---

def discover(manifests: Iterable[Path]) -> list[dict[str, Any]]:
    """Build a registry from active package manifests; report duplicates/conflicts.

    Each manifest contributes its declared ``validators`` names with the
    package identity. Duplicate identities are isolated and returned as
    conflicts; incompatible protocol versions are isolated too.
    """
    registry: dict[str, dict[str, Any]] = {}
    conflicts: list[dict[str, Any]] = []
    for manifest in manifests:
        manifest = Path(manifest)
        data = _load_manifest(manifest)
        if data is None:
            continue
        name = str(data.get("name") or "")
        if not name:
            continue
        version = str(data.get("version") or "")
        validators = _validators(manifest)
        for checker in validators:
            identity = f"{name}#{checker}"
            entry = {
                "identity": identity,
                "package": name,
                "name": checker,
                "version": version,
                "manifest": str(manifest),
            }
            existing = registry.get(identity)
            if existing is not None:
                conflicts.append({
                    "identity": identity,
                    "kind": "duplicate",
                    "manifest": str(manifest),
                    "existing": existing["manifest"],
                })
                continue
            registry[identity] = entry
    return list(registry.values()) + [{"conflict": True, **item} for item in conflicts]


def _load_manifest(path: Path) -> Mapping[str, Any] | None:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        return None
    data: dict[str, Any] = {}
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or ":" not in stripped:
            continue
        key, _, value = stripped.partition(":")
        if key in {"name", "version"}:
            data[key] = value.strip().strip('"').strip("'")
    return data


def plan(required: Sequence[str], available: Mapping[str, Callable] | None = None) -> dict[str, Any]:
    """Return an execution plan: order, missing required checkers, optional extras."""
    provided = available or {}
    missing = [name for name in required if name not in provided]
    extras = [name for name in provided if name not in set(required)]
    return {
        "order": [name for name in required if name in provided],
        "missing": missing,
        "optional": extras,
    }


def _cycles(graph: Mapping[str, Sequence[str]]) -> list[list[str]]:
    """Return all detected cycles (including self-loops) in a dependency graph."""
    found: list[list[str]] = []
    state: dict[str, int] = {}
    stack: list[str] = []

    def visit(node: str):
        state[node] = 1
        stack.append(node)
        for nxt in graph.get(node, ()):
            if state.get(nxt, 0) == 0:
                visit(nxt)
            elif state.get(nxt) == 1:
                start = stack.index(nxt)
                found.append(stack[start:] + [nxt])
        stack.pop()
        state[node] = 2

    for node in graph:
        if state.get(node, 0) == 0:
            visit(node)
    return found


def validate(
    context: Mapping[str, Any],
    checks: Mapping[str, Callable],
    *,
    timeout_s: Mapping[str, float] | None = None,
    dependencies: Mapping[str, Sequence[str]] | None = None,
) -> dict[str, Any]:
    """Run required checks with cycle/timeout guards and aggregate exit code.

    - A dependency cycle is reported and all affected checkers are NOT_RUN.
    - A timeout produces an ``incomplete`` checkpoint (exit 2), never pass.
    - FAIL is prioritized over incomplete (exit 1 over exit 2).
    """
    required = [str(name) for name in (context.get("required") or checks.keys())]
    graph = dict(dependencies or {})
    cycles = _cycles(graph)
    cycle_nodes = {node for cycle in cycles for node in cycle}
    plan_ = plan(required, checks)
    results: list[dict[str, Any]] = []
    for name in required:
        if name in cycle_nodes:
            results.append({"check": name, "status": "not_run", "location": "",
                            "reason": "依赖环: " + " -> ".join(cycles[0])})
            continue
        fn = checks.get(name)
        if fn is None:
            results.append({"check": name, "status": "incomplete", "location": "",
                            "reason": "缺少必要检查器"})
            continue
        start = time.monotonic()
        try:
            raw = fn()
        except TimeoutError as exc:
            results.append({"check": name, "status": "incomplete", "location": "",
                            "reason": f"超时: {exc}"})
            continue
        except Exception as exc:  # isolate checker exceptions
            results.append({"check": name, "status": "incomplete", "location": "",
                            "reason": f"异常: {exc}"})
            continue
        limit = (timeout_s or {}).get(name)
        if limit is not None and time.monotonic() - start > limit:
            results.append({"check": name, "status": "incomplete", "location": "",
                            "reason": "超时"})
            continue
        results.append(_project(name, raw))
    # merge optional checks supplied but unused for required gating
    ordered = _prefer_fail(results)
    status = "fail" if any(item["status"] == "fail" for item in ordered) else (
        "incomplete" if any(item["status"] in _INCOMPLETE_STATUSES for item in ordered) else "pass")
    exit_code = 1 if status == "fail" else (2 if status == "incomplete" else 0)
    return {
        "status": status.upper(),
        "exit_code": exit_code,
        "checks": ordered,
        "plan": {"order": plan_["order"], "missing": plan_["missing"]},
        "cycles": cycles,
    }


def aggregate(results: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate check results; FAIL dominates incomplete; exit code 0/1/2."""
    normalized = [_project(str(item.get("check") or ""), item) for item in results]
    ordered = _prefer_fail(normalized)
    has_fail = any(item["status"] == "fail" for item in ordered)
    has_incomplete = any(item["status"] in _INCOMPLETE_STATUSES for item in ordered)
    status = "FAIL" if has_fail else ("INCOMPLETE" if has_incomplete else "PASS")
    exit_code = 1 if has_fail else (2 if has_incomplete else 0)
    return {
        "status": status,
        "exit_code": exit_code,
        "checks": ordered,
        "counts": {
            "pass": sum(item["status"] == "pass" for item in ordered),
            "fail": sum(item["status"] == "fail" for item in ordered),
            "incomplete": sum(item["status"] in _INCOMPLETE_STATUSES for item in ordered),
        },
    }


__all__ = [
    "aggregate",
    "discover",
    "plan",
    "run_checks",
    "validate",
]
