#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
DRY_RUN=0 IO_DRY_RUN=0 AM_MIGRATION_CHILD=1 preview --meta "$meta" --packages demo
assert_contains .codex/skills/demo "$plan"
reject apply --meta "$meta" --packages demo
assert_contains 重新预览 "$log"
pass "旧环境变量不能将预览变成写入，也不能代替批准"
