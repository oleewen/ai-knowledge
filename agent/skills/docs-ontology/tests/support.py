"""docs-ontology 测试共享工具：定位仓库根、脚本目录与轻量 JSON Schema 断言。"""
from __future__ import annotations

import json
import re
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SKILL_DIR = TESTS_DIR.parent
SCRIPTS_DIR = SKILL_DIR / "scripts"
REPO_ROOT = Path(__file__).resolve().parents[4]


def repo_root() -> Path:
    """返回 ai-knowledge 源仓库根。"""
    return REPO_ROOT


def _resolve_ref(root: dict, ref: str) -> dict:
    if not ref.startswith("#/"):
        raise AssertionError(f"unsupported test ref: {ref}")
    value = root
    for part in ref[2:].split("/"):
        value = value[part.replace("~1", "/").replace("~0", "~")]
    return value


def _is_type(value: object, expected: str) -> bool:
    return {
        "object": isinstance(value, dict),
        "array": isinstance(value, list),
        "string": isinstance(value, str),
        "integer": isinstance(value, int) and not isinstance(value, bool),
        "number": isinstance(value, (int, float)) and not isinstance(value, bool),
        "boolean": isinstance(value, bool),
        "null": value is None,
    }[expected]


def assert_json_schema(instance: object, schema: dict, root: dict) -> None:
    """Validate the JSON Schema subset used by checked-in contract fixtures."""
    if schema is True:
        return
    if schema is False:
        raise AssertionError("schema is false")
    if "$ref" in schema:
        assert_json_schema(instance, _resolve_ref(root, schema["$ref"]), root)
        return
    if "anyOf" in schema:
        errors = []
        for candidate in schema["anyOf"]:
            try:
                assert_json_schema(instance, candidate, root)
                break
            except AssertionError as exc:
                errors.append(str(exc))
        else:
            raise AssertionError("anyOf failed: " + "; ".join(errors))
    expected_type = schema.get("type")
    if expected_type and not _is_type(instance, expected_type):
        raise AssertionError(f"expected {expected_type}, got {type(instance).__name__}")
    if "const" in schema and instance != schema["const"]:
        raise AssertionError(f"expected const {schema['const']!r}, got {instance!r}")
    if "enum" in schema and instance not in schema["enum"]:
        raise AssertionError(f"{instance!r} not in enum")
    if isinstance(instance, str):
        if len(instance) < schema.get("minLength", 0):
            raise AssertionError("string shorter than minLength")
        if "pattern" in schema and not re.search(schema["pattern"], instance):
            raise AssertionError(f"{instance!r} does not match {schema['pattern']!r}")
    if isinstance(instance, list):
        if len(instance) < schema.get("minItems", 0):
            raise AssertionError("array shorter than minItems")
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            raise AssertionError("array longer than maxItems")
        if schema.get("uniqueItems") and len({json.dumps(x, sort_keys=True) for x in instance}) != len(instance):
            raise AssertionError("array items are not unique")
        for index, item in enumerate(instance[:len(schema.get("prefixItems", []))]):
            assert_json_schema(item, schema["prefixItems"][index], root)
        if "items" in schema:
            for item in instance[len(schema.get("prefixItems", [])):]:
                assert_json_schema(item, schema["items"], root)
    if isinstance(instance, dict):
        if len(instance) < schema.get("minProperties", 0):
            raise AssertionError("object has too few properties")
        for key in schema.get("required", []):
            if key not in instance:
                raise AssertionError(f"missing required property {key}")
        properties = schema.get("properties", {})
        additional = schema.get("additionalProperties", True)
        for key, value in instance.items():
            if key in properties:
                assert_json_schema(value, properties[key], root)
            elif additional is False:
                raise AssertionError(f"unexpected property {key}")
            elif isinstance(additional, dict):
                assert_json_schema(value, additional, root)
