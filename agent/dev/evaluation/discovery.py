"""发现 35 个技能及其路由样本。"""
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


def validate_routing_contract(repo: Path) -> list[str]:
    """Validate every managed skill's routing samples and return location-rich errors."""
    errors = []
    skills = set(discover_skills(repo))
    allowed_expects = skills | {"clarify", "ambiguous", "stop", "none", "no-match"}
    identities = {}
    for skill in sorted(skills):
        path = Path(repo) / "agent" / "skills" / skill / "evals" / "routing.json"
        rel = f"{skill}/evals/routing.json"
        if not path.is_file():
            errors.append(f"{rel}: missing routing contract")
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"{rel}: invalid JSON: {exc}")
            continue
        samples = data.get("samples") if isinstance(data, dict) else None
        if not isinstance(samples, list):
            errors.append(f"{rel}: missing samples array")
            continue
        seen = set()
        kinds = set()
        for index, sample in enumerate(samples):
            loc = f"{rel}#samples[{index}]"
            if not isinstance(sample, dict):
                errors.append(f"{loc}: sample must be an object")
                continue
            kind, prompt, expect = sample.get("kind"), sample.get("prompt"), sample.get("expect")
            if kind is None:
                kind = "ordinary"
            if kind != "ordinary" and kind not in REQUIRED_ROUTING_KINDS:
                errors.append(f"{loc}: invalid or missing kind {kind!r}")
            else:
                kinds.add(kind)
            if not isinstance(prompt, str) or not prompt.strip():
                errors.append(f"{loc}: prompt must be a non-empty string")
            if not isinstance(expect, str) or expect not in allowed_expects:
                errors.append(f"{loc}: invalid expect target {expect!r}")
            if kind == "revoke" and expect != "stop":
                errors.append(f"{loc}: revoke must expect stop")
            if kind == "ambiguous" and expect not in {"clarify", "ambiguous"}:
                errors.append(f"{loc}: ambiguous must expect clarify or ambiguous")
            key = (kind, prompt)
            if key in seen:
                errors.append(f"{loc}: duplicate sample for kind and prompt")
            seen.add(key)
            if isinstance(prompt, str) and isinstance(expect, str):
                cross_key = (prompt, kind)
                prior = identities.get(cross_key)
                if prior and prior[1] != expect:
                    errors.append(f"{loc}: conflicts with {prior[0]} for same kind and prompt")
                else:
                    identities[cross_key] = (loc, expect)
        for kind in REQUIRED_ROUTING_KINDS:
            if kind not in kinds:
                errors.append(f"{rel}: missing required kind {kind}")
        for i, left in enumerate(samples):
            if not isinstance(left, dict):
                continue
            for j in range(i + 1, len(samples)):
                right = samples[j]
                if isinstance(right, dict) and left.get("prompt") == right.get("prompt") and left.get("expect") != right.get("expect"):
                    errors.append(f"{rel}#samples[{j}]: conflicting expectation with samples[{i}] for same prompt")
    return errors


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
