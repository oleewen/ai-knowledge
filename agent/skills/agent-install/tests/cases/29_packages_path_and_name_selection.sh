#!/usr/bin/env bash
set -euo pipefail
TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"

FIXTURE="$(new_fake_home)"
EXTERNAL="$(mktemp -d "${TMPDIR:-/tmp}/agent-install-packages.XXXXXX")"
trap 'rm -rf "$FIXTURE" "$EXTERNAL"' EXIT

mkdir -p "$EXTERNAL/path-skill"
printf 'name: path-skill\n' >"$EXTERNAL/path-skill/SKILL.md"
printf 'path payload\n' >"$EXTERNAL/path-skill/payload.txt"
mkdir -p "$EXTERNAL/path-skill-2"
printf 'name: path-skill-2\n' >"$EXTERNAL/path-skill-2/SKILL.md"
printf 'second payload\n' >"$EXTERNAL/path-skill-2/payload.txt"

home="$FIXTURE/path"
mkdir -p "$home"
run_agent_install "$home" --scope=s --packages "$EXTERNAL/path-skill" --agents=codex >"$home/out" 2>&1
assert_file_exists "$home/.agents/skills/path-skill/SKILL.md"
assert_symlink_points_to "$home/.codex/skills/path-skill" "$home/.agents/skills/path-skill"

home="$FIXTURE/skills-path"
mkdir -p "$home" "$FIXTURE/skills-source/skills"
printf 'rule\n' >"$FIXTURE/skills-source/skills/item.txt"
run_agent_install "$home" --scope=s --packages "$FIXTURE/skills-source/skills" --agents=codex >"$home/out" 2>&1
assert_file_exists "$home/.agents/skills/item.txt"

home="$FIXTURE/category-path"
mkdir -p "$home" "$FIXTURE/category-source/skills/category-skill"
printf 'name: category-skill\n' >"$FIXTURE/category-source/skills/category-skill/SKILL.md"
run_agent_install "$home" --scope=s --packages "$FIXTURE/category-source/skills" --agents=codex >"$home/out" 2>&1
assert_file_exists "$home/.agents/skills/category-skill/SKILL.md"

home="$FIXTURE/cli-path"
mkdir -p "$home" "$FIXTURE/cli-source/cli-path"
printf '[project]\nname = "cli-path"\nversion = "0.0.1"\n' >"$FIXTURE/cli-source/cli-path/pyproject.toml"
printf 'packages:\n  - .\n' >"$FIXTURE/cli-source/cli-path/install.yaml"
run_agent_install "$home" --scope=c --packages "$FIXTURE/cli-source/cli-path" --agents=codex --dry-run >"$home/out" 2>&1
assert_contains "pip install" "$home/out"
assert_dir_not_exists "$home/.codex/cli"

home="$FIXTURE/duplicate"
mkdir -p "$home"
if run_agent_install "$home" --scope=s --meta "$ROOT_DIR" \
  --packages agent-publish --packages kb-publish --agents=codex >"$home/out" 2>&1; then
  fail "重复 --packages 应失败"
fi
assert_contains "重复的 --packages" "$home/out"
assert_dir_not_exists "$home/.agents"
assert_dir_not_exists "$home/.codex"

home="$FIXTURE/mixed"
mkdir -p "$home"
if run_agent_install "$home" --scope=s --meta "$ROOT_DIR" \
  --packages "$EXTERNAL/path-skill,agent-publish" --agents=codex >"$home/out" 2>&1; then
  fail "同一 --packages 混用路径和包名应失败"
fi
assert_contains "不能混用路径和包名" "$home/out"
assert_dir_not_exists "$home/.agents"
assert_dir_not_exists "$home/.codex"

home="$FIXTURE/mixed-options"
mkdir -p "$home"
if run_agent_install "$home" --scope=s --meta "$ROOT_DIR" \
  --from "$EXTERNAL/path-skill" --packages agent-publish --agents=codex >"$home/out" 2>&1; then
  fail "一次调用在 --from 路径与 --packages 包名间混用应失败"
