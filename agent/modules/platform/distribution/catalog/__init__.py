"""Catalog: trusted sources, candidate snapshots, artifact digests and trust.

Only metadata is read first; artifacts are fetched on demand and verified by
digest. Everything here is local and offline by construction: no provider in
this package performs network access, and an explicitly remote source is
refused in offline mode instead of silently reaching out.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

PACKAGE_KINDS = frozenset({"module", "skill"})
LOCAL_PROVIDERS = frozenset({"local", "archive"})
REMOTE_PROVIDERS = frozenset({"git", "release", "external"})


class CatalogError(ValueError):
    """A candidate, source or artifact could not be trusted or read."""


class SourceMissing(CatalogError):
    """A required source or candidate is absent; nothing may be activated."""


class TrustError(CatalogError):
    """Digest or signature verification failed; nothing may be activated."""


class OfflineViolation(CatalogError):
    """A remote provider was requested while offline."""


@dataclass(frozen=True)
class Source:
    name: str
    provider: str = "local"
    root: str = ""

    @property
    def remote(self) -> bool:
        return self.provider in REMOTE_PROVIDERS


@dataclass(frozen=True)
class Candidate:
    kind: str
    name: str
    version: str
    digest: str
    dependencies: Mapping[str, str] = field(default_factory=dict)
    source: str = "local"
    manifest: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "name": self.name,
            "version": self.version,
            "digest": self.digest,
            "dependencies": dict(self.dependencies),
            "source": self.source,
        }


def digest_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def load_manifests(root: str | Path) -> list[dict[str, Any]]:
    """Read every manifest under ``root`` with its raw-byte digest (metadata only)."""
    root = Path(root)
    items: list[dict[str, Any]] = []
    for path in sorted(root.rglob("manifest.yaml")):
        if not path.is_file():
            continue
        raw = path.read_bytes()
        data = _parse_manifest(raw)
        item = dict(data)
        item["digest"] = digest_bytes(raw)
        item["manifest"] = str(path)
        items.append(item)
    return items


def _parse_manifest(raw: bytes) -> Mapping[str, Any]:
    try:
        import yaml
    except ImportError as exc:  # pragma: no cover - packaging dependency
        raise CatalogError("缺少 YAML 解析能力") from exc
    data = yaml.safe_load(raw.decode("utf-8")) or {}
    if not isinstance(data, Mapping):
        raise CatalogError("清单根必须为对象")
    return data


def snapshot(root: str | Path, *, source: str = "local") -> list[Candidate]:
    """Build a candidate snapshot; duplicate identities are rejected at load."""
    items = load_manifests(root)
    candidates: list[Candidate] = []
    seen: set[tuple[str, str]] = set()
    for item in items:
        kind = str(item.get("kind") or "").strip()
        if kind not in PACKAGE_KINDS:
            raise CatalogError(f"非法种类: {kind}")
        name = str(item.get("name") or "")
        version = str(item.get("version") or "")
        if not name or not version:
            raise CatalogError("清单缺少 name 或 version")
        identity = (name, version)
        if identity in seen:
            raise CatalogError(f"重复身份: {name} {version}")
        seen.add(identity)
        dependencies = item.get("dependencies") or {}
        candidates.append(Candidate(
            kind=kind,
            name=name,
            version=version,
            digest=str(item.get("digest") or ""),
            dependencies={str(k): str(v) for k, v in dict(dependencies).items()},
            source=source,
            manifest=str(item.get("manifest") or ""),
        ))
    return candidates


def require_source(sources: Sequence[Source], name: str) -> Source:
    """Return a declared source or fail closed (missing source never activates)."""
    for item in sources:
        if item.name == name:
            return item
    raise SourceMissing(f"缺少来源: {name}")


def require_offline_safe(sources: Iterable[Source], *, offline: bool) -> None:
    """Refuse remote providers while offline instead of reaching out."""
    if not offline:
        return
    for item in sources:
        if item.remote:
            raise OfflineViolation(f"离线模式禁止访问远端来源: {item.name} ({item.provider})")


def verify_artifact(raw: bytes, expected_digest: str) -> str:
    """Verify exact bytes against the expected digest; mismatch never activates."""
    actual = digest_bytes(raw)
    expected = str(expected_digest or "").strip().lower()
    if not expected:
        raise TrustError("缺少可信摘要，拒绝激活")
    if actual != expected:
        raise TrustError(f"制品摘要失配: 期望 {expected}，实际 {actual}")
    return actual


def verify_signature(raw: bytes, signature: str | None, *, required: bool = False) -> bool:
    """Signature policy check.

    The policy digest is compared against the declared signature value; a
    mismatch (or a required-but-absent signature) never activates a candidate.
    """
    if signature is None or not str(signature).strip():
        if required:
            raise TrustError("策略要求签名，但候选缺少签名")
        return False
    declared = str(signature).strip().lower()
    actual = digest_bytes(raw)
    if declared != actual:
        raise TrustError(f"签名失配: 声明 {declared}，实际 {actual}")
    return True


def coverage_gaps(available: Sequence[Candidate], required: Iterable[tuple[str, str]]) -> list[str]:
    """Report candidates that the snapshot cannot satisfy."""
    have = {(item.name, item.version) for item in available}
    return [f"{name} {version}" for name, version in required if (name, version) not in have]


__all__ = [
    "Candidate",
    "CatalogError",
    "LOCAL_PROVIDERS",
    "OfflineViolation",
    "PACKAGE_KINDS",
    "REMOTE_PROVIDERS",
    "Source",
    "SourceMissing",
    "TrustError",
    "coverage_gaps",
    "digest_bytes",
    "load_manifests",
    "require_offline_safe",
    "require_source",
    "snapshot",
    "verify_artifact",
    "verify_signature",
]
