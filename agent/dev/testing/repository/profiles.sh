# 仓库自身的快速检查。包测试由 runner.py 读取包声明。
REPOSITORY_QUICK=(bash-guard shared-runtime test-core testing-tests forbidden-file-refs link-reachable bootstrap evaluation-routing high-risk-acceptance)

run_suite() {
  local name="$1" runner
  if [[ "$name" == high-risk-acceptance ]]; then
    "$META_ROOT/agent/dev/testing/high-risk-acceptance/run.sh"
    return
  elif [[ "$name" == testing-tests ]]; then
    runner="$META_ROOT/agent/dev/testing/testing-tests/run.sh"
    if [[ -f "$runner" ]]; then
      (cd "$META_ROOT" && "$(test_bash5_command)" "$runner")
    else
      (cd "$META_ROOT" && "$PYTHON" -B -m unittest discover -s agent/dev/testing/tests -p 'test_*.py' -q)
    fi
    return
  elif [[ "$name" == evaluation-routing ]]; then
    "$META_ROOT/agent/dev/testing/evaluation-routing/run.sh"
    return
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
