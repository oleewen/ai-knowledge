#!/usr/bin/env python3
"""Plan and atomically apply the one-time Profile v2 entity migration."""
from __future__ import annotations

import argparse
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
from typing import Optional

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT_GUESS = SCRIPT_DIR.parents[3]
sys.path.insert(0, str(REPO_ROOT_GUESS / "agent/scripts/tools"))
sys.path.insert(0, str(SCRIPT_DIR.parents[1] / "docs-okf/scripts"))

from knowledge_validation import frontmatter  # noqa: E402
from knowledge_validation import relations  # noqa: E402
from knowledge_validation.ontology_identity import (  # noqa: E402
    _perspective_and_layer,
    resolve_entity_identity,
)
from knowledge_validation.ontology_profile import (  # noqa: E402
    OntologyProfile,
    parse_ontology_profile,
    render_ontology_profile,
)
import generate_knowledge_index  # noqa: E402
import okf_lib  # noqa: E402

EXPECTED_ENTITY_COUNT = 32
LAYERS = ("company", "solution", "system", "application")
REQUIRED_RELATION_SECTIONS = {"关系", "跨视角"}
_RESERVED = set(okf_lib.OKF_RESERVED_NAMES) | {
    "README.md",
    "INDEX-GUIDE.md",
    "DESIGN.md",
    "AGENTS.md",
    "extraction_report.md",
    "perspective-meta.md",
}
_FIELD = re.compile(r"^\s*(?:[-*]\s+)?`?([a-z_]+)`?\s*:\s*(.*)$")
_HEADING = re.compile(r"^##\s+(.+?)\s*$")
_LINK_PART = re.compile(r"(!?\[)([^\]]*)(\]\([^)]*\))")


class MigrationPlanError(RuntimeError):
    """The in-memory migration plan is incomplete or unsafe."""


class MigrationError(RuntimeError):
    """A migration write failed; executable details include rollback status."""

    def __init__(self, message: str, *, failed_path: Optional[Path], completed: Sequence[Path], rollback_complete: bool):
        super().__init__(message)
        self.failed_path = failed_path
        self.completed = tuple(completed)
        self.rollback_complete = rollback_complete


@dataclass(frozen=True)
class ReferenceChange:
    path: Path
    line: int
    target: str
    before: str
    after: str


@dataclass(frozen=True)
class FileRewrite:
    path: Path
    original: bytes
    updated: bytes
    kinds: tuple[str, ...]


@dataclass(frozen=True)
class MigrationPlan:
    repo_root: Path
    layers: tuple[str, ...]
    entity_paths: tuple[Path, ...]
    navigation_paths: tuple[Path, ...]
    reference_changes: tuple[ReferenceChange, ...]
    rewrites: tuple[FileRewrite, ...]
    unresolved_identities: tuple[str, ...]
    validation_errors: tuple[str, ...]

    @property
    def entity_count(self) -> int:
        return len(self.entity_paths)

    @property
    def navigation_count(self) -> int:
        return len(self.navigation_paths)

    @property
    def reference_count(self) -> int:
        return len(self.reference_changes)


@dataclass(frozen=True)
class MigrationResult:
    write: bool
    entity_count: int
    navigation_count: int
    reference_count: int
    written_paths: tuple[Path, ...]


@dataclass
class _EntityRecord:
    path: Path
    layer: str
    text: str
    body: str
    profile: OntologyProfile
    relation_targets: Mapping[str, tuple[str, ...]]
    concrete_hierarchy: str
    full_id: str = ""
    expected_profile: Optional[OntologyProfile] = None
    host_full_id: Optional[str] = None
    host_local_id: Optional[str] = None


