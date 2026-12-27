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
    if [[ "$stage" == install && ( "$FAIL" == held || ( "$FAIL" == second && "$0" == "$HOME/.cursor/"* ) ) ]]; then
      touch "$HOME/$FAIL-ready"
      for ((i=0; i<200; i++)); do
        [[ -f "$HOME/$FAIL-written" ]] && break
        sleep 0.05
      done
      [[ -f "$HOME/$FAIL-written" ]] || exit 45
    fi
    if [[ "$FAIL" == external && "$stage" == install ]]; then
      echo edited >"$HOME/.cursor/cli/demo/user.txt"
      exit 44
    fi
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

expect_external_failure() {
  local failed
  if install_demo external 2>"$HOME/error"; then test_fail "外改时 pip 失败被忽略"; fi
  failed="$(sed -n 's/^CLI rollback preserved: //p' "$HOME/error")"
  [[ "$failed" == "$HOME/"* && "$failed" != "$HOME/.cursor/"* ]] || test_fail "未报告活动目录外的失败现场"
  assert_contains edited "$failed/user.txt"
  assert_contains install-external "$failed/bin/demo"
}

expect_external_failure
assert_dir_not_exists "$HOME/.cursor"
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
install_demo second cursor,codex 2>"$HOME/error" &
installer=$!
while [[ ! -f "$HOME/second-ready" ]] && kill -0 "$installer" 2>/dev/null; do sleep 0.05; done
[[ -f "$HOME/second-ready" ]] || test_fail "首个 IDE 未进入 pip 安装阶段"
echo private-edit >"$venv/private.txt"
touch "$HOME/second-written"
if wait "$installer"; then test_fail "第二个 IDE 失败被忽略"; fi
[[ "$(grep -cx install "$HOME/events")" == 2 ]] || test_fail "未执行到第二个 IDE"
[[ "$(snapshot_tree "$HOME/.cursor/cli")" == "$before" ]] || test_fail "已有 CLI 未恢复"
assert_dir_not_exists "$HOME/.codex/cli"
preserved=0
while IFS= read -r failed; do
  [[ "$failed" == "$HOME/.cli-failed-"* ]] || test_fail "失败现场未移出活动目录"
  assert_contains install-second "$failed/bin/demo"
  if [[ -f "$failed/private.txt" ]]; then
    assert_contains private-edit "$failed/private.txt"
    assert_contains "$venv/bin/python" "$failed/bin/demo"
    preserved=1
  fi
done < <(sed -n 's/^CLI rollback preserved: //p' "$HOME/error")
[[ "$preserved" == 1 ]] || test_fail "整批回滚未保留并报告首个 IDE 的 pip 期间外改"
# pip 失败时无法判断哪些写入来自用户，恢复原件并报告完整失败现场。
echo original >"$venv/user.txt"
before="$(snapshot_tree "$HOME/.cursor/cli")"
expect_external_failure
[[ "$(snapshot_tree "$HOME/.cursor/cli")" == "$before" ]] || test_fail "外改后 CLI 原件未恢复"
# 原件改名后，旧句柄仍能写入。成功收尾不能删除这份外改。
exec 8>>"$venv/user.txt"
install_demo held 2>"$HOME/error" &
installer=$!
while [[ ! -f "$HOME/held-ready" ]] && kill -0 "$installer" 2>/dev/null; do sleep 0.05; done
[[ -f "$HOME/held-ready" ]] || test_fail "未进入 pip 安装阶段"
echo held-edit >&8
exec 8>&-
touch "$HOME/held-written"
wait "$installer"
original="$(sed -n 's/^CLI backup conflict: //p' "$HOME/error")"
[[ -n "$original" ]] || test_fail "未报告旧句柄修改的原件"
assert_contains held-edit "$original/user.txt"
assert_contains install-held "$venv/bin/demo"
pass "CLI 创建失败撤销，pip 两阶段失败恢复原环境，入口使用最终路径"
