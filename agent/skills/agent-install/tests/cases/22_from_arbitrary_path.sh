#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
external="$fixture/external"
mkdir -p "$external/one" "$external/two" "$external/deep/hidden"
for name in one two deep/hidden; do
  printf '%s\n' --- "name: ext-${name##*/}" --- >"$external/$name/SKILL.md"
done
echo "touch '$home/executed'" >"$external/one/run.sh"
chmod +x "$external/one/run.sh"
preview --from "$external/one"
assert_contains run.sh "$plan"
assert_not_contains ext-two "$plan"
preview --from "$external"
assert_contains ext-one "$plan"
assert_contains ext-two "$plan"
assert_not_contains ext-hidden "$plan"
reject apply --from "$external" --approve "$(approval)"
assert_contains 独立审核 "$log"
reject preview --from "$meta"
reject preview --from "$demo"
reject preview --from "$external" --meta "$meta"
pass "外部技能按根或直接子级审核，不执行脚本，拒绝整仓和混用"
