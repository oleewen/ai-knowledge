#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
AGENTS_OPT=cursor install_packages demo
assert_symlink_points_to "$ide/demo" "$store/skills/demo"
for other in cursor claude trae workbuddy kiro; do assert_dir_not_exists "$home/.$other"; done
reject preview --meta "$meta" --agents=all
pass "新环境默认只链接 Codex，旧 IDE 列表失效"
