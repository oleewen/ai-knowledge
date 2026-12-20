"""独立架构审计。"""
import argparse
import json
from pathlib import Path

from audit import audit_graph
from rules import REPOSITORY_RULES


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path, nargs="?", default=Path(__file__).resolve().parents[2])
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    if not args.root.is_dir():
        parser.error("root 必须是目录")
    baseline = []
    if args.baseline:
        try:
            baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        if not isinstance(baseline, list) or not all(
            isinstance(row, dict) and set(row) == {"rule", "source", "target"}
            and all(isinstance(value, str) for value in row.values()) for row in baseline
        ):
            parser.error("基线应为 findings 数组")
    gaps = {
        "unsupported": ["dynamic_paths", "dotted_imports", "outside_packages",
                        "nested_packages", "dependency_versions", "directory_symlinks"],
        "skipped": {},
    }
    findings = audit_graph(args.root, extra_rules=REPOSITORY_RULES, skipped=gaps["skipped"])
    existing = [row for row in findings if row in baseline]
    new = [row for row in findings if row not in baseline]
    print(json.dumps(dict(findings=findings, existing=existing, new=new, blind_spots=gaps), sort_keys=True))
    return int(bool(new))


if __name__ == "__main__":
    raise SystemExit(main())
