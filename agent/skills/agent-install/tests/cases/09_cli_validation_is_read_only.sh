#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
for option in meta scope target workspace agents approve-migration packages from approve lock version; do
  reject preview "--$option"
  assert_contains "$option" "$log"
done
for option in meta from home packages lock version approve; do
  reject preview "--$option" ""
  assert_contains "空参数" "$log"
done
for value in 'a,invalid' 'a,cursor' 'cursor,all' 'all,invalid' ',,,' ''; do
  reject apply --meta "$meta" --agents="$value"
  assert_contains agents "$log"
done
AGENTS_OPT=invalid preview --meta "$meta" --packages demo
assert_contains .codex/skills/demo "$plan"
pass "缺值和旧 agents 参数拒绝，环境变量不参与选择"
