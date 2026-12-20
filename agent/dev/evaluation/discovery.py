"""发现 34 个技能及其路由样本。"""
from __future__ import annotations

import json
from pathlib import Path

REQUIRED_ROUTING_KINDS = ("nameless", "adjacent", "ambiguous", "revoke")


def discover_skills(repo: Path) -> tuple[str, ...]:
    root = Path(repo) / "agent" / "skills"
    names = []
    for skill in sorted(root.iterdir()):
        if (skill / "SKILL.md").is_file():
            names.append(skill.name)
    return tuple(names)


def load_routing(repo: Path, skill: str) -> list[dict]:
    path = Path(repo) / "agent" / "skills" / skill / "evals" / "routing.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    samples = data.get("samples")
    if not isinstance(samples, list):
        raise ValueError(f"{skill} routing.json 缺少 samples")
    return samples


def load_skill_description(repo: Path, skill: str) -> str:
    text = (Path(repo) / "agent" / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
    if not text.startswith("---"):
        return ""
    end = text.find("\n---", 3)
    block = text[3:end] if end != -1 else text[3:]
    lines = []
    capture = False
    for raw in block.splitlines():
        if raw.startswith("description:"):
            capture = True
            rest = raw.split(":", 1)[1].strip()
            if rest and rest != ">":
                lines.append(rest)
            continue
        if capture:
            if raw.startswith(" ") or raw.startswith("\t"):
                lines.append(raw.strip())
            else:
                break
    return " ".join(part for part in lines if part)


def skill_catalog(repo: Path) -> str:
    rows = []
    for skill in discover_skills(repo):
        desc = load_skill_description(repo, skill) or "无描述"
        rows.append(f"- {skill}: {desc}")
    return "\n".join(rows)
