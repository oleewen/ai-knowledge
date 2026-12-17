"""限定身份。宿主链来自模型 identity.scoped_hosts，不依赖图引擎。"""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

# 与 modules/knowledge/ontology/model/schemas/schema.json 当前原始字节一致。内容升级须显式更换此摘要。
_V2_SHA256 = "de0e60f2f548c38d960665aab9ca0fd4a87ddd2e4d17192415c7fa933f567ebe"
_SEGMENT_RE = re.compile(r"^[A-Z][A-Z0-9]*-[A-Za-z0-9_][A-Za-z0-9_-]*$")
_HOSTS: dict[str, str] | None = None


class IdentityError(ValueError):
    """限定类型缺少宿主，或宿主链无法唯一消歧。"""


def _load_model():
    loader_path = Path(__file__).resolve().parents[2] / "ontology" / "model" / "src" / "loader.py"
    spec = importlib.util.spec_from_file_location("ontology_model_loader_identity", loader_path)
    if spec is None or spec.loader is None:
        raise IdentityError(f"无法加载模型读取器 {loader_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.load_model


def _schema_path() -> Path:
    return (
        Path(__file__).resolve().parents[2]
        / "ontology"
        / "model"
        / "schemas"
        / "schema.json"
    )


def _scoped_hosts() -> dict[str, str]:
    global _HOSTS
    if _HOSTS is None:
        model = _load_model()(_schema_path(), _V2_SHA256)
        hosts = model.get("identity", {}).get("scoped_hosts")
        if not isinstance(hosts, dict) or not hosts:
            raise IdentityError("模型缺少 identity.scoped_hosts")
        _HOSTS = {str(key): str(value) for key, value in hosts.items()}
    return _HOSTS


def _host_chain(hierarchy: str, hosts: dict[str, str]) -> tuple[str, ...]:
    chain: list[str] = []
    current = hierarchy
    seen = {current}
    while current in hosts:
        current = str(hosts[current])
        if current in seen:
            raise IdentityError(f"identity.scoped_hosts 存在环: {hierarchy}")
        seen.add(current)
        chain.append(current)
    return tuple(reversed(chain))


def identity(entity, host) -> str:
    """返回限定身份。MS 的宿主是 APP，API 的宿主链是 APP/MS。

    同一局部名在不同 APP 下得到不同身份。宿主缺失或链不完整时拒绝。
    """
    if not isinstance(entity, str) or "/" in entity or not _SEGMENT_RE.fullmatch(entity):
        raise IdentityError("entity 必须为局部身份")
    hierarchy = entity.split("-", 1)[0]
    hosts = _scoped_hosts()
    if hierarchy not in hosts:
        raise IdentityError(f"{hierarchy} 不是按宿主限定的类型")
    required = _host_chain(hierarchy, hosts)
    if not isinstance(host, str) or not host:
        raise IdentityError(f"{hierarchy} 缺少宿主，不能消歧")
    parts = host.split("/")
    if len(parts) != len(required) or any(not part for part in parts):
        raise IdentityError(f"{hierarchy} 需要宿主链 {'/'.join(required)}")
    for part, prefix in zip(parts, required):
        if not _SEGMENT_RE.fullmatch(part) or part.split("-", 1)[0] != prefix:
            raise IdentityError(f"{hierarchy} 宿主段必须为 {prefix}")
    return f"{host}/{entity}"
