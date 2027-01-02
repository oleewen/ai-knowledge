#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
publish_packages
for bad in '' 'demo,' ',demo' 'demo,,demo' 'demo, ' unknown ./demo '../demo' "$demo" "$demo,agent-publish"; do
  reject preview --meta "$meta" --packages "$bad"
done
reject preview --meta "$meta" --packages demo --packages agent-publish
reject preview --from "$demo" --packages demo
reject preview --from "$demo" --from "$demo"
for action in preview apply; do
  reject "$action" --source="$meta/agent" --store "$store" --packages demo
  assert_contains '已退役' "$log"
  reject "$action" --source "$meta/agent" --store "$store" --packages demo
  assert_contains '已退役' "$log"
done
package module demo
reject preview --meta "$meta" --packages demo
assert_contains 歧义 "$log"
echo 'not: [' >"$demo/manifest.yaml"
package skill broken
echo 'not: [' >"$meta/agent/skills/broken/manifest.yaml"
reject preview --meta "$meta" --packages broken
# 独立根仍可预览，执行前的仓级预检必须拦截坏清单。
preview --meta "$meta" --packages agent-publish
reject apply --meta "$meta" --packages agent-publish --approve "$(approval)"
assert_contains "回归预检失败" "$log"
package skill broken
package skill demo
install_packages agent-publish
assert_file_exists "$ide/agent-publish/SKILL.md"
assert_file_exists "$store/modules/platform/distribution/publishing/__init__.py"
pass "公开参数拒绝空项、歧义、历史分支与坏清单，独立发布根仍可选"
