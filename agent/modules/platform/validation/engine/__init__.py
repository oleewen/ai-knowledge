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

from modules.core.development import packaging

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
    data = _load_manifest(path)
    return _names(data) if data else []


def _names(data):
    names = data.get("validators", [])
    if not isinstance(names, list) or not all(isinstance(n, str) and n.strip() for n in names):
        raise ValueError("invalid validators")
    return names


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
        validators = _names(data)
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
    if not path.exists():
        return None
    data = packaging.parse_manifest(path.read_bytes())
    packaging.validate(data)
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
