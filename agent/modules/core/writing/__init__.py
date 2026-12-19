"""Check title requirements after the caller classifies a Markdown document."""
import yaml

from modules.core.foundation.common.markdown import parse_markdown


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
