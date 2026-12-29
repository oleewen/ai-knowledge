#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
mkdir -p "$fixture/cli"
echo 'name: demo-cli' >"$fixture/cli/install.yaml"
reject preview --from "$fixture/cli"
assert_contains CLI "$log"
reject apply --scope=c --from "$fixture/cli"
assert_contains scope "$log"
printf '%s\n' --- 'name: demo' 'cli: {tool: "[1.0.0, 2.0.0)"}' --- >"$demo/SKILL.md"
reject preview --meta "$meta" --packages demo
assert_contains tool "$log"
assert_dir_not_exists "$store/cli"
pass "独立 CLI 已退役，缺少技能所需工具时不激活"
