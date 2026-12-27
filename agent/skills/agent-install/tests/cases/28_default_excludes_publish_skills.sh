#!/usr/bin/env bash
set -euo pipefail
TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../test-lib.sh
source "$TEST_DIR/../test-lib.sh"

publish_skills=(agent-publish kb-publish)

make_publish_fixture() {
  local meta="$1" skill
  make_runtime_fixture "$meta"
  for skill in "${publish_skills[@]}"; do
    cp -R "$ROOT_DIR/agent/skills/$skill" "$meta/agent/skills/"
  done
  mkdir -p "$meta/agent/skills/demo-skill"
  printf 'name: demo-skill\n' >"$meta/agent/skills/demo-skill/SKILL.md"
  printf 'payload\n' >"$meta/agent/skills/demo-skill/note.txt"
}

assert_publish_absent() {
  local home="$1" label="$2" skill
  for skill in "${publish_skills[@]}"; do
    [[ ! -e "$home/.agents/skills/$skill" ]] || fail "$label: 不应安装 $skill"
    [[ ! -L "$home/.agents/skills/$skill" ]] || fail "$label: $skill 不应留下软链"
    [[ ! -e "$home/.codex/skills/$skill" && ! -L "$home/.codex/skills/$skill" ]] \
      || fail "$label: 不应建立 $skill IDE 链接"
  done
}


FIXTURE="$(new_fake_home)"
trap 'rm -rf "$FIXTURE"' EXIT
make_publish_fixture "$FIXTURE/meta"

# 1) 默认调用（无 --scope，默认 a）与 --scope=a：不新增发布技能，其他资源照常。
for mode in default scope-a; do
  home="$FIXTURE/$mode"
  mkdir -p "$home"
  if [[ "$mode" == default ]]; then
    run_agent_install "$home" --meta "$FIXTURE/meta" --agents=codex >"$home/out" 2>&1
  else
    run_agent_install "$home" --meta "$FIXTURE/meta" --scope=a --agents=codex >"$home/out" 2>&1
  fi
  assert_publish_absent "$home" "$mode"
  assert_file_exists "$home/.agents/skills/demo/nested/data.txt"
  assert_file_exists "$home/.agents/skills/demo-skill/SKILL.md"
  assert_file_exists "$home/.agents/modules/core/foundation/scripts/lib/docs-core.sh"
  assert_file_exists "$home/.agents/modules/item.txt"
  assert_symlink_points_to "$home/.codex/modules" "$home/.agents/modules"
  assert_symlink_points_to "$home/.codex/skills/demo-skill" "$home/.agents/skills/demo-skill"
done

# 2) --scope=s：默认跳过发布技能，其他技能仍在。
home="$FIXTURE/scope-s"
mkdir -p "$home"
run_agent_install "$home" --meta "$FIXTURE/meta" --scope=s --agents=codex >"$home/out" 2>&1
assert_publish_absent "$home" "scope-s"
assert_file_exists "$home/.agents/skills/demo-skill/SKILL.md"
assert_file_exists "$home/.agents/skills/demo/nested/data.txt"
assert_symlink_points_to "$home/.codex/skills/demo-skill" "$home/.agents/skills/demo-skill"

# 3) 整元库树 / agent 树：来源包含发布技能也不构成显式选择。
for mode in from-meta from-agent; do
  home="$FIXTURE/$mode"
  mkdir -p "$home"
  src="$FIXTURE/meta"
  [[ "$mode" == from-meta ]] || src="$FIXTURE/meta/agent"
  run_agent_install "$home" --from "$src" --agents=codex >"$home/out" 2>&1
  assert_publish_absent "$home" "$mode"
  assert_file_exists "$home/.agents/skills/demo-skill/SKILL.md"
  assert_file_exists "$home/.agents/modules/core/foundation/scripts/lib/docs-core.sh"
done

# 4) 技能父目录（meta 的技能目录与任意外部父目录）：父目录即使含发布技能也不恢复，直接点名才算显式。
for mode in meta-skills-parent arbitrary-parent; do
  home="$FIXTURE/$mode"
  mkdir -p "$home"
  if [[ "$mode" == meta-skills-parent ]]; then
    run_agent_install "$home" --scope=s --from "$FIXTURE/meta/agent/skills" --agents=codex >"$home/out" 2>&1
  else
    parent="$FIXTURE/company-skills"
    mkdir -p "$parent"
    cp -R "$FIXTURE/meta/agent/skills/agent-publish" "$FIXTURE/meta/agent/skills/kb-publish" "$parent/"
    for plain in demo-skill plain-skill; do
      mkdir -p "$parent/$plain"
      printf 'name: %s\n' "$plain" >"$parent/$plain/SKILL.md"
    done
    run_agent_install "$home" --scope=s --from "$parent" --agents=codex >"$home/out" 2>&1
    assert_file_exists "$home/.agents/skills/plain-skill/SKILL.md"
    assert_symlink_points_to "$home/.codex/skills/plain-skill" "$home/.agents/skills/plain-skill"
  fi
  assert_publish_absent "$home" "$mode"
  assert_file_exists "$home/.agents/skills/demo-skill/SKILL.md"
done