fi
assert_contains "不能混用路径和包名" "$home/out"
assert_dir_not_exists "$home/.agents"
assert_dir_not_exists "$home/.codex"

home="$FIXTURE/from-name"
mkdir -p "$home"
if run_agent_install "$home" --scope=s \
  --from agent-publish --agents=codex >"$home/out" 2>&1; then
  fail "--from 传包名应失败"
fi
assert_contains "不是目录" "$home/out"
assert_dir_not_exists "$home/.agents"
assert_dir_not_exists "$home/.codex"

home="$FIXTURE/path-list"
mkdir -p "$home"
run_agent_install "$home" --scope=s \
  --packages "$EXTERNAL/path-skill,$EXTERNAL/path-skill-2" --agents=codex >"$home/out" 2>&1
assert_file_exists "$home/.agents/skills/path-skill/SKILL.md"
assert_file_exists "$home/.agents/skills/path-skill-2/SKILL.md"

home="$FIXTURE/explicit-publish-path"
mkdir -p "$home"
run_agent_install "$home" --scope=s \
  --packages "$ROOT_DIR/agent/skills/agent-publish" --agents=codex >"$home/out" 2>&1
assert_file_exists "$home/.agents/skills/agent-publish/SKILL.md"
assert_symlink_points_to \
  "$home/.codex/skills/agent-publish" "$home/.agents/skills/agent-publish"

home="$FIXTURE/name-list"
mkdir -p "$home"
run_agent_install "$home" --scope=s --meta "$ROOT_DIR" \
  --packages "agent-publish,kb-publish" --agents=codex >"$home/out" 2>&1
assert_file_exists "$home/.agents/skills/agent-publish/SKILL.md"
assert_file_exists "$home/.agents/skills/kb-publish/SKILL.md"
assert_file_exists "$home/.agents/manifest.lock"

home="$FIXTURE/lock"
mkdir -p "$home"
bad_lock="$FIXTURE/bad-lock.yaml"
printf 'packages: []\n' >"$bad_lock"
if run_agent_install "$home" --scope=s --meta "$ROOT_DIR" \
  --packages kb-publish --lock "$bad_lock" --agents=codex >"$home/out" 2>&1; then
  fail "--lock 失配应失败"
fi
assert_dir_not_exists "$home/.agents"
assert_dir_not_exists "$home/.codex"

home="$FIXTURE/directory-precedence"
mkdir -p "$home" "$FIXTURE/directory-precedence/path-skill"
printf 'name: path-skill\n' >"$FIXTURE/directory-precedence/path-skill/SKILL.md"
(cd "$FIXTURE/directory-precedence" && run_agent_install "$FIXTURE/directory-precedence" --scope=s \
  --packages "path-skill" --agents=codex >"$FIXTURE/directory-precedence/out" 2>&1)
assert_file_exists "$FIXTURE/directory-precedence/.agents/skills/path-skill/SKILL.md"

for bad in ",," "agent-publish," "agent-publish,,kb-publish" "missing-ticket-02-package"; do
  home="$FIXTURE/bad-${bad//[^a-zA-Z0-9]/_}"
  mkdir -p "$home"
  if run_agent_install "$home" --scope=s --meta "$ROOT_DIR" \
    --packages "$bad" --agents=codex >"$home/out" 2>&1; then
    fail "无效 --packages 列表应失败: $bad"
  fi
  assert_dir_not_exists "$home/.agents"
  assert_dir_not_exists "$home/.codex"
done

home="$FIXTURE/empty-package"
mkdir -p "$home"
if run_agent_install "$home" --scope=s --meta "$ROOT_DIR" \
  --packages= --agents=codex >"$home/out" 2>&1; then
  fail "--packages 空值应失败"
fi
assert_dir_not_exists "$home/.agents"
assert_dir_not_exists "$home/.codex"

pass "--packages 接受路径/包名与逗号列表，目录优先；重复、混合、空值和未知 token 零写入失败"
