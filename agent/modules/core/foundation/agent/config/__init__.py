"""Read and conditionally edit existing UTF-8 .docsconfig files."""
from pathlib import Path
import re
from types import MappingProxyType
from typing import NamedTuple

from modules.core.foundation.common import filesystem as fs

KNOWN = frozenset("AGENT_ROOT AGENT_DIR REPO_DIR DOC_DIR KNOWLEDGE_TYPE CONFIG_VERSION".split())


class Document(NamedTuple):
    root: Path
    baseline: fs.Snapshot
    raw: bytes
    values: MappingProxyType
    unknown: tuple


class WritePlan(NamedTuple):
    document: Document
    content: bytes


def _parse(raw):
    values = {}
    for line in raw.decode("utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, sep, value = line.partition("=")
        if not sep or not re.fullmatch(r"[A-Za-z_]\w*", key) or "\0" in value:
            raise ValueError("FORMAT_UNSUPPORTED")
        if key in values:
            raise ValueError(f"DUPLICATE_KEY: {key}")
        values[key] = value
    if values.get("CONFIG_VERSION", "1") != "1":
        raise ValueError("CONFIG_VERSION_UNSUPPORTED")
    return values


def read(root, *, required=()):
    root = Path(root).resolve(strict=True)
    baseline, raw = fs.read_snapshot(root, ".docsconfig")
    values = _parse(raw)
    for key in required:
        if not values.get(key):
            raise ValueError(f"REQUIRED_FIELD_MISSING: {key}")
    return Document(root, baseline, raw, MappingProxyType(values), tuple(sorted(values.keys() - KNOWN)))


def plan(document, changes):
    """Patch existing fields only, preserving comments, line endings and order."""
    for key, value in changes.items():
        if key not in document.values:
            raise ValueError(f"UNKNOWN_FIELD: {key}")
        if not isinstance(value, str) or len((value + "x").splitlines()) != 1:
            raise ValueError(f"INVALID_VALUE: {key}")
    lines = []
    for line in document.raw.decode().splitlines(keepends=True):
        key = line.partition("=")[0]
        if key in changes:
            ending = line[len(line.rstrip("\r\n")):]
            line = key + "=" + changes[key] + ending
        lines.append(line)
    raw = "".join(lines).encode()
    _parse(raw)
    return WritePlan(document, raw)


def apply(change):
    doc = change.document
    _parse(change.content)
    try:
        return fs.replace(doc.root, ".docsconfig", doc.baseline, change.content)
    except fs.Conflict as exc:
        raise ValueError("BASELINE_MISMATCH") from exc
    except fs.Unverified as exc:
        raise RuntimeError("WRITE_UNVERIFIED") from exc
    except OSError as exc:
        raise RuntimeError("WRITE_NOT_COMMITTED") from exc
