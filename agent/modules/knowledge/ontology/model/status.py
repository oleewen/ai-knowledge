"""docs-ontology 状态契约。

校验六态与查询五态的单一事实源，含聚合规则与退出码映射。零图查询依赖。
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable, Tuple


class ValidationStatus(str, Enum):
    """校验状态（spec §8.1）。"""

    PASS = "PASS"
    FAIL = "FAIL"
    UNVERIFIED = "UNVERIFIED"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    LAYER_CROSS = "LAYER_CROSS"
    NOT_RUN = "NOT_RUN"


class QueryStatus(str, Enum):
    """查询状态（spec §8.1），独立于校验状态。"""

    PASS = "PASS"
    NOT_FOUND = "NOT_FOUND"
    UNVERIFIED = "UNVERIFIED"
    AMBIGUOUS = "AMBIGUOUS"
    UNSUPPORTED = "UNSUPPORTED"


@dataclass(frozen=True)
class ValidationReport:
    """一次校验的聚合结果。``status`` 已按 ``aggregate_status`` 折叠。"""

    status: ValidationStatus
    messages: Tuple[str, ...] = ()

    @property
    def exit_code(self) -> int:
        return exit_code(self.status)


# spec §8.2：0=PASS（允许 NOT_APPLICABLE/LAYER_CROSS），1=FAIL，
# 2=UNVERIFIED/NOT_RUN，3=用法/配置/环境错误。
_EXIT_CODES = {
    ValidationStatus.PASS: 0,
    ValidationStatus.NOT_APPLICABLE: 0,
    ValidationStatus.LAYER_CROSS: 0,
    ValidationStatus.FAIL: 1,
    ValidationStatus.UNVERIFIED: 2,
    ValidationStatus.NOT_RUN: 2,
}

# CLI 用法/配置/环境错误（非校验状态，不进 _EXIT_CODES）。
EXIT_USAGE = 3

_AGGREGATE_PRIORITY = (
    ValidationStatus.FAIL,
    ValidationStatus.UNVERIFIED,
    ValidationStatus.NOT_RUN,
)


def exit_code(status: ValidationStatus) -> int:
    """返回单个校验状态的退出码。"""
    return _EXIT_CODES[status]


_QUERY_EXIT_CODES = {
    QueryStatus.PASS: 0,
    QueryStatus.NOT_FOUND: 1,
    QueryStatus.UNVERIFIED: 2,
    QueryStatus.AMBIGUOUS: 3,
    QueryStatus.UNSUPPORTED: 3,
}


def query_exit_code(status: QueryStatus | str) -> int:
    """返回查询状态的退出码；未知状态按用法错误 fail-closed。"""
    try:
        value = status if isinstance(status, QueryStatus) else QueryStatus(str(status))
    except ValueError:
        return EXIT_USAGE
    return _QUERY_EXIT_CODES[value]


def aggregate_status(values: Iterable[ValidationStatus]) -> ValidationStatus:
    """把一组校验状态折叠为单个状态（失败关闭）。

    空集为 ``NOT_RUN``（零发现实体绝不作为通过证据）。优先级：``FAIL`` 支配一切；
    其次 ``UNVERIFIED``、``NOT_RUN``；否则有 ``PASS`` 即 ``PASS``；再否则
    ``LAYER_CROSS``；全部 ``NOT_APPLICABLE`` 才落 ``NOT_APPLICABLE``。
    """
    present = set(values)
    if not present:
        return ValidationStatus.NOT_RUN
    for status in _AGGREGATE_PRIORITY:
        if status in present:
            return status
    if ValidationStatus.PASS in present:
        return ValidationStatus.PASS
    if ValidationStatus.LAYER_CROSS in present:
        return ValidationStatus.LAYER_CROSS
    return ValidationStatus.NOT_APPLICABLE
