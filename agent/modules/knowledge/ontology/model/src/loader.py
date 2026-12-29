"""按原始字节核对本体模型。失配即拒绝，不改写文件，也不把 v1 升成 v2。"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

# 本模块根：.../ontology/model
MODEL_ROOT = Path(__file__).resolve().parents[1]
V2_SCHEMA_PATH = MODEL_ROOT / "schemas" / "schema.json"
V2_META_SCHEMA_PATH = MODEL_ROOT / "schemas" / "schema.schema.json"
V2_TEMPLATE_PATH = MODEL_ROOT / "templates" / "schema-template.json"


class ModelIntegrityError(ValueError):
    """原始字节摘要与调用方给出的期望不一致，或核对后无法解析。"""


def load_model(path, expected_sha256) -> dict:
    """读取 path 的原始字节，sha256 必须与 expected_sha256 完全一致。

    换行差异也算失配。核对通过后按这些字节解析对象并原样返回。
    不归一化换行，不改写文件，不自动迁移版本。
    """
    path = Path(path)
    if not isinstance(expected_sha256, str) or not expected_sha256:
        raise ModelIntegrityError("expected_sha256 must be a non-empty hex digest")
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ModelIntegrityError(f"cannot read model {path}: {exc}") from exc
    digest = hashlib.sha256(raw).hexdigest()
    if digest != expected_sha256:
        raise ModelIntegrityError(
            f"model digest mismatch for {path}: expected {expected_sha256}, got {digest}"
        )
    try:
        data = json.loads(raw)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ModelIntegrityError(f"cannot parse model {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ModelIntegrityError(f"model root must be an object: {path}")
    return data


def default_schema_data() -> dict:
    """每次从当前 Model 包读取独立的默认策略，不搜索业务仓。"""
    return json.loads(V2_SCHEMA_PATH.read_text(encoding="utf-8"))
