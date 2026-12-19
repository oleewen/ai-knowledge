"""Read-only parser and exact snapshot verification for SDX handoffs."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit

from modules.knowledge.instance.document.markdown import parse_frontmatter
from modules.sdx.shared import ArtifactReference

SECTION = "### 3.1 需求规约摘要"
ALLOCATION_HEADER = ("应用", "规约文件", "规约描述")


@dataclass(frozen=True)
class Artifact:
    path: Path
    content: bytes
    fields: dict
    body: str

    @property
    def identity(self) -> str:
        return self.fields["id"]

    @property
    def version(self) -> str:
        return self.fields["version"]


def read_artifact(path: Path, kind: str) -> Artifact:
    """Read one explicit source and check its declared identity."""
    try:
        content = path.read_bytes()
        fields, body = parse_frontmatter(content.decode("utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"{path}: 无法读取 {kind} 来源: {exc}") from exc
    if (fields.get("id") != path.stem or not path.stem.startswith(f"{kind}-")
            or path.suffix != ".md"):
        raise ValueError(f"{path}: {kind} 身份应为 {path.stem}")
    if not isinstance(fields.get("version"), str) or not fields["version"].strip():
        raise ValueError(f"{path.stem}: 缺少版本")
    return Artifact(path.resolve(), content, fields, body)


def allocation_digest(
    asd: Artifact, *, require_functions: bool = False,
) -> tuple[str, frozenset[Path]]:
    """Hash ASD allocations independently of their FUNCTION pointers and bytes."""
    active = False
    table = False
    rows = []
    names = set()
    visible = re.sub(r"<!--.*?(?:-->|\Z)", "", asd.body, flags=re.S)
    fence = None
    for raw in visible.splitlines():
        line = raw.strip()
        opening = re.match(r"^(`{3,}|~{3,})", line)
        if fence:
            if re.fullmatch(rf"{fence[0]}{{{len(fence)},}}", line):
                fence = None
            continue
        if opening:
            fence = opening[1]
            continue
        if line == SECTION:
            active = True
            continue
        if active and line.startswith("#"):
            break
        if not active or not line.startswith("|") or not line.endswith("|"):
            continue
        cells = tuple(cell.strip() for cell in re.split(r"(?<!\\)\|", line)[1:-1])
        if cells == ALLOCATION_HEADER:
            table = True
            continue
        if not table or len(cells) != 3:
            continue
        owner, pointer, description = cells
        if re.fullmatch(r":?-{3,}:?", owner):
            continue
        if not owner or not description or "{" in owner or "{" in description:
            raise ValueError(f"{asd.identity}: ASD 分配缺少真实应用或规约描述")
        rows.append((owner.strip("`"), description))
        link = re.fullmatch(r"\[[^\]]*\]\(([^)]+)\)", pointer)
        reference = Path(link[1] if link else pointer.strip("`"))
        if not re.fullmatch(r"FUNCTION-[^/]+\.md", reference.name) or "{" in reference.name:
            if require_functions:
                raise ValueError(f"{asd.identity}: 分配 {owner} 缺少 FUNCTION")
            continue
        resolved = (asd.path.parent / reference).resolve()
        if resolved in names:
            raise ValueError(f"{asd.identity}: 重复分配 {reference}")
        names.add(resolved)
    if not rows:
        raise ValueError(f"{asd.identity}: 缺少 ASD 分配及 FUNCTION，单服务同样需要规约")
    encoded = json.dumps(sorted(rows), ensure_ascii=False, separators=(",", ":")).encode()
    return sha256(encoded).hexdigest(), frozenset(names)


def _verified(root: Path, entry: dict, kind: str) -> Artifact:
    if not isinstance(entry, dict) or not all(
        isinstance(entry.get(key), str) and entry[key].strip()
        for key in ("id", "version", "sha256", "path")
    ):
        raise ValueError(f"{kind} 基线须逐份提供 id、version、sha256 和 path")
    artifact = read_artifact(root / entry["path"], kind)
    reference = ArtifactReference(entry["id"], entry["version"], entry["sha256"])
    reference.verify(identity=artifact.identity, version=artifact.version, content=artifact.content)
    if artifact.fields.get("status") != "approved":
        raise ValueError(f"{artifact.identity}: 已确认来源须处于 approved 状态")
    return artifact


def _verified_list(root: Path, entries: list, kind: str) -> dict[str, Artifact]:
    if not isinstance(entries, list):
        raise ValueError(f"{kind} 基线须为列表")
    sources = {}
    for entry in entries:
        source = _verified(root, entry, kind)
        if source.identity in sources:
            raise ValueError(f"重复 {kind} 基线: {source.identity}")
        sources[source.identity] = source
    return sources


def _reference_id(value: str) -> str:
    if value.startswith(("http://", "https://")):
        value = unquote(urlsplit(value).path)
    return Path(value).name.removesuffix(".md")


def _require_parent(source: Artifact, expected: str) -> None:
    parent = source.fields.get("parent")
    if not isinstance(parent, str) or _reference_id(parent) != expected:
        raise ValueError(f"{source.identity}: parent 应为 {expected}，实际 {parent!r}")


def _design_functions(design: Artifact, phase: str, functions: dict[str, Artifact]) -> set[str]:
    parent = design.fields.get("parent")
    extra = design.fields.get("function_refs", [])
    if (design.identity != f"DSD-{phase}" or not isinstance(parent, str)
            or not isinstance(extra, list) or not all(isinstance(item, str) for item in extra)):
        raise ValueError(f"{design.identity}: 须声明同链 FUNCTION 父规约及合法补充引用")
    identities = {_reference_id(item) for item in [parent, *extra]}
    if identities - functions.keys():
        raise ValueError(f"{design.identity}: 未核验 FUNCTION: {sorted(identities - functions.keys())}")
    return identities


def verify_handoff(stage: str, target: Path, baseline_path: Path) -> list[str]:
    """Validate explicit references and return DSD coverage gaps for TDD."""
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    if not isinstance(baseline, dict) or baseline.get("schema_version") != 1:
        raise ValueError("交接基线须为 schema_version: 1 的对象")
    root = baseline_path.resolve().parent
    target_doc = read_artifact(target, stage)
    asd = _verified(root, baseline.get("asd"), "ASD")
    allocation, required = allocation_digest(asd, require_functions=True)
    if allocation != baseline.get("allocation_sha256"):
        raise ValueError(f"{asd.identity}: ASD 分配摘要不一致")
    functions = _verified_list(root, baseline.get("functions"), "FUNCTION")
    available = {item.path for item in functions.values()}
    if available != required:
        raise ValueError(f"{asd.identity}: FUNCTION 分配不一致，缺少 {sorted(map(str, required - available))}，多出 {sorted(map(str, available - required))}")
    phase = asd.identity.removeprefix("ASD-")
    _require_parent(asd, f"PRD-{phase}")
    for source in functions.values():
        if not source.identity.startswith(f"FUNCTION-{phase}-"):
            raise ValueError(f"{source.identity}: 规约不属于 {asd.identity}")
        _require_parent(source, asd.identity)

    if stage == "ASD" and target_doc != asd:
        raise ValueError(f"{target_doc.identity}: 待交接文件与 ASD 快照不一致")
    if stage == "FUNCTION" and functions.get(target_doc.identity) != target_doc:
        raise ValueError(f"{target_doc.identity}: 待交接文件与 FUNCTION 快照不一致")
    if stage == "DSD":
        _design_functions(target_doc, phase, functions)
    if stage != "TDD":
        return []
    if target_doc.identity != f"TDD-{phase}":
        raise ValueError(f"{target_doc.identity}: 测试设计与 {asd.identity} 不同链")
    prd = _verified(root, baseline.get("prd"), "PRD")
    _require_parent(target_doc, f"PRD-{phase}")
    if prd.identity != f"PRD-{phase}":
        raise ValueError(f"{prd.identity}: PRD 与 {asd.identity} 不同链")
    designs = _verified_list(root, baseline.get("designs", []), "DSD")
    covered = set()
    for design in designs.values():
        covered.update(_design_functions(design, phase, functions))
    return sorted(functions.keys() - covered)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("ASD", "FUNCTION", "DSD", "TDD"))
    parser.add_argument("--file", required=True, type=Path)
    parser.add_argument("--baseline", required=True, type=Path)
    args = parser.parse_args()
    try:
        gaps = verify_handoff(args.stage, args.file, args.baseline)
    except (OSError, ValueError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    if args.stage == "TDD":
        print(json.dumps({"design_gaps": gaps, "execution": "not-run"}, ensure_ascii=False))
    else:
        print(f"[OK] {args.file.stem}: 交接基线核验通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
