"""Frozen docs-okf compatibility wrapper for shared ``trust-v2``.

The formula has one implementation in
``agent/scripts/tools/knowledge_validation/trust_v2.py``. This module keeps the
legacy import path and public symbols stable while docs-okf remains a reference
engine during the shadow-comparison window.
"""

from __future__ import annotations

from pathlib import Path
import sys

REQUIRED_FORMULA = "ai-knowledge/trust-v2"

_TOOLS_DIR = Path(__file__).resolve().parents[4] / "scripts/tools"
if str(_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOLS_DIR))

try:
    from knowledge_validation.trust_v2 import (  # noqa: E402,F401
        AGGREGATE_PRIORITY,
        FORMULA,
        FRESHNESS_WEIGHT,
        MEDIUM_SCORE_CAP,
        STATUSES,
        TrustScore,
        WEIGHTS,
        _AGGREGATE_PRIORITY,
        _FRESHNESS_WEIGHT,
        _MEDIUM_SCORE_CAP,
        _STATUSES,
        _WEIGHTS,
        _clamp,
        _freshness,
        _label_for,
        _parse_timestamp,
        _percentage,
        _resolve_now,
        _round_half_up,
        _status_factor,
        aggregate_status,
        score_entity,
    )
except ImportError as exc:  # pragma: no cover - installed-tree combination
    raise ImportError(
        "docs-okf 依赖共享工具树 agent/scripts/tools/knowledge_validation/trust_v2.py "
        f"（必需共享树版本：公式 {REQUIRED_FORMULA}，含 score_entity / TrustScore / aggregate_status）；"
        f"当前缺失或不可导入: {exc}. "
        "安装 docs-okf 时必须同步安装 agent/scripts/tools 共享树。"
    ) from exc

if FORMULA != REQUIRED_FORMULA:  # pragma: no cover - installed-tree combination
    raise ImportError(
        "docs-okf 依赖共享工具树 agent/scripts/tools/knowledge_validation/trust_v2.py "
        f"（必需共享树版本：公式 {REQUIRED_FORMULA}）；"
        f"当前共享树提供公式 {FORMULA!r}，版本不兼容。"
        "安装 docs-okf 时必须同步安装与本技能匹配的 agent/scripts/tools 共享树。"
    )


__all__ = ["TrustScore", "aggregate_status", "score_entity"]
