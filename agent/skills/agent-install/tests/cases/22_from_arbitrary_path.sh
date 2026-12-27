#!/usr/bin/env bash
set -euo pipefail
TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"

FAKE_HOME="$(new_fake_home)"
FROM_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/agent-install-from.XXXXXX")"
trap 'rm -rf "$FAKE_HOME" "$FROM_ROOT"' EXIT

mkdir -p "$FROM_ROOT/ops-diagnose" "$FROM_ROOT/other-skill" "$FROM_ROOT/skills-only/skills"
printf 'name: ops-diagnose\n' >"$FROM_ROOT/ops-diagnose/SKILL.md"
printf 'diag\n' >"$FROM_ROOT/ops-diagnose/run.md"
printf 'name: other-skill\n' >"$FROM_ROOT/other-skill/SKILL.md"
printf 'other\n' >"$FROM_ROOT/other-skill/note.txt"
printf 'rule\n' >"$FROM_ROOT/skills-only/skills/extra.md"

# 完整外部元库（整体安装）
make_runtime_fixture "$FROM_ROOT/full-meta"
printf 'company\n' >"$FROM_ROOT/full-meta/agent/modules/company.txt"

# 模拟已安装副本（非源码入口）
make_installed_entry "$FAKE_HOME"
INSTALLED="$FAKE_HOME/.agents/skills/agent-install/scripts/agent-install.sh"

run_installed() {
  HOME="$FAKE_HOME" "${BASH:-$(command -v bash)}" "$INSTALLED" \
    --workspace "$FAKE_HOME/workspaces" "$@"
}

# 技能路径 + scope=c 应失败
if run_installed --scope=c --from "$FROM_ROOT/ops-diagnose" --agents=cursor \
  >"$FAKE_HOME/out-c.txt" 2>&1; then
  fail "技能 --from 在 scope=c 时应失败"
fi
assert_dir_not_exists "$FAKE_HOME/.agents/skills/ops-diagnose"

# 无 --meta：单技能
run_installed --scope=s --from "$FROM_ROOT/ops-diagnose" --agents=cursor,codex >/dev/null
assert_file_exists "$FAKE_HOME/.agents/skills/ops-diagnose/SKILL.md"
assert_symlink_points_to \
  "$FAKE_HOME/.cursor/skills/ops-diagnose" \
  "$FAKE_HOME/.agents/skills/ops-diagnose"

# 技能父目录
run_installed --scope=s --from "$FROM_ROOT" --agents=cursor >/dev/null
assert_file_exists "$FAKE_HOME/.agents/skills/other-skill/note.txt"

# 分类目录 + scope=s
run_installed --scope=s --from "$FROM_ROOT/skills-only/skills" --agents=codex >/dev/null
assert_file_exists "$FAKE_HOME/.agents/skills/extra.md"
assert_symlink_points_to \
  "$FAKE_HOME/.codex/skills/extra.md" \
  "$FAKE_HOME/.agents/skills/extra.md"

# 整树 --scope=a --from=元库根
run_installed --scope=a --from "$FROM_ROOT/full-meta" --agents=codex >/dev/null
assert_file_exists "$FAKE_HOME/.agents/modules/company.txt"
assert_file_exists "$FAKE_HOME/.agents/skills/demo/nested/data.txt"
assert_file_exists "$FAKE_HOME/.agents/modules/core/foundation/scripts/lib/docs-core.sh"
assert_file_exists "$FAKE_HOME/.agents/modules/item.txt"
assert_symlink_points_to \
  "$FAKE_HOME/.codex/modules" \
  "$FAKE_HOME/.agents/modules"

pass "--from 支持技能/分类/整树，且可不依赖 --meta"
