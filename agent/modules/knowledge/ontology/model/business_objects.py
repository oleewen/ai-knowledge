"""D07 业务对象的公共定义与局部语义。"""
import json
import re


BS_ID = re.compile(r"BS-[A-Za-z0-9_][A-Za-z0-9_-]*")


def validate(meta):
    owner = meta.get("main_definition_bs")
    if not isinstance(owner, str) or not BS_ID.fullmatch(owner):
        raise ValueError(f"{meta['id']} 需要唯一主定义 BS")

    for key in ("states", "attributes", "transitions", "local_extensions"):
        if key in meta and not isinstance(meta[key], str):
            raise ValueError(f"{key} 必须为 JSON 数组字符串")
    public = {key: index(json.loads(meta.get(key, "[]")), key)
              for key in ("attributes", "states")}
    transitions = index(json.loads(meta.get("transitions", "[]")), "transitions")
    for name, transition in transitions.items():
        for key in ("from", "to"):
            state = transition.get(key)
            if not isinstance(state, str) or state not in public["states"]:
                raise ValueError(f"转换 {name} 的 {key} 引用未知状态 {state}")
    if meta.get("overrides_public_identity"):
        raise ValueError("不得覆盖公共身份")
    if meta.get("independent_lifecycle") and meta.get("reused_external_ref"):
        raise ValueError("独立生命周期对象必须另建 BO")
    extensions = index(json.loads(meta.get("local_extensions", "[]")), "local_extensions", "bs")
    for bs, ext in extensions.items():
        if not BS_ID.fullmatch(bs) or bs == owner:
            raise ValueError(f"局部扩展必须指定其他 BS: {bs}")
        if set(ext) - {"bs", "attributes", "states"}:
            raise ValueError(f"{bs} 不得覆盖公共身份或生命周期")
        for key, entries in public.items():
            overlap = entries.keys() & index(ext.get(key, []), key).keys()
            if overlap:
                raise ValueError(f"{bs} 不得覆盖公共{key}: {sorted(overlap)}")


def index(rows, field, key="id"):
    if not isinstance(rows, list):
        raise ValueError(f"{field} 必须为数组")
    result = {}
    for row in rows:
        name = row.get(key) if isinstance(row, dict) else None
        if not isinstance(name, str) or not name.strip() or name != name.strip() or name in result:
            raise ValueError(f"{field} 需要唯一稳定标识 {key}: {name}")
        result[name] = row
    return result
