"""Check high-risk Skill declarations and their human acceptance checklist."""
from pathlib import Path

import yaml


RISK_CAPABILITIES = frozenset({
    "data_overwrite",
    "install_or_release",
    "global_or_cross_project_write",
    "authorization_stop_point",
    "shared_scheduling_contract",
})
CHECKLIST = "tests/ACCEPTANCE.md"


def audit(root):
    """Return actionable errors for malformed declarations or missing checklists."""
    skills = Path(root) / "agent" / "skills"
    findings = []
    if not skills.is_dir():
        return findings
    for manifest in sorted(skills.glob("*/manifest.yaml")):
        try:
            data = yaml.safe_load(manifest.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, yaml.YAMLError) as error:
            findings.append(f"{manifest}: cannot read manifest ({error})")
            continue
        if not isinstance(data, dict) or data.get("kind") != "skill":
            continue
        if not isinstance(data.get("distribution") or {}, dict):
            findings.append(f"{manifest}: distribution must be a mapping")
            distribution = {}
        else:
            distribution = data.get("distribution") or {}
        if "risk_capabilities" not in data:
            continue
        capabilities = data["risk_capabilities"]
        if not isinstance(capabilities, list) or not capabilities:
            findings.append(f"{manifest}: risk_capabilities must be a non-empty list")
            continue
        invalid = sorted({str(item) for item in capabilities if item not in RISK_CAPABILITIES})
        if invalid:
            findings.append(f"{manifest}: unknown risk_capabilities: {', '.join(invalid)}")
        checklist = manifest.parent / CHECKLIST
        if not checklist.is_file():
            findings.append(f"{checklist}: high-risk Skill requires acceptance checklist")
    return findings


def main():
    root = Path(__file__).resolve().parents[3]
    findings = audit(root)
    if findings:
        print("\n".join(findings))
        return 1
    print("High-risk Skill acceptance checklist presence: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
