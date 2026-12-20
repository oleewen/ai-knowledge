"""Check title requirements after the caller classifies a Markdown document."""
from pathlib import Path
import re
import yaml

from modules.core.foundation.common.markdown import parse_markdown


class WritingError(ValueError):
    """Writing simplify, citation or review input is invalid."""


_PROTECT_MARKERS = ("必须", "不得", "禁止", "例外", "除非", "验收")
_NUMBERED_HEADING = re.compile(r"^(#{1,6})\s+(\d+(?:\.\d+)*)\b.*$")
_ENTITY_ID = re.compile(r"\b[A-Z]{2,}(?:-[A-Z0-9]+)+\b")
_MD_LINK = re.compile(r"\]\(([^)]+)\)")
_FENCE = re.compile(r"```.*?```", re.S)
_INLINE_CODE = re.compile(r"`([^`\n]+)`")
_NUMBER = re.compile(r"\d+(?:\.\d+)?")
_CJK_RUN = re.compile(r"[\u4e00-\u9fff]+")
_LATIN_TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9._/-]{1,}")
_CONTRACT_FIELD = re.compile(r"^(id|type)\s*:\s*(.+)$", re.I)
_FILLER = re.compile(r"^(套话)+[。.]?$")
_HEADING = re.compile(r"^#{1,6}\s+")


def _as_bytes(content) -> bytes:
    if isinstance(content, bytes):
        return content
    return str(content).encode("utf-8")


def _frontmatter_fields(text: str) -> list[str]:
    if not str(text).startswith("---"):
        return []
    lines = str(text).splitlines()
    if len(lines) < 3:
        return []
    fields = []
    for line in lines[1:]:
        if line.strip() == "---":
            break
        match = _CONTRACT_FIELD.match(line.strip())
        if match:
            fields.append(f"{match.group(1).lower()}: {match.group(2).strip()}")
    return fields


def _body_without_frontmatter(text: str) -> str:
    source = str(text)
    if not source.startswith("---"):
        return source
    lines = source.splitlines()
    for index, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            return "\n".join(lines[index + 1:])
    return source


def _whole_number_kept(number: str, proposed: str) -> bool:
    return re.search(rf"(?<!\d){re.escape(number)}(?!\d)", proposed) is not None


_CONSTRAINT_SPLITTERS = tuple(sorted((
    "必须", "不得", "禁止", "例外", "除非", "验收",
    "应当", "应该", "可以", "才能", "即可", "不可", "不能",
    "需要", "无须", "无需", "不必", "不须",
    "须", "可", "要", "需",
    "后", "时", "的", "了", "并", "且", "或", "与", "及",
    "：", ":", "，", ",", "、",
), key=len, reverse=True))
_MUST_NEGATED = (
    "不是必须", "并非必须", "非必须",
    "不是应当", "不是应该", "不应当", "不应该",
    "无须", "无需", "不必", "不须", "不需要", "不用",
)
_MUST_POSITIVE = ("必须", "应当", "应该", "需要", "才能")
_MUST_MODAL_XU = re.compile(r"(?<![必不何未无])须(?!知|臾)")
_PROHIBIT_NEGATED = (
    "不是禁止", "并非禁止", "非禁止", "不禁止",
    "不是不得", "并非不得",
    "不是不可", "并非不可", "不是不能", "并非不能",
)
_PROHIBIT_POSITIVE = ("禁止", "不得", "不可", "不能")
_EXCEPTION_NEGATED = ("不是例外", "并非例外", "非例外")
_EXCEPTION_POSITIVE = ("例外", "除外")
_PERMIT_POSITIVE = ("可以", "即可")
_PERMIT_KE = re.compile(r"(?<!不)可")
_CANCEL_BEFORE = re.compile(
    r"(?:并非是|不是|并非|没有|未被|并未|尚未|绝非|"
    r"无须|无需|不必|不须|不用|不需要|"
    r"[不未非无没何勿莫别])$"
)


def _content_chunks(sentence: str) -> tuple[str, ...]:
    text = str(sentence)
    for token in _CONSTRAINT_SPLITTERS:
        text = text.replace(token, "\0")
    chunks: list[str] = []
    seen: set[str] = set()

    def add(token: str) -> None:
        if token and token not in seen:
            seen.add(token)
            chunks.append(token)

    for part in text.split("\0"):
        for number in _NUMBER.findall(part):
            add(number)
        for token in _LATIN_TOKEN.findall(part):
            add(token)
        for run in _CJK_RUN.findall(part):
            if len(run) >= 2:
                add(run)
    return tuple(chunks)


def _has_any(text: str, tokens: tuple[str, ...]) -> bool:
    return any(token in text for token in tokens)


