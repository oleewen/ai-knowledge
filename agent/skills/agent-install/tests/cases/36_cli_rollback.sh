#!/usr/bin/env bash
set -euo pipefail
TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"

export HOME="$(new_fake_home)"
trap 'rm -rf "$HOME"' EXIT
export AGENT_INSTALL_PYTHON="$HOME/mock-python" PIP_NO_INDEX=1
src="$HOME/agent/cli/demo"
venv="$HOME/.cursor/cli/demo"
mkdir -p "$src"
printf '[project]\nname = "demo"\nversion = "1"\n' >"$src/pyproject.toml"
printf 'packages:\n  - .\n' >"$src/install.yaml"

cat >"$AGENT_INSTALL_PYTHON" <<'MOCK'
#!/usr/bin/env bash
set -eu
case "${1:-} ${2:-}" in
  '-m venv')
    mkdir -p "$3/bin"
    cp "$0" "$3/bin/python"
    echo venv >>"$HOME/events"
    if [[ "$FAIL" == venv ]]; then exit 41; fi
    ;;
  '-m pip')
    stage=install
    if [[ "$4" == --upgrade ]]; then stage=upgrade; fi
    echo "$stage" >>"$HOME/events"
    printf '#!%s\n%s\n' "$0" "$stage-$FAIL" >"$(dirname "$0")/demo"
    if [[ "$FAIL" == second && "$stage" == install && "$(grep -cx install "$HOME/events")" == 2 ]]; then
      exit 43
    fi
    if [[ "$FAIL" == "$stage" ]]; then exit 42; fi
    ;;
  *) exec "$TEST_PYTHON" -B "$@" ;;
esac
MOCK
chmod +x "$AGENT_INSTALL_PYTHON"

install_demo() {
  FAIL="$1" run_agent_install "$HOME" --scope=c --from "$src" --agents="${2:-cursor}"
}

expect_rollback() {
  local before
  before="$(snapshot_tree "$HOME/.cursor/cli")"
  : >"$HOME/events"
  if install_demo "$1"; then test_fail "CLI $1 失败被忽略"; fi
  assert_contains "$1" "$HOME/events"
  [[ "$(snapshot_tree "$HOME/.cursor/cli")" == "$before" ]] || test_fail "$1 失败后 CLI 树未恢复"
}

expect_rollback venv
assert_dir_not_exists "$HOME/.cursor"
expect_rollback upgrade
expect_rollback install
install_demo none
[[ "$(head -1 "$venv/bin/demo")" == "#!$venv/bin/python" ]] || test_fail "CLI 引用错误的解释器路径"
ln -s python "$venv/bin/pip"
expect_rollback upgrade
expect_rollback install
# 第二个 IDE 失败时，第一个 IDE 已成功，两个环境都应回到批次前。
before="$(snapshot_tree "$HOME/.cursor/cli")"
: >"$HOME/events"
if install_demo second cursor,codex; then test_fail "第二个 IDE 失败被忽略"; fi
[[ "$(grep -cx install "$HOME/events")" == 2 ]] || test_fail "未执行到第二个 IDE"
[[ "$(snapshot_tree "$HOME/.cursor/cli")" == "$before" ]] || test_fail "已有 CLI 未恢复"
assert_dir_not_exists "$HOME/.codex/cli"
pass "CLI 创建失败撤销，pip 两阶段失败恢复原环境，入口使用最终路径"
