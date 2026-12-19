"""Validation public contracts: registration, request, result, coverage, statuses.

Contracts define protocol only: no checks execute here and no domain rules are
owned here. Statuses, severity, necessity and execution state are separate
fields so an unverified/failed/not-run assertion is never flattened to pass.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

STATUSES = ("PASS", "FAIL", "UNVERIFIED", "NOT_RUN", "NOT_APPLICABLE")
DOMAIN_MARKERS = ("LAYER_CROSS",)
SEVERITIES = ("error", "warning", "info")
NECESSITY = ("required", "optional")
EXECUTION = ("executed", "not_run", "cancelled", "timeout", "unverified")

PROTOCOL_VERSION = "1"


@dataclass(frozen=True)
class CheckerRegistration:
    """A public read-only checker declared by a package manifest."""

    package: str          # package identity, e.g. platform/validation
    name: str             # in-package checker name
    export: str           # public export path
    protocol: str = PROTOCOL_VERSION
    objects: tuple[str, ...] = ()
    capabilities: tuple[str, ...] = ()
    requires: tuple[str, ...] = ()
    scope: tuple[str, ...] = ()

    @property
    def identity(self) -> str:
        return f"{self.package}#{self.name}"


@dataclass(frozen=True)
class Diagnostic:
    code: str
    message: str
    location: str = ""
    severity: str = "error"
    rule: str = ""
    fix: str = ""


@dataclass(frozen=True)
class CheckResult:
    check: str
    status: str
    location: str = ""
    reason: str = ""
    necessity: str = "required"
    execution: str = "executed"
    diagnostics: tuple[Diagnostic, ...] = ()
    coverage: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if self.status not in STATUSES:
            raise ValueError(f"非法检查状态: {self.status!r}")
        if self.necessity not in NECESSITY:
            raise ValueError(f"非法必需性: {self.necessity!r}")
        if self.execution not in EXECUTION:
            raise ValueError(f"非法执行状态: {self.execution!r}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "check": self.check,
            "status": self.status,
            "location": self.location,
            "reason": self.reason,
            "necessity": self.necessity,
            "execution": self.execution,
            "diagnostics": [
                {"code": d.code, "message": d.message, "location": d.location,
                 "severity": d.severity, "rule": d.rule, "fix": d.fix}
                for d in self.diagnostics
            ],
            "coverage": dict(self.coverage),
        }


@dataclass(frozen=True)
class Coverage:
    expected: tuple[str, ...] = ()
    actual: tuple[str, ...] = ()
    excluded: tuple[str, ...] = ()
    unknown: tuple[str, ...] = ()
    gaps: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, list[str]]:
        return {
            "expected": list(self.expected),
            "actual": list(self.actual),
            "excluded": list(self.excluded),
            "unknown": list(self.unknown),
            "gaps": list(self.gaps),
        }


@dataclass(frozen=True)
class ValidationRequest:
    contract_version: str = PROTOCOL_VERSION
    request_id: str = ""
    scenario: str = "default"
    targets: tuple[str, ...] = ()
    scope: tuple[str, ...] = ()
    context: Mapping[str, Any] = field(default_factory=dict)
    capabilities: tuple[str, ...] = ()
    required: tuple[str, ...] = ()


def aggregate_exit_code(results: Sequence[Mapping[str, Any]]) -> int:
    """Exit code semantics: FAIL=1 takes priority; incomplete=2; pass=0."""
    statuses = [str(item.get("status", "")) for item in results]
    if "FAIL" in statuses or "fail" in statuses:
        return 1
    if any(status in {"UNVERIFIED", "NOT_RUN", "INCOMPLETE", "incomplete"} for status in statuses):
        return 2
    return 0


__all__ = [
    "CheckerRegistration",
    "CheckResult",
    "Coverage",
    "DOMAIN_MARKERS",
    "Diagnostic",
    "EXECUTION",
    "NECESSITY",
    "PROTOCOL_VERSION",
    "SEVERITIES",
    "STATUSES",
    "ValidationRequest",
    "aggregate_exit_code",
]
