# 仓库自身的快速检查。包测试由 runner.py 读取包声明。
REPOSITORY_QUICK=(bash-guard shared-runtime test-core forbidden-file-refs link-reachable bootstrap evaluation-routing high-risk-acceptance)

run_suite() {
  local name="$1" runner
  if [[ "$name" == high-risk-acceptance ]]; then
    (cd "$META_ROOT" && "${PYTHON:-python3}" -B "$META_ROOT/agent/dev/testing/high_risk_acceptance.py")
    return
  elif [[ "$name" == evaluation-routing ]]; then
    (
      cd "$META_ROOT/agent/dev/evaluation"
      export PATH="$(dirname "$BASH5"):$PATH"
      test_run_unittest_dir tests 'test_*.py' -v
    )
    return
  elif [[ "$name" == */* ]]; then
    runner="$META_ROOT/$name"
  else
    runner="${SUITE_TEST_ROOT:-$META_ROOT/agent/dev/testing}/$name/run.sh"
  fi
  [[ -f "$runner" ]] || test_fail "未找到套件 runner: $runner"
  printf '\n'
  printf '########## suite: %s ##########\n' "$name"
  (cd "$META_ROOT" && "$(test_bash5_command)" "$runner")
}
