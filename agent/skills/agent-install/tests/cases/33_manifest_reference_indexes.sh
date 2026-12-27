#!/usr/bin/env bash
set -euo pipefail
TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"

FIXTURE="$(new_fake_home)"
trap 'rm -rf "$FIXTURE"' EXIT
make_meta_fixture "$FIXTURE/meta"
export AGENT_INSTALL_PYTHON="$(command -v "${AGENT_INSTALL_PYTHON:-${TEST_PYTHON:-python3}}")"
mkdir -p "$FIXTURE/bin"
for tool in dirname basename date mkdir cp mv rm rmdir ln readlink find sed tr cat rg; do
  ln -s "$(command -v "$tool")" "$FIXTURE/bin/$tool"
done

excluded=(nested/README.md tests/case tests/references/README.md evals/data __pycache__/cache.pyc)
for skill in agent-install sdd; do
  src="$ROOT_DIR/agent/skills/$skill"
  pkg="$FIXTURE/meta/agent/skills/$skill"
  mkdir -p "$pkg"
  cp -R "$src/manifest.yaml" "$src/SKILL.md" "$src/references" "$pkg/"
  for item in "${excluded[@]}"; do
    mkdir -p "$pkg/references/${item%/*}"
    printf 'dev\n' >"$pkg/references/$item"
  done
done

for mode in native fallback; do
  home="$FIXTURE/$mode"
  mkdir -p "$home"
  install_path="$PATH"
  if [[ "$mode" == fallback ]]; then install_path="$FIXTURE/bin"; fi
  for phase in fresh upgrade; do
    args=("$home" --meta "$FIXTURE/meta" --scope=s --agents=codex)
    PATH="$install_path" run_agent_install "${args[@]}" --dry-run >"$home/preview" 2>&1
    if [[ "$phase" == fresh ]]; then
      assert_dir_not_exists "$home/.agents"
      for skill in agent-install sdd; do
        assert_contains "链接: $home/.codex/skills/$skill -> $home/.agents/skills/$skill" "$home/preview"
      done
    else
      assert_contains stale "$home/.agents/skills/sdd/references/README.md"
    fi
    PATH="$install_path" run_agent_install "${args[@]}" >"$home/out" 2>&1
    for skill in agent-install sdd; do
      refs="$home/.codex/skills/$skill/references"
      cmp "$ROOT_DIR/agent/skills/$skill/references/README.md" "$refs/README.md" || fail "$mode $phase $skill 索引不一致"
      while IFS= read -r link; do
        assert_file_exists "$refs/${link%%#*}"
        if [[ "$link" == *#* ]]; then
          assert_contains "## ${link#*#}" "$refs/${link%%#*}"
        fi
      done < <(sed -nE 's/.*\]\(([^)]+)\).*/\1/p' "$refs/README.md")
      for item in "${excluded[@]}"; do assert_file_not_exists "$refs/$item"; done
      if [[ "$phase" == fresh ]]; then printf 'stale\n' >"$refs/README.md"; fi
    done
  done
done
pass '清单单独同步 references 时首次与更新保留两个技能的索引及链接'