def _cancelled_at(text: str, index: int) -> bool:
    return _CANCEL_BEFORE.search(text[:index]) is not None


def _has_uncancelled(text: str, tokens: tuple[str, ...]) -> bool:
    for token in tokens:
        start = 0
        while True:
            found = text.find(token, start)
            if found < 0:
                break
            if not _cancelled_at(text, found):
                return True
            start = found + max(len(token), 1)
    return False


def _must_negated(text: str) -> bool:
    return _has_any(text, _MUST_NEGATED)


def _must_positive(text: str) -> bool:
    has_positive = _has_uncancelled(text, _MUST_POSITIVE)
    if not has_positive:
        has_positive = any(
            not _cancelled_at(text, match.start())
            for match in _MUST_MODAL_XU.finditer(text)
        )
    if _must_negated(text) and not has_positive:
        return False
    return has_positive


def _prohibit_negated(text: str) -> bool:
    return _has_any(text, _PROHIBIT_NEGATED)


def _prohibit_positive(text: str) -> bool:
    has_positive = _has_uncancelled(text, _PROHIBIT_POSITIVE)
    if _prohibit_negated(text) and not has_positive:
        return False
    return has_positive


def _permit_positive(text: str) -> bool:
    if _prohibit_positive(text) or _prohibit_negated(text):
        return False
    if _has_any(text, _PERMIT_POSITIVE):
        return True
    return _PERMIT_KE.search(text) is not None


def _exception_positive(text: str) -> bool:
    has_positive = _has_uncancelled(text, _EXCEPTION_POSITIVE)
    if _has_any(text, _EXCEPTION_NEGATED) and not has_positive:
        return False
    return has_positive


def _marker_kept(marker: str, sentence: str, unit: str) -> bool:
    if marker == "必须":
        return _must_positive(unit)
    if marker in {"不得", "禁止"}:
        return _prohibit_positive(unit)
    if marker == "例外":
        if not _exception_positive(unit):
            return False
        if _permit_positive(sentence) and not _permit_positive(unit):
            return False
        if _prohibit_positive(sentence) and not _prohibit_positive(unit):
            return False
        return True
    if marker == "除非":
        return _has_any(unit, ("除非", "例外", "除外"))
    if marker == "验收":
        return "验收" in unit
    return marker in unit


def _equivalent_constraint_sentence(sentence: str, unit: str) -> bool:
    if sentence in unit:
        return True
    chunks = _content_chunks(sentence)
    if chunks and not all(chunk in unit for chunk in chunks):
        return False
    for marker in _PROTECT_MARKERS:
        if marker in sentence and not _marker_kept(marker, sentence, unit):
            return False
    return bool(chunks) or any(marker in sentence for marker in _PROTECT_MARKERS)


def _reworded_kept(sentence: str, proposed: str, original: str) -> bool:
    units = [unit.strip() for unit in re.split(r"[。！？\n]", proposed) if unit.strip()]
    numbers = _NUMBER.findall(sentence)
    for unit in units:
        if not all(_whole_number_kept(number, unit) for number in numbers):
            continue
        if _equivalent_constraint_sentence(sentence, unit):
            return True
    return False


def _heading_kept(heading: str, proposed: str) -> bool:
    wanted = heading.strip()
    return any(line.strip() == wanted for line in str(proposed).splitlines())


def _item_kept(item: str, proposed: str, original: str = "") -> bool:
    if _HEADING.match(item):
        return _heading_kept(item, proposed)
    if item.startswith("```") and item.endswith("```"):
        return item in proposed
    if item in proposed:
        return True
    if any(marker in item for marker in _PROTECT_MARKERS):
        return _reworded_kept(item, proposed, original)
    return False


def collect_protected(text: str) -> tuple[str, ...]:
    """Facts, exceptions, numbering and C4 surfaces that simplify must keep."""
    source = str(text)
    protected: list[str] = []
    seen: set[str] = set()

    def add(item: str) -> None:
        value = item.strip()
        if value and value not in seen:
            seen.add(value)
            protected.append(value)

    for block in _FENCE.findall(source):
        add(block)
    for code in _INLINE_CODE.findall(source):
        add(code)
    for field in _frontmatter_fields(source):
        add(field)
    prose = _FENCE.sub("\n", _body_without_frontmatter(source))
    for raw in prose.splitlines():
        line = raw.strip()
        if not line or line == "---":
            continue
        if _HEADING.match(line):
            add(line)
            continue
        for entity in _ENTITY_ID.findall(line):
            add(entity)
        for link in _MD_LINK.findall(line):
            target = link.strip().split()[0].strip("<>").split("#", 1)[0]
            if target:
                add(target)
        if _FILLER.match(line):
            continue
        for sentence in re.split(r"[。！？\n]", line):
            piece = sentence.strip()
            if not piece or _FILLER.match(piece):
                continue
            if (
                _NUMBER.search(piece)
                or _CJK_RUN.search(piece)
                or _LATIN_TOKEN.search(piece)
                or any(marker in piece for marker in _PROTECT_MARKERS)
            ):
                add(piece)
    return tuple(protected)


