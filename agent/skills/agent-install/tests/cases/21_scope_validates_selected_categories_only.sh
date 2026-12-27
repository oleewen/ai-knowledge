#!/usr/bin/env bash
set -euo pipefail
TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"

FAKE_HOME="$(new_fake_home)"
META="$(mktemp -d "${TMPDIR:-/tmp}/agent-install-skills-meta.XXXXXX")"
trap 'rm -rf "$FAKE_HOME" "$META"' EXIT

mkdir -p "$META/agent/skills/company-skill"
printf 'name: company-skill\n' >"$META/agent/skills/company-skill/SKILL.md"
printf 'body\n' >"$META/agent/skills/company-skill/payload.txt"
# 故意缺少 modules —— 仅 skills 布局

if run_agent_install "$FAKE_HOME" --meta "$META" --scope=a --agents=codex >"$FAKE_HOME/out-a.txt" 2>&1; then
  fail "不完整 meta 在 scope=a 时应失败"
fi
assert_dir_not_exists "$FAKE_HOME/.agents"

run_agent_install "$FAKE_HOME" --meta "$META" --scope=s --agents=codex >/dev/null
assert_file_exists "$FAKE_HOME/.agents/skills/company-skill/SKILL.md"
assert_file_exists "$FAKE_HOME/.agents/skills/company-skill/payload.txt"
assert_dir_not_exists "$FAKE_HOME/.agents/modules"
assert_dir_not_exists "$FAKE_HOME/.agents/rules"
assert_symlink_points_to \
  "$FAKE_HOME/.codex/skills/company-skill" \
  "$FAKE_HOME/.agents/skills/company-skill"
pass "scope=s 仅校验 agent/skills；scope=a 仍要求完整元库"