# 4b) 替代分类源（skills/）中的发布技能同名目录仍按名称默认跳过，不能借道复制；
# 未被默认排除的普通目录仍应安装并链接。
alt_parent="$FIXTURE/alternate-category"
mkdir -p "$alt_parent/skills/agent-publish" "$alt_parent/skills/plain-dir"
printf 'rule payload\n' >"$alt_parent/skills/keep.txt"
printf 'plain rule\n' >"$alt_parent/skills/plain-dir/note.txt"
printf '# forged publish skill\n' >"$alt_parent/skills/agent-publish/SKILL.md"
printf 'name: agent-publish\n' >"$alt_parent/skills/agent-publish/manifest.yaml"
home="$FIXTURE/alternate-category-home"
mkdir -p "$home"
run_agent_install "$home" --scope=s --from "$alt_parent/skills" --agents=codex >"$home/out" 2>&1
assert_file_exists "$home/.agents/skills/keep.txt"
assert_file_exists "$home/.agents/skills/plain-dir/note.txt"
assert_symlink_points_to "$home/.codex/skills/plain-dir" "$home/.agents/skills/plain-dir"
assert_dir_not_exists "$home/.agents/skills/agent-publish"
[[ ! -L "$home/.codex/skills/agent-publish" ]] || fail "替代分类不应链接发布技能目录"

# 5) 直接点名单个发布技能根目录属于显式选择，仍安装该技能本身。
for skill in agent-publish kb-publish; do
  home="$FIXTURE/explicit-$skill"
  mkdir -p "$home"
  run_agent_install "$home" --scope=s --from "$FIXTURE/meta/agent/skills/$skill" --agents=codex >"$home/out" 2>&1
  assert_file_exists "$home/.agents/skills/$skill/SKILL.md"
  if [[ "$skill" == kb-publish ]]; then
    assert_file_exists "$home/.agents/modules/core/collaboration/workflow/light-flow/contract.md"
  fi
  assert_symlink_points_to "$home/.codex/skills/$skill" "$home/.agents/skills/$skill"
done

# 6) 预置旧安装：实体、IDE 链接与归属记录在默认安装后保持原样。
home="$FIXTURE/legacy"
mkdir -p "$home/.agents/skills/agent-publish" "$home/.agents/skills/kb-publish" "$home/.codex/skills"
printf 'legacy-agent-publish\n' >"$home/.agents/skills/agent-publish/SKILL.md"
printf 'legacy-kb-publish\n' >"$home/.agents/skills/kb-publish/SKILL.md"
ln -s "$home/.agents/skills/agent-publish" "$home/.codex/skills/agent-publish"
ln -s "$home/.agents/skills/kb-publish" "$home/.codex/skills/kb-publish"
# 旧版安装器按来源路径哈希登记受管分类项；重建同一归属清单，确认默认跳过不改写它。
legacy_key="$("${TEST_PYTHON:-python3}" -B - "$FIXTURE/meta/agent/skills" <<'GEN'
import sys
from pathlib import Path
value = str(Path(sys.argv[1]).resolve())
h = 2166136261
for ch in value:
    h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
print(f"{h:08x}")
GEN
)"
mkdir -p "$home/.agents/.agent-install/manifests/skills"
legacy_manifest="$home/.agents/.agent-install/manifests/skills/$legacy_key.manifest"
printf '# agent-install manifest v1\nagent-publish\ndemo\ndemo-skill\nkb-publish\n' >"$legacy_manifest"
legacy_before="$(snapshot_tree "$home")"
run_agent_install "$home" --meta "$FIXTURE/meta" --scope=a --agents=codex >"$home/out" 2>&1
legacy_after="$(snapshot_tree "$home")"
assert_file_exists "$home/.agents/skills/agent-publish/SKILL.md"
assert_file_exists "$home/.agents/skills/kb-publish/SKILL.md"
assert_contains 'legacy-agent-publish' "$home/.agents/skills/agent-publish/SKILL.md"
assert_contains 'legacy-kb-publish' "$home/.agents/skills/kb-publish/SKILL.md"
assert_symlink_points_to "$home/.codex/skills/agent-publish" "$home/.agents/skills/agent-publish"
assert_symlink_points_to "$home/.codex/skills/kb-publish" "$home/.agents/skills/kb-publish"
assert_file_exists "$legacy_manifest"
assert_contains 'agent-publish' "$legacy_manifest"
assert_contains 'kb-publish' "$legacy_manifest"
assert_file_exists "$home/.agents/skills/demo-skill/SKILL.md"
# 旧发布技能、IDE 链接与旧归属记录逐字节未被改写（新增其他资源除外）。
"${TEST_PYTHON:-python3}" -B - "$legacy_before" "$legacy_after" <<'VERIFY'
import json, sys
before = json.loads(sys.argv[1])
after = json.loads(sys.argv[2])
for key in (
    ".agents/skills/agent-publish/SKILL.md",
    ".agents/skills/kb-publish/SKILL.md",
    ".codex/skills/agent-publish",
    ".codex/skills/kb-publish",
):
    assert key in before, key
    assert before[key] == after.get(key), (key, before[key], after.get(key))
VERIFY

pass '默认安装跳过 agent-publish/kb-publish，覆盖 scope=a/s、整树与技能父目录，显式技能路径与旧安装保留'