def _contains(root: Path, path: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _validate_layers(layers: Sequence[str]) -> tuple[str, ...]:
    normalized = tuple(dict.fromkeys(layers))
    if not normalized:
        raise ValueError("至少选择一个知识层")
    unknown = [layer for layer in normalized if layer not in LAYERS]
    if unknown:
        raise ValueError(f"未知知识层: {', '.join(unknown)}")
    return normalized


def _is_entity_path(path: Path, knowledge_root: Path) -> bool:
    if path.suffix != ".md" or path.name in _RESERVED or path.name.startswith("."):
        return False
    relative = path.relative_to(knowledge_root)
    if any(part in {"chapters", "overview"} or part.startswith(".") for part in relative.parts[:-1]):
        return False
    return True


def _parse_relation_targets(body: str) -> dict[str, tuple[str, ...]]:
    targets: dict[str, list[str]] = defaultdict(list)
    section = None
    verb = None
    for line in body.splitlines():
        heading = _HEADING.match(line)
        if heading:
            section = heading.group(1)
            verb = None
            continue
        if section not in REQUIRED_RELATION_SECTIONS:
            continue
        field = _FIELD.match(line)
        if field:
            verb, value = field.groups()
        elif verb and re.match(r"^\s+[-*]\s+", line):
            value = line
        else:
            if line.strip():
                verb = None
            continue
        value = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", value)
        for target in dict.fromkeys(relations.ID.findall(value)):
            targets[verb].append(target)
    return {verb: tuple(dict.fromkeys(values)) for verb, values in targets.items()}


def _host_target(record: _EntityRecord) -> Optional[str]:
    for verb in ("parent", "implements_to"):
        values = record.relation_targets.get(verb, ())
        if len(values) > 1:
            return None
        if values:
            return values[0].rsplit("/", 1)[-1]
    return None


def _concrete_hierarchy(profile: OntologyProfile) -> str:
    if profile.hierarchy != "BSD":
        return profile.hierarchy
    if profile.level not in (1, 2, 3):
        raise ValueError("BSD 旧 Profile 必须声明 level: 1 / 2 / 3")
    return f"BSD-L{profile.level}"


def _read_records(repo_root: Path, layers: Sequence[str], errors: list[str]) -> list[_EntityRecord]:
    records: list[_EntityRecord] = []
    for layer in layers:
        knowledge_root = repo_root / layer / "knowledge"
        if knowledge_root.is_symlink() or not knowledge_root.is_dir():
            errors.append(f"{layer}: 缺少普通 knowledge 目录")
            continue
        for path in sorted(knowledge_root.rglob("*.md")):
            if path.is_symlink() or not _is_entity_path(path, knowledge_root):
                continue
            raw = path.read_bytes()
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError as exc:
                errors.append(f"{path.relative_to(repo_root)}: UTF-8 解码失败: {exc}")
                continue
            match = frontmatter.FRONTMATTER_RE.match(text)
            if not match:
                continue
            try:
                metadata = frontmatter.parse(match.group(1))
            except ValueError as exc:
                errors.append(f"{path.relative_to(repo_root)}: frontmatter 解析失败: {exc}")
                continue
            if "ontology" in metadata:
                continue
            if not {"id", "hierarchy"}.issubset(metadata):
                continue
            try:
                profile = parse_ontology_profile(metadata, allow_legacy=True)
                concrete = _concrete_hierarchy(profile)
            except (ValueError, RuntimeError) as exc:
                errors.append(f"{path.relative_to(repo_root)}: Profile 迁移映射失败: {exc}")
                continue
            if profile.legacy_id is None:
                errors.append(f"{path.relative_to(repo_root)}: 非旧九字段 Profile")
                continue
            if profile.layer_scope != layer:
                errors.append(
                    f"{path.relative_to(repo_root)}: layer_scope={profile.layer_scope} 与目录层 {layer} 不一致"
                )
                continue
            body = text[match.end():]
            records.append(_EntityRecord(
                path=path,
                layer=layer,
                text=text,
                body=body,
                profile=profile,
                relation_targets=_parse_relation_targets(body),
                concrete_hierarchy=concrete,
            ))
    return records


def _identify_records(
    records: Sequence[_EntityRecord],
    repo_root: Path,
    errors: list[str],
    unresolved: list[str],
) -> None:
    by_local: dict[str, list[_EntityRecord]] = defaultdict(list)
    for record in records:
        by_local[record.profile.local_id].append(record)
    for local_id, rows in by_local.items():
        if len(rows) > 1:
            unresolved.append(f"{local_id}: 旧局部身份重复 {len(rows)} 次")

    for record in records:
        if record.concrete_hierarchy not in ("MS", "API"):
            record.full_id = record.profile.local_id

    for record in records:
        if record.concrete_hierarchy != "MS":
            continue
        owner = _host_target(record)
        candidates = by_local.get(owner or "", [])
        if len(candidates) != 1 or candidates[0].concrete_hierarchy != "APP":
            unresolved.append(f"{record.profile.local_id}: MS 的 implements_to APP 宿主未唯一核实")
            continue
        record.host_full_id = candidates[0].full_id
        record.host_local_id = candidates[0].profile.local_id
        record.full_id = f"{record.host_full_id}/{record.profile.local_id}"

    for record in records:
        if record.concrete_hierarchy != "API":
            continue
        owner = _host_target(record)
        candidates = by_local.get(owner or "", [])
        if len(candidates) != 1 or candidates[0].concrete_hierarchy != "MS":
            unresolved.append(f"{record.profile.local_id}: API 的 implements_to MS 宿主未唯一核实")
            continue
        if not candidates[0].full_id:
            unresolved.append(f"{record.profile.local_id}: API 宿主 MS full_id 未解析")
            continue
        record.host_full_id = candidates[0].full_id
        record.host_local_id = candidates[0].profile.local_id
        record.full_id = f"{record.host_full_id}/{record.profile.local_id}"

    for record in records:
        if not record.full_id:
            continue
        tags = [
            record.concrete_hierarchy if tag == record.profile.hierarchy else tag
            for tag in record.profile.tags
        ]
        try:
            record.expected_profile = parse_ontology_profile({"ontology": {
                "schema_version": 1,
                "full_id": record.full_id,
                "type": record.profile.type,
                "title": record.profile.title,
                "description": record.profile.description,
                "tags": tags,
                "timestamp": record.profile.timestamp,
                "hierarchy": record.concrete_hierarchy,
            }})
        except (ValueError, RuntimeError) as exc:
            errors.append(f"{record.path.relative_to(repo_root)}: 目标 Profile 校验失败: {exc}")


def _relative_to_repo(record: _EntityRecord, repo_root: Path) -> str:
    return record.path.relative_to(repo_root).as_posix()


def _verified_legacy_api_path(record: _EntityRecord, profile: OntologyProfile) -> Optional[Path]:
    """Authorize the old API path only from the already verified MS host."""
    if record.concrete_hierarchy != "API" or not record.host_full_id or not record.host_local_id:
        return None
    expected_full_id = f"{record.host_full_id}/{profile.local_id}"
    if profile.full_id != expected_full_id:
        return None
    return Path(f"knowledge/application/{record.host_local_id}/{profile.local_id}.md")


def _validate_layout(record: _EntityRecord, profile: OntologyProfile, repo_root: Path, errors: list[str]) -> None:
    relative = Path(_relative_to_repo(record, repo_root))
    identity = resolve_entity_identity(profile, record.layer, relative)
    if identity.status == "PASS":
        return
    expected_legacy = _verified_legacy_api_path(record, profile)
    actual = Path(*relative.parts[1:]) if relative.parts[:1] == (record.layer,) else relative
    if expected_legacy is not None and actual == expected_legacy:
        return
    errors.append(f"{relative}: 规范路径校验失败: {identity.evidence}")


def _replace_tokens(value: str, mapping: Mapping[str, str]) -> str:
    for local_id, full_id in sorted(mapping.items(), key=lambda item: len(item[0]), reverse=True):
        pattern = rf"(?<![A-Za-z0-9_/-]){re.escape(local_id)}(?![A-Za-z0-9_/-])"
        value = re.sub(pattern, full_id, value)
    return value


def _rewrite_relation_line(line: str, mapping: Mapping[str, str]) -> str:
    parts = _LINK_PART.split(line)
    output: list[str] = []
    for index, part in enumerate(parts):
        if index % 4 == 2:
            output.append(_replace_tokens(part, mapping))
        elif index % 4 == 0:
            output.append(_replace_tokens(part, mapping))
        else:
            output.append(part)
    return "".join(output)


def _rewrite_references(
    path: Path,
    text: str,
    mapping: Mapping[str, str],
) -> tuple[str, list[ReferenceChange]]:
    if not mapping:
        return text, []
    changes: list[ReferenceChange] = []
    section = None
    output: list[str] = []
    for line_number, line in enumerate(text.splitlines(keepends=True), 1):
        content = line.rstrip("\r\n")
        ending = line[len(content):]
        heading = _HEADING.match(content)
        if heading:
            section = heading.group(1)
            output.append(line)
            continue
        if section not in REQUIRED_RELATION_SECTIONS:
            output.append(line)
            continue
        updated = _rewrite_relation_line(content, mapping)
        if updated == content:
            output.append(line)
            continue
        changed_targets = [
            full_id for local_id, full_id in mapping.items()
            if re.search(rf"(?<![A-Za-z0-9_/-]){re.escape(local_id)}(?![A-Za-z0-9_/-])", content)
        ]
        changes.append(ReferenceChange(
            path=path,
            line=line_number,
            target=", ".join(changed_targets),
            before=content,
            after=updated,
        ))
        output.append(updated + ending)
    return "".join(output), changes


def _set_updated(updates: dict[Path, dict[str, object]], path: Path, original: bytes, text: str, kind: str) -> None:
    row = updates.setdefault(path, {"original": original, "text": None, "kinds": []})
    row["text"] = text
    kinds = row["kinds"]
    assert isinstance(kinds, list)
    if kind not in kinds:
        kinds.append(kind)


def build_migration_plan(repo_root: Path, layers: Sequence[str]) -> MigrationPlan:
    """Build the complete in-memory migration plan without touching the filesystem."""
    repo_root = repo_root.resolve()
    selected_layers = _validate_layers(layers)
    errors: list[str] = []
    unresolved: list[str] = []
    records = _read_records(repo_root, selected_layers, errors)
    if len(records) != EXPECTED_ENTITY_COUNT:
        errors.append(f"旧九字段实体数量应为 {EXPECTED_ENTITY_COUNT}，实际 {len(records)}")
    _identify_records(records, repo_root, errors, unresolved)

    updates: dict[Path, dict[str, object]] = {}
    entity_paths: list[Path] = []
    full_id_by_local: dict[str, set[str]] = defaultdict(set)
    navigation_rows: dict[str, list[dict[str, str]]] = defaultdict(list)

    for record in records:
        if record.expected_profile is None:
            continue
        entity_paths.append(record.path)
        full_id_by_local[record.profile.local_id].add(record.full_id)
        match = frontmatter.FRONTMATTER_RE.match(record.text)
        assert match is not None
        rendered = render_ontology_profile(record.expected_profile)
        if "\r\n" in record.text:
            rendered = rendered.replace("\n", "\r\n")
        migrated_text = rendered + record.text[match.end():]
        original = record.path.read_bytes()
        _set_updated(updates, record.path, original, migrated_text, "entity")
        _validate_layout(record, record.expected_profile, repo_root, errors)
        navigation_rows[record.layer].append({
            "full_id": record.full_id,
            "title": record.expected_profile.title,
            "path": record.path.relative_to(repo_root / record.layer).as_posix(),
        })

    local_to_full = {
        local_id: next(iter(full_ids))
        for local_id, full_ids in full_id_by_local.items()
        if len(full_ids) == 1 and next(iter(full_ids)) != local_id
    }
    for local_id, full_ids in full_id_by_local.items():
        if len(full_ids) > 1:
            unresolved.append(f"{local_id}: 迁移后出现多个 full_id")

    reference_changes: list[ReferenceChange] = []
    for record in records:
        row = updates.get(record.path)
        text = str(row["text"]) if row is not None else record.text
        rewritten, changes = _rewrite_references(record.path, text, local_to_full)
        reference_changes.extend(changes)
        if changes:
            _set_updated(updates, record.path, record.path.read_bytes(), rewritten, "reference")

    navigation_paths: list[Path] = []
    for layer in selected_layers:
        guide = repo_root / layer / "INDEX-GUIDE.md"
        if guide.is_symlink() or not guide.is_file():
            errors.append(f"{layer}: 缺少普通 INDEX-GUIDE.md")
            continue
        original = guide.read_bytes()
        existing = original.decode("utf-8")
        block = generate_knowledge_index.render_entity_index_block(
            repo_root / layer,
            layer,
            entities=navigation_rows[layer],
        )
        try:
            patched = generate_knowledge_index.patch_index_guide(existing, block)
        except ValueError as exc:
            errors.append(f"{layer}/INDEX-GUIDE.md: {exc}")
            continue
        if patched != existing:
            navigation_paths.append(guide)
            _set_updated(updates, guide, original, patched, "navigation")

    rewrites = tuple(
        FileRewrite(
            path=path,
            original=bytes(row["original"]),
            updated=str(row["text"]).encode("utf-8"),
            kinds=tuple(row["kinds"]),
        )
        for path, row in sorted(updates.items(), key=lambda item: item[0].as_posix())
        if bytes(row["original"]) != str(row["text"]).encode("utf-8")
    )
    return MigrationPlan(
        repo_root=repo_root,
        layers=selected_layers,
        entity_paths=tuple(sorted(entity_paths, key=Path.as_posix)),
        navigation_paths=tuple(sorted(navigation_paths, key=Path.as_posix)),
        reference_changes=tuple(sorted(reference_changes, key=lambda item: (item.path.as_posix(), item.line))),
        rewrites=rewrites,
        unresolved_identities=tuple(dict.fromkeys(unresolved)),
        validation_errors=tuple(dict.fromkeys(errors)),
    )


def _assert_plan_ready(plan: MigrationPlan) -> None:
    problems = list(plan.validation_errors)
    if plan.unresolved_identities:
        problems.extend(f"unresolved: {item}" for item in plan.unresolved_identities)
    if plan.entity_count != EXPECTED_ENTITY_COUNT:
        problems.append(f"实体数 {plan.entity_count} != {EXPECTED_ENTITY_COUNT}")
    if plan.navigation_count != len(plan.layers):
        problems.append(f"导航重写数 {plan.navigation_count} != {len(plan.layers)}")
    if problems:
        raise MigrationPlanError("；".join(problems))


def _stage(path: Path, data: bytes, *, label: str) -> Path:
    descriptor, temporary = tempfile.mkstemp(
        prefix=f".{path.name}.{label}.",
        suffix=".tmp",
        dir=path.parent,
    )
    temporary_path = Path(temporary)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary_path, stat.S_IMODE(path.stat().st_mode))
        return temporary_path
    except BaseException:
        try:
            temporary_path.unlink()
        except OSError:
            pass
        raise