def preview_simplify(original: str, proposed: str, *, semantic_authorized: bool = False) -> dict:
    """Read-only simplify check. Dropping facts or exceptions always fails."""
    protected = collect_protected(original)
    missing = [item for item in protected if not _item_kept(item, proposed, original)]
    ok = not missing
    return {
        "writes": False,
        "ok": ok,
        "protected": list(protected),
        "missing": missing,
        "semantic_authorized": bool(semantic_authorized),
    }


def apply_simplify(
    original: str,
    proposed: str,
    *,
    authorized: bool,
    semantic_authorized: bool = False,
) -> str:
    if not authorized:
        raise WritingError("精简写入需要授权")
    preview = preview_simplify(original, proposed, semantic_authorized=semantic_authorized)
    if not preview["ok"]:
        raise WritingError("表达修订必须保留事实、例外和编号")
    return proposed


def require_citation_source(*, confirmed: bool) -> None:
    if not confirmed:
        raise WritingError("去重前须确认引用真源")


def check_references(text: str, *, path: str = "") -> tuple[str, ...]:
    """Return missing relative reference targets. Read-only."""
    missing: list[str] = []
    base = Path(path).parent if path else None
    for raw in _MD_LINK.findall(text):
        link = raw.strip().split()[0].strip("<>")
        if not link or link.startswith(("http://", "https://", "ftp://", "mailto:", "#")):
            continue
        target = link.split("#", 1)[0].split("?", 1)[0]
        if not target:
            continue
        if base is None:
            missing.append(target)
            continue
        resolved = (base / target) if not target.startswith("/") else Path(target)
        if not resolved.exists():
            missing.append(target)
    return tuple(missing)


def review_expression(text: str, *, path: str = "", category: str = "A") -> dict:
    """Read-only expression review. Never writes or auto-revises."""
    issues: list[dict[str, str]] = []
    evidence: list[str] = []
    unverified: list[str] = []
    title_issues = check_title(_as_bytes(text), category)
    for code in title_issues:
        issues.append({
            "item": path or "document",
            "issue": code,
            "location": path or "document",
            "severity": "high" if code in {"MISSING_H1", "MULTIPLE_H1"} else "medium",
            "impact": "标题或分类契约不满足",
        })
        evidence.append(code)
    if path:
        for target in check_references(text, path=path):
            issues.append({
                "item": target,
                "issue": "引用路径不存在",
                "location": f"{path}:{target}",
                "severity": "medium",
                "impact": "读者无法沿链接核对",
            })
            evidence.append(target)
    else:
        unverified.extend(check_references(text, path=""))
    if not str(text).strip():
        issues.append({
            "item": path or "document",
            "issue": "空文档",
            "location": path or "document",
            "severity": "high",
            "impact": "无可审查正文",
        })
    machine = {
        "title": list(title_issues),
        "links_checked": bool(path),
        "checked": ["structure", "expression", "references"] if path else ["structure", "expression"],
    }
    semantic = {
        "audience": "未判断受众",
        "structure": "缺标题或引用问题" if issues else "已做可判定结构检查",
        "expression": "空文档" if not str(text).strip() else "已做可判定表达检查",
        "consistency": "未核实",
        "contracts": "未核实",
    }
    unverified.extend([
        "audience: 未判断受众",
        "consistency: 未做一致性审查",
        "contracts: 未做适用契约审查",
        "business: 业务正确性归领域",
    ])
    if not path:
        unverified.append("references: 未提供路径，引用可达性未核实")
    return {
        "writes": False,
        "scope": ["audience", "structure", "expression", "consistency", "references", "contracts"],
        "issues": issues,
        "evidence": evidence,
        "severity": [item["severity"] for item in issues],
        "impact": [item["impact"] for item in issues],
        "suggestions": ["先按报告裁决表达问题，再授权 doc-revise 或 doc-simplify"] if issues else [],
        "unverified": unverified,
        "machine": machine,
        "semantic": semantic,
        "conclusions": "只读表达审查完成，未自动修订",
    }


