"""Bootstrap: staged empty-environment bring-up with resumable checkpoints.

Supports ``agent``, ``docs`` and ``both``. Agent runs first; an Agent failure
blocks the knowledge stage. A knowledge failure keeps the already installed
Agent and only the unfinished stage is retried. Preview never performs a
persistent write.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Sequence

COMPONENTS = ("agent", "docs", "both")
STAGES = ("agent", "knowledge", "completion")


class BootstrapError(ValueError):
    """Component selection or stage orchestration is invalid."""


@dataclass
class StageResult:
    name: str
    status: str = "pending"      # pending | done | failed
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "status": self.status, "detail": self.detail}


def stages_for(component: str) -> tuple[str, ...]:
    if component not in COMPONENTS:
        raise BootstrapError(f"未知组件: {component}")
    if component == "agent":
        return ("agent", "completion")
    if component == "docs":
        return ("knowledge", "completion")
    return STAGES


def preview(component: str) -> dict[str, Any]:
    """Zero-write overall preview: which stages would run, in order."""
    return {"component": component, "stages": list(stages_for(component)), "writes": False}


def orchestrate(component: str, runners: Mapping[str, Callable[[], Any]],
                *, resume: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Run stages in order with blocking and resume semantics.

    - An ``agent`` failure blocks the knowledge stage entirely.
    - A ``knowledge`` failure keeps the completed Agent stage.
    - ``resume`` marks stages already done; only unfinished stages run.
    """
    plan = stages_for(component)
    state = {name: StageResult(name) for name in plan}
    for name, status in (resume or {}).items():
        if name in state and status == "done":
            state[name] = StageResult(name, "done", "resumed")
    blocked = False
    for name in plan:
        stage = state[name]
        if stage.status == "done":
            continue
        if blocked:
            stage.status = "pending"
            stage.detail = "前置阶段失败，阻断"
            continue
        if name == "knowledge" and state.get("agent") is not None and state["agent"].status == "failed":
            stage.status = "pending"
            stage.detail = "Agent 阶段失败，阻断知识库阶段"
            blocked = True
            continue
        runner = runners.get(name)
        if runner is None:
            stage.status = "failed"
            stage.detail = "缺少阶段实现"
            blocked = True
            continue
        try:
            runner()
        except Exception as exc:  # stage failure keeps prior successes
            stage.status = "failed"
            stage.detail = str(exc)
            blocked = True
            continue
        stage.status = "done"
    completed = [name for name in plan if state[name].status == "done"]
    unfinished = [name for name in plan if state[name].status != "done"]
    return {
        "component": component,
        "stages": [state[name].to_dict() for name in plan],
        "completed": completed,
        "unfinished": unfinished,
        "agent_preserved": "agent" in completed,
    }


def resume_from(result: Mapping[str, Any]) -> dict[str, str]:
    """Build a resume map from a previous run: only finished stages are skipped."""
    return {str(item["name"]): str(item["status"])
            for item in result.get("stages") or []
            if str(item.get("status")) == "done"}


__all__ = [
    "BootstrapError",
    "COMPONENTS",
    "STAGES",
    "StageResult",
    "orchestrate",
    "preview",
    "resume_from",
    "stages_for",
]