def _fsync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def apply_migration(plan: MigrationPlan, *, write: bool = False) -> MigrationResult:
    """Apply a ready plan; dry-run performs no writes or temporary-file creation."""
    _assert_plan_ready(plan)
    if not write:
        return MigrationResult(
            write=False,
            entity_count=plan.entity_count,
            navigation_count=plan.navigation_count,
            reference_count=plan.reference_count,
            written_paths=(),
        )

    root = plan.repo_root.resolve()
    for rewrite in plan.rewrites:
        path = rewrite.path.resolve()
        if not _contains(root, path) or path == root:
            raise MigrationPlanError(f"目标越出仓库: {rewrite.path}")
        if rewrite.path.is_symlink():
            raise MigrationPlanError(f"拒绝改写符号链接: {rewrite.path}")
        try:
            current = rewrite.path.read_bytes()
        except OSError as exc:
            raise MigrationPlanError(f"无法读取目标 {rewrite.path}: {exc}") from exc
        if current != rewrite.original:
            raise MigrationPlanError(f"计划后来源变化，请重新 dry-run: {rewrite.path}")

    staged: dict[Path, tuple[Path, Path]] = {}
    completed: list[Path] = []
    try:
        for rewrite in plan.rewrites:
            desired = _stage(rewrite.path, rewrite.updated, label="stage")
            try:
                backup = _stage(rewrite.path, rewrite.original, label="rollback")
            except BaseException:
                try:
                    desired.unlink()
                except OSError:
                    pass
                raise
            staged[rewrite.path] = (desired, backup)
        for rewrite in plan.rewrites:
            desired, _backup = staged[rewrite.path]
            os.replace(desired, rewrite.path)
            completed.append(rewrite.path)
        for directory in sorted({path.parent for path in completed}, key=Path.as_posix):
            _fsync_directory(directory)
    except BaseException as exc:
        rollback_errors: list[BaseException] = []
        for path in reversed(completed):
            _desired, backup = staged[path]
            try:
                os.replace(backup, path)
                _fsync_directory(path.parent)
            except BaseException as rollback_exc:  # pragma: no cover - catastrophic filesystem failure
                rollback_errors.append(rollback_exc)
        for desired, backup in staged.values():
            for temporary in (desired, backup):
                try:
                    temporary.unlink()
                except OSError:
                    pass
        failed_path = completed[-1] if completed else None
        detail = f"{exc}"
        if rollback_errors:
            detail += f"; rollback failed: {rollback_errors[0]}"
        raise MigrationError(
            detail,
            failed_path=failed_path,
            completed=completed,
            rollback_complete=not rollback_errors,
        ) from exc
    else:
        for _desired, backup in staged.values():
            try:
                backup.unlink()
            except OSError:
                pass

    return MigrationResult(
        write=True,
        entity_count=plan.entity_count,
        navigation_count=plan.navigation_count,
        reference_count=plan.reference_count,
        written_paths=tuple(rewrite.path for rewrite in plan.rewrites),
    )


