#!/usr/bin/env bash
set -euo pipefail
TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"

FIXTURE="$(new_fake_home)"
trap 'rm -rf "$FIXTURE"' EXIT
make_runtime_fixture "$FIXTURE/meta"
excluded=(
  skills/demo/tests/cases/check.sh
  skills/demo/evals/evals.json
  skills/demo/agents/grader.md
  skills/demo/scripts/__pycache__/run.pyc
  skills/demo/scripts/run.pyc
  skills/demo/.pytest_cache/v/cache/nodeids
  skills/demo/nested/.hypothesis/examples/example
  skills/tests/run.sh
  skills/test-core.sh
  skills/.pytest_cache/v/cache/nodeids
  skills/.hypothesis/examples/example
  modules/.DS_Store
  skills/demo/.DS_Store
)
retained=(skills/demo/scripts/validate-output.sh skills/demo/agents/openai.yaml modules/demo/lib/runtime.sh)
for item in "${excluded[@]}" "${retained[@]}"; do
  mkdir -p "$FIXTURE/meta/agent/$(dirname "$item")"
  printf 'payload\n' >"$FIXTURE/meta/agent/$item"
done
ln -s demo "$FIXTURE/meta/agent/skills/linked-demo"

# Exercise both rsync and the cp fallback, including upgrades from an unfiltered tree.
make_fallback_path "$FIXTURE/bin"
original_path="$PATH"
for mode in native fallback; do
  for phase in fresh upgrade; do
    home_dir="$FIXTURE/$mode-$phase"
    mkdir -p "$home_dir"
    mkdir -p "$home_dir/.claude/skills" "$home_dir/private-tests"
    printf 'IDE-owned\n' >"$home_dir/.claude/skills/test-core.sh"
    ln -s "$home_dir/private-tests" "$home_dir/.claude/skills/tests"
    if [[ "$phase" == upgrade ]]; then
      mkdir -p "$home_dir/.agents" "$home_dir/.codex/skills" "$home_dir/.agents/skills/third-party/tests"
      cp -R "$FIXTURE/meta/agent/." "$home_dir/.agents/"
      printf 'private\n' >"$home_dir/.agents/skills/third-party/tests/private.sh"
      mkdir -p "$home_dir/.agents/skills/evals" "$home_dir/.codex/skills"
      printf 'private\n' >"$home_dir/.agents/skills/evals/private.sh"
      ln -s "$home_dir/.agents/skills/evals" "$home_dir/.codex/skills/evals"
      ln -s "$home_dir/.agents/skills/tests" "$home_dir/.codex/skills/tests"
      ln -s "$home_dir/.agents/skills/test-core.sh" "$home_dir/.codex/skills/test-core.sh"
      for cache in .pytest_cache .hypothesis; do
        ln -s "$home_dir/.agents/skills/$cache" "$home_dir/.codex/skills/$cache"
      done
    fi
    if [[ "$mode" == fallback ]]; then export PATH="$FIXTURE/bin"; else export PATH="$original_path"; fi
    if [[ "$phase" == upgrade ]]; then
      # 单独验证部分更新，保留原现场用于下方全量预览。
      partial="$FIXTURE/$mode-partial"
      mkdir -p "$partial/.agents"
      cp -R "$FIXTURE/meta/agent/." "$partial/.agents/"
      run_agent_install "$partial" --meta "$FIXTURE/meta" --scope=s --agents=codex >"$partial/out" 2>&1
      for item in "${excluded[@]}"; do
        if [[ "$item" == skills/* ]]; then
          assert_file_not_exists "$partial/.agents/$item"
        else
          assert_file_exists "$partial/.agents/$item"
        fi
      done
    fi
    run_agent_install "$home_dir" --meta "$FIXTURE/meta" --scope=a --agents=codex,claude --dry-run >"$home_dir/preview" 2>&1
    if [[ "$phase" == upgrade ]]; then
      for item in "${excluded[@]}"; do
        assert_file_exists "$home_dir/.agents/$item"
      done
      assert_symlink_points_to "$home_dir/.codex/skills/tests" "$home_dir/.agents/skills/tests"
      assert_contains "[dry-run] 链接: $home_dir/.codex/skills/third-party -> $home_dir/.agents/skills/third-party" "$home_dir/preview"
    else
      assert_dir_not_exists "$home_dir/.agents"
    fi
    assert_not_contains "[dry-run] 链接: $home_dir/.codex/skills/tests ->" "$home_dir/preview"
    run_agent_install "$home_dir" --meta "$FIXTURE/meta" --scope=a --agents=codex,claude >"$home_dir/out" 2>&1
    for item in "${excluded[@]}"; do assert_file_not_exists "$home_dir/.agents/$item"; done
    for item in "${retained[@]}"; do assert_file_exists "$home_dir/.agents/$item"; done
    # 旧目标可链接到已过滤的安装树兄弟目录；验证内容，而非强制改写这种链接。
    assert_file_exists "$home_dir/.agents/skills/linked-demo/scripts/validate-output.sh"
    assert_file_not_exists "$home_dir/.agents/skills/linked-demo/tests/cases/check.sh"
    [[ ! -e "$home_dir/.codex/skills/tests" && ! -L "$home_dir/.codex/skills/tests" ]] || fail '残留测试目录链接'
    [[ ! -e "$home_dir/.codex/skills/test-core.sh" && ! -L "$home_dir/.codex/skills/test-core.sh" ]] || fail '残留测试工具链接'
    for cache in .pytest_cache .hypothesis; do
      [[ ! -e "$home_dir/.codex/skills/$cache" && ! -L "$home_dir/.codex/skills/$cache" ]] || fail '顶层缓存残留 IDE 链接'
    done
    assert_contains 'IDE-owned' "$home_dir/.claude/skills/test-core.sh"
    assert_symlink_points_to "$home_dir/.claude/skills/tests" "$home_dir/private-tests"
    if [[ "$phase" == upgrade ]]; then
      assert_file_exists "$home_dir/.agents/skills/third-party/tests/private.sh"
      assert_symlink_points_to "$home_dir/.codex/skills/third-party" "$home_dir/.agents/skills/third-party"
      assert_file_exists "$home_dir/.agents/skills/evals/private.sh"
      assert_symlink_points_to "$home_dir/.codex/skills/evals" "$home_dir/.agents/skills/evals"
    fi
  done
done
export PATH="$original_path"
for item in "${excluded[@]}"; do assert_file_exists "$FIXTURE/meta/agent/$item"; done
pass '首次安装与升级排除研发测试资源；预览只读、两种复制路径一致、保留运行时校验与第三方资源'
