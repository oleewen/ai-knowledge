#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
preview --meta "$meta" --packages demo
assert_contains '".codex/skills/demo": "link"' "$plan"
assert_contains '".agents/skills/demo/SKILL.md": "create"' "$plan"
assert_contains '"missing": ["full", "integration"]' "$plan"
pass "预览列出链接、文件和缺失报告，目标零写入"