def check_title(content, category, *, require_h1=False):
    if category not in ("A", "B", "C"):
        raise ValueError("unknown document category")
    parsed = parse_markdown(content)
    if parsed["diagnostics"]:
        return tuple(entry["code"] for entry in parsed["diagnostics"])
    frontmatter = next((part for part in parsed["excluded"] if part["kind"] == "frontmatter"), None)
    metadata = {}
    if frontmatter:
        lines = content[frontmatter["start_byte"]:frontmatter["end_byte"]].splitlines()
        metadata = yaml.safe_load(b"\n".join(lines[1:-1]))
        if metadata is None:
            metadata = {}
        if not isinstance(metadata, dict):
            return ("INVALID_FRONTMATTER",)
    title = metadata.get("title")
    has_title = isinstance(title, str) and bool(title.strip())
    count = sum(section["level"] == 1 for section in parsed["sections"])
    issues = []
    if count > 1:
        issues.append("MULTIPLE_H1")
    if (category == "A" or require_h1) and not count:
        issues.append("MISSING_H1")
    if category == "A" and "title" in metadata:
        issues.append("UNEXPECTED_TITLE")
    if category == "B" and not has_title:
        issues.append("MISSING_TITLE")
    return tuple(issues)


def merge_profile(defaults, domain, skill, request, *, protected=()):
    """Merge flat profile keys and return their winning source."""
    values, sources = {}, {}
    for source, layer in (("default", defaults), ("domain", domain),
                          ("skill", skill), ("request", request)):
        for key, value in layer.items():
            if key in protected and source != "default" and values.get(key) != value:
                raise ValueError(f"PROTECTED_FIELD: {key}")
            values[key] = value
            sources[key] = source
    return values, sources


_LINK_RE = re.compile(r"\]\(([^)]+)\)")
_OUTPUT_FILES = {
    "readme": ["README.md"],
    "agents": ["AGENTS.md"],
    "both": ["README.md", "AGENTS.md"],
}


def _doc_dir(root: Path) -> str:
    config = root / ".docsconfig"
    if not config.is_file():
        return ""
    for line in config.read_text(encoding="utf-8").splitlines():
        if line.startswith("DOC_DIR="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def locate_published_index(root) -> dict:
    """Return the landed INDEX-GUIDE path, or hand off to kn-index when missing."""
    root = Path(root)
    candidates = ["INDEX-GUIDE.md"]
    doc_dir = _doc_dir(root)
    if doc_dir:
        candidates.append(f"{doc_dir.rstrip('/')}/INDEX-GUIDE.md")
    for relative in candidates:
        if (root / relative).is_file():
            return {"found": True, "path": relative, "handoff": None}
    return {"found": False, "path": None, "handoff": "kn-index"}


def preview_entry_maintenance(root, *, output: str = "both") -> dict:
    """Preview README/AGENTS maintenance. Missing index hands off and writes nothing."""
    if output not in _OUTPUT_FILES:
        raise ValueError("output 须为 readme、agents 或 both")
    located = locate_published_index(root)
    files = list(_OUTPUT_FILES[output])
    if not located["found"]:
        return {
            "handoff": "kn-index",
            "writes": False,
            "index_found": False,
            "files": files,
            "output": output,
        }
    return {
        "handoff": None,
        "writes": False,
        "index_found": True,
        "index": located["path"],
        "files": files,
        "output": output,
    }


def _entry_links(text: str) -> list[str]:
    links = []
    for raw in _LINK_RE.findall(text):
        link = raw.strip().split()[0].strip("<>")
        if not link or link.startswith(("http://", "https://", "ftp://", "mailto:", "#")):
            continue
        links.append(link.split("#", 1)[0].split("?", 1)[0])
    return [item for item in links if item]


def validate_entry_files(root, *, output: str = "both", strict: bool = False) -> dict:
    """Read-only check of landed index plus selected entry files."""
    if output not in _OUTPUT_FILES:
        raise ValueError("output 须为 readme、agents 或 both")
    root = Path(root)
    messages: list[str] = []
    errors = 0
    warnings = 0
    located = locate_published_index(root)
    if located["found"]:
        messages.append(f"INDEX-GUIDE 落盘路径: {located['path']}")
    else:
        errors += 1
        messages.append("未找到 INDEX-GUIDE.md（已检查仓库根与 DOC_DIR）")
    for name in _OUTPUT_FILES[output]:
        path = root / name
        if not path.is_file():
            errors += 1
            messages.append(f"{name} 不存在")
            continue
        messages.append(f"{name} 存在")
        for link in _entry_links(path.read_text(encoding="utf-8")):
            target = root / link if not link.startswith("/") else Path(link)
            if not target.exists():
                warnings += 1
                messages.append(f"{name} 引用路径不存在: {link}")
        if name == "AGENTS.md" and located["found"]:
            if located["path"] not in path.read_text(encoding="utf-8"):
                warnings += 1
                messages.append(f"AGENTS.md 未引用当前 INDEX-GUIDE: {located['path']}")
    if strict and warnings:
        errors += warnings
    return {
        "errors": errors,
        "warnings": warnings,
        "messages": messages,
        "writes": False,
        "index": located,
    }
