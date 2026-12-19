"""检查扁平技能入口、元数据与渐进披露索引。"""
from pathlib import Path
import re
import yaml
from ..packaging import load


def check_skill(root):
    root = Path(root)
    data = load(root)
    entry = root / "SKILL.md"
    if (data["kind"] != "skill" or root.name != data["name"] or "dependencies" not in data
            or "SKILL.md" not in data["exports"].values()):
        raise ValueError(f"invalid skill layout: {root}")
    lines = entry.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        raise ValueError("missing skill metadata")
    end = lines.index("---", 1)
    meta = yaml.safe_load("\n".join(lines[1:end]))
    if (not isinstance(meta, dict) or meta.get("name") != root.name
            or not isinstance(meta.get("description"), str) or not meta["description"].strip()):
        raise ValueError("invalid skill metadata")
    headings = 0
    fence = None
    for line in lines[end+1:]:
        if fence:
            if re.fullmatch(r" {0,3}" + fence[0] + "{" + str(len(fence)) + r",}\s*", line):
                fence = None
        elif marker := re.match(r" {0,3}(`{3,}|~{3,})", line):
            fence = marker[1]
        elif re.match(r" {0,3}#\s+\S", line):
            headings += 1
    if headings != 1:
        raise ValueError("expected one H1")
    refs = root / "references"
    if len(list(refs.glob("*.md"))) >= 4 and not (refs / "README.md").is_file():
        raise ValueError("missing reference index")
    return "skill", root.name
