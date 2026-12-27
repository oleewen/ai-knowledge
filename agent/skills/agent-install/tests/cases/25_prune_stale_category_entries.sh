#!/usr/bin/env bash
set -euo pipefail
TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"

FIXTURE="$(new_fake_home)"
trap 'rm -rf "$FIXTURE"' EXIT
make_runtime_fixture "$FIXTURE/meta"

mkdir -p \
  "$FIXTURE/meta/agent/modules" \
  "$FIXTURE/meta/agent/skills" \
  "$FIXTURE/meta/agent/skills/removed-skill"
printf 'legacy rule\n' >"$FIXTURE/meta/agent/modules/legacy-rule.md"
printf 'legacy tool\n' >"$FIXTURE/meta/agent/skills/legacy-tool.sh"
printf 'category readme\n' >"$FIXTURE/meta/agent/skills/README.md"
printf 'name: removed-skill\n' >"$FIXTURE/meta/agent/skills/removed-skill/SKILL.md"

run_agent_install "$FIXTURE" --meta "$FIXTURE/meta" --scope=a --agents=codex >"$FIXTURE/install-1" 2>&1
assert_file_exists "$FIXTURE/.agents/modules/legacy-rule.md"
assert_file_exists "$FIXTURE/.agents/skills/legacy-tool.sh"
assert_file_exists "$FIXTURE/.agents/skills/removed-skill/SKILL.md"
assert_file_not_exists "$FIXTURE/.agents/skills/README.md"

# 模拟旧安装遗留的受管 README，以及用户在安装后新增的非受管资源。
printf 'legacy installed readme\n' >"$FIXTURE/.agents/skills/README.md"
printf 'local rule\n' >"$FIXTURE/.agents/modules/local-note.md"
printf 'local tool\n' >"$FIXTURE/.agents/skills/local-tool.sh"
mkdir -p "$FIXTURE/.agents/skills/third-party"
printf 'third party\n' >"$FIXTURE/.agents/skills/third-party/SKILL.md"

# 源端删除此前安装的顶层资源；README 仍在源端但按安装过滤排除。
rm -f "$FIXTURE/meta/agent/modules/legacy-rule.md" "$FIXTURE/meta/agent/skills/legacy-tool.sh"
rm -rf "$FIXTURE/meta/agent/skills/removed-skill"

run_agent_install "$FIXTURE" --meta "$FIXTURE/meta" --scope=a --agents=codex --dry-run >"$FIXTURE/preview" 2>&1
assert_file_exists "$FIXTURE/.agents/modules/legacy-rule.md"
assert_file_exists "$FIXTURE/.agents/skills/legacy-tool.sh"
assert_file_exists "$FIXTURE/.agents/skills/removed-skill/SKILL.md"
assert_file_exists "$FIXTURE/.agents/skills/README.md"
assert_contains '移除陈旧资源' "$FIXTURE/preview"
assert_contains '[dry-run] 移除陈旧资源: ' "$FIXTURE/preview"

run_agent_install "$FIXTURE" --meta "$FIXTURE/meta" --scope=a --agents=codex >"$FIXTURE/install-2" 2>&1
assert_file_not_exists "$FIXTURE/.agents/modules/legacy-rule.md"
assert_file_not_exists "$FIXTURE/.agents/skills/legacy-tool.sh"
assert_dir_not_exists "$FIXTURE/.agents/skills/removed-skill"
assert_file_not_exists "$FIXTURE/.agents/skills/README.md"
assert_file_exists "$FIXTURE/.agents/modules/local-note.md"
assert_file_exists "$FIXTURE/.agents/skills/local-tool.sh"
assert_file_exists "$FIXTURE/.agents/skills/third-party/SKILL.md"
assert_file_exists "$FIXTURE/.agents/modules/core/foundation/scripts/lib/docs-core.sh"
assert_file_exists "$FIXTURE/.agents/skills/demo/nested/data.txt"
[[ ! -e "$FIXTURE/.codex/modules/legacy-rule.md" && ! -L "$FIXTURE/.codex/modules/legacy-rule.md" ]] || fail '陈旧 modules IDE 链接残留'
[[ ! -e "$FIXTURE/.codex/skills/legacy-tool.sh" && ! -L "$FIXTURE/.codex/skills/legacy-tool.sh" ]] || fail '陈旧 skills IDE 链接残留'
[[ ! -e "$FIXTURE/.codex/skills/removed-skill" && ! -L "$FIXTURE/.codex/skills/removed-skill" ]] || fail '陈旧 skills IDE 链接残留'

pass '类别根只清理上次受管资源；源端删除与过滤项同步删除，非受管第三方资源保留'
