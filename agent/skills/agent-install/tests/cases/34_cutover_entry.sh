#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
mkdir -p "$store/scripts" "$store/.agent-install"
echo legacy >"$store/scripts/custom"
AM_MIGRATION_CHILD=1 reject apply --meta "$meta" --scope=s
assert_contains scope "$log"
reject apply --approve-migration one --approve-migration=two
assert_contains approve-migration "$log"
echo '{}' >"$store/.agent-install/ownership.json"
for action in preview apply; do
  AM_MIGRATION_CHILD=1 reject "$action" --meta "$meta" --packages demo
  assert_contains 旧记录 "$log"
done
assert_contains legacy "$store/scripts/custom"
pass "伪造旧回调、旧批准和旧归属均不能绕过检查或清理旧目录"
