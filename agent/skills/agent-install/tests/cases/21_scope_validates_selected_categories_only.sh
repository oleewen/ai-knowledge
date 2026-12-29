#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
reject preview --meta "$meta"
assert_contains '包名缺失' "$log"
install_packages demo
assert_file_exists "$ide/demo/SKILL.md"
assert_dir_not_exists "$store/modules"
pass "默认公共根不完整时拒绝，显式技能只校验所选闭包"
