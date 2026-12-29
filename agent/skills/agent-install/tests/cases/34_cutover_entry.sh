#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
mkdir -p "$store/scripts"
echo legacy >"$store/scripts/custom"
AM_MIGRATION_CHILD=1 reject apply --meta "$meta" --scope=s
assert_contains scope "$log"
reject apply --approve-migration one --approve-migration=two
assert_contains approve-migration "$log"
for action in preview apply; do
  AM_MIGRATION_CHILD=1 reject "$action" --meta "$meta" --packages demo
  assert_contains "检测到历史布局 $store/scripts" "$log"
  assert_contains "未自动迁移或删除" "$log"
done
assert_contains legacy "$store/scripts/custom"

# 历史目录会先于旧归属触发保护，单独验证只有旧记录的目标。
home="$fixture/records"
store="$home/.agents"
mkdir -p "$store/.agent-install"
echo '{}' >"$store/.agent-install/ownership.json"
for action in preview apply; do
  AM_MIGRATION_CHILD=1 reject "$action" --meta "$meta" --packages demo
  assert_contains 旧记录 "$log"
done
pass "伪造旧回调、旧批准和旧归属均不能绕过检查或清理旧目录"
