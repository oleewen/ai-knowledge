"""模型读取、领域扩展校验、派生产物。三步分开，校验不写文件。"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

_LOADER = Path(__file__).resolve().parents[2] / "model" / "src" / "loader.py"


def _loader():
    name = "ontology_model_loader"
    cached = sys.modules.get(name)
    if cached is not None:
        return cached
    spec = importlib.util.spec_from_file_location(name, _LOADER)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"model loader missing: {_LOADER}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def read_model(path, expected_sha256) -> dict:
    """按原始字节核对模型。失配抛 ModelIntegrityError，不改文件。"""
    return _loader().load_model(path, expected_sha256)


def domain_digest(domain_path) -> str:
    """读取领域扩展声明的模型摘要。只读。"""
    path = Path(domain_path)
    try:
        data = json.loads(path.read_bytes())
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read domain schema {path}: {exc}") from exc
    extends = data.get("extends") if isinstance(data, dict) else None
    digest = extends.get("sha256") if isinstance(extends, dict) else None
    if not isinstance(digest, str):
        return ""
    return digest


def check_domain_model(model_path, domain_path) -> dict:
    """单库门禁：领域扩展摘要必须等于模型原始字节。"""
    return read_model(model_path, domain_digest(domain_path))


def derive_artifacts(schema_path, out_dir):
    """只把派生产物写到 out_dir。"""
    from modules.knowledge.ontology.engine.schema import generate_artifacts

    out = Path(out_dir).expanduser().resolve()
    result = generate_artifacts(Path(schema_path), out)
    for path in result.files.values():
        resolved = Path(path).resolve()
        if resolved != out and out not in resolved.parents:
            raise RuntimeError(f"derive wrote outside output: {resolved}")
    return result
