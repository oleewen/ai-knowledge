#!/usr/bin/env bash
set -euo pipefail
TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"

fixture="$(new_fake_home)"
trap 'rm -rf "$fixture"' EXIT
make_meta_fixture "$fixture/meta"
make_fallback_path "$fixture/bin"
src="$fixture/meta/agent/skills/sdd"
mkdir -p "$src/references"
cp "$ROOT_DIR/agent/skills/sdd/"{SKILL.md,manifest.yaml} "$src/"
printf 'runtime\n' >"$src/references/index.md"

mkdir -p "$src/references/tests"
printf 'original\n' >"$src/references/tests/changed"
printf 'dev\n' >"$src/references/tests/known"
cp "$src/references/tests/known" "$src/references/tests/unreferenced"
for mode in native fallback; do
  home="$fixture/$mode"
  mkdir -p "$home"
  install_path="$PATH"
  if [[ "$mode" == fallback ]]; then install_path="$fixture/bin"; fi
  args=("$home" --meta "$fixture/meta" --scope=s --agents=codex)
  PATH="$install_path" run_agent_install "${args[@]}" >"$home/install" 2>&1
  skills="$home/.agents/skills"
  dirs=(sdd sdd/references demo/nested)
  for dir in "${dirs[@]}"; do
    printf 'private\n' >"$skills/$dir/private.md"
    ln -s missing "$skills/$dir/private-link"
  done
  # 新增分发文件与用户现有软链同名时，不能覆盖或写穿软链。
  printf 'outside\n' >"$home/target"
  ln -s "$home/target" "$skills/sdd/references/$mode.md"
  printf 'package\n' >"$src/references/$mode.md"
  printf 'stale\n' >"$skills/sdd/references/index.md"
  ln "$skills/sdd/references/index.md" "$skills/demo/private.md"
  dev="$skills/sdd/references/tests"
  mkdir -p "$dev"
  cp "$src/references/tests/"{known,unreferenced} "$dev/"
  ln -s references/tests/known "$skills/sdd/private-dev"
  printf 'private\n' >"$dev/changed"
  printf 'private\n' >"$dev/unknown"
  before="$(snapshot_tree "$skills")"
  PATH="$install_path" run_agent_install "${args[@]}" --dry-run >"$home/preview" 2>&1
  [[ "$(snapshot_tree "$skills")" == "$before" ]] || fail '预览修改了技能包'
  PATH="$install_path" run_agent_install "${args[@]}" >"$home/reinstall" 2>&1
  for dir in "${dirs[@]}"; do
    assert_contains private "$skills/$dir/private.md"
    [[ "$(readlink "$skills/$dir/private-link")" == missing ]] || fail "$mode $dir 私有软链被改动"
    for item in private.md private-link; do
      assert_contains "保留：$skills/$dir/$item" "$home/preview"
    done
  done
  assert_symlink_points_to "$skills/sdd/references/$mode.md" "$home/target"
  assert_contains outside "$home/target"
  assert_contains "保留：$skills/sdd/references/$mode.md" "$home/preview"
  [[ "$(readlink "$skills/sdd/private-dev")" == references/tests/known ]] || fail "$mode 私有软链被改动"
  assert_contains dev "$skills/sdd/private-dev"
  assert_contains "保留：$dev/known" "$home/preview"
  assert_contains "移除旧研发资源：$dev/unreferenced" "$home/preview"
  assert_file_not_exists "$dev/unreferenced"
  for item in changed unknown; do
    assert_contains "保留：$dev/$item" "$home/preview"
    assert_contains private "$dev/$item"
  done
  assert_contains stale "$skills/demo/private.md"
  assert_contains "保留：$skills/demo/private.md" "$home/preview"
  assert_contains runtime "$skills/sdd/references/index.md"
done
pass '重装保留并预告清单与普通包内的私有文件和软链，仍更新运行资源'
