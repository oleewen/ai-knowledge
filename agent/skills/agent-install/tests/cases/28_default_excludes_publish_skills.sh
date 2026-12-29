#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
public_modules
publish_packages
package skill agent-repair
install_packages
assert_file_exists "$ide/demo/SKILL.md"
for name in agent-publish kb-publish agent-repair; do
  assert_dir_not_exists "$store/skills/$name"
  [[ ! -L "$ide/$name" ]]
  assert_not_contains "$name" "$store/manifest.lock"
done
reject preview --meta "$meta" --packages agent-repair
assert_contains 重装 "$log"
reject preview --from "$meta/agent/skills"
install_packages agent-publish,kb-publish
echo unselected >>"$meta/agent/skills/agent-publish/SKILL.md"
install_packages
for name in agent-publish kb-publish; do
  assert_symlink_points_to "$ide/$name" "$store/skills/$name"
  assert_not_contains unselected "$ide/$name/SKILL.md"
  assert_contains "$name" "$store/.agent-install/environment.json"
done
pass "默认不新增发布或修复技能，保留已装发布根与归属"