def _payload(plan: MigrationPlan, result: MigrationResult) -> dict[str, object]:
    return {
        "status": "ok",
        "write": result.write,
        "entity_rewrites": result.entity_count,
        "reference_rewrites": result.reference_count,
        "navigation_rewrites": result.navigation_count,
        "unresolved_identities": list(plan.unresolved_identities),
        "references": [
            {
                "path": change.path.relative_to(plan.repo_root).as_posix(),
                "line": change.line,
                "target": change.target,
                "before": change.before,
                "after": change.after,
            }
            for change in plan.reference_changes
        ],
        "files": [
            {
                "path": rewrite.path.relative_to(plan.repo_root).as_posix(),
                "kinds": list(rewrite.kinds),
            }
            for rewrite in plan.rewrites
        ],
        "written": [
            path.relative_to(plan.repo_root).as_posix()
            for path in result.written_paths
        ],
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--layers", required=True, help="逗号分隔的知识层")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--write", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        plan = build_migration_plan(
            args.repo_root,
            tuple(part.strip() for part in args.layers.split(",") if part.strip()),
        )
        result = apply_migration(plan, write=bool(args.write))
        payload = _payload(plan, result)
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(
                f"{'write' if args.write else 'dry-run'}: "
                f"entities={result.entity_count} references={result.reference_count} "
                f"navigation={result.navigation_count}"
            )
        return 0
    except (MigrationPlanError, MigrationError, OSError, UnicodeError, ValueError) as exc:
        payload = {"status": "error", "error": str(exc)}
        if isinstance(exc, MigrationError):
            payload["rollback_complete"] = exc.rollback_complete
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
