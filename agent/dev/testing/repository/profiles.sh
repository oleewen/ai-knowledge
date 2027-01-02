# 仓库自身的快速检查。包测试由 runner.py 读取包声明。
# 精简运行库也复用此入口。仓库检查由架构目录或 SDD 包标识，缺少任一项仍须报错。
REPOSITORY_PREFLIGHT=0
if [[ -d "$ROOT/agent/dev/architecture" || -d "$ROOT/agent/skills/sdd" ||
      ( -d "$ROOT/agent/skills" && -f "$ROOT/agent/dev/testing/preflight.py" ) ]]; then
  REPOSITORY_PREFLIGHT=1
fi
REPOSITORY_QUICK=(bash-guard shared-runtime test-core testing-tests link-reachable bootstrap evaluation-routing high-risk-acceptance)

run_repository_script() {
  local runner="${!#}" directory
  directory="${runner%/*}"
  record_identity "${directory##*/}" || return 1
  "$@"
}

run_suite() {
  local name="$1" runner
  if [[ "$name" == high-risk-acceptance ]]; then
    run_repository_script "$META_ROOT/agent/dev/testing/high-risk-acceptance/run.sh"
    return
  elif [[ "$name" == testing-tests ]]; then
    runner="$META_ROOT/agent/dev/testing/testing-tests/run.sh"
    if [[ -f "$runner" ]]; then
      (cd "$META_ROOT" && run_repository_script "$(test_bash5_command)" "$runner")
    else
      record_identity testing-tests || return 1
      (cd "$META_ROOT" && "$PYTHON" -B -m unittest discover -s agent/dev/testing/tests -p 'test_*.py' -q)
    fi
    return
  elif [[ "$name" == evaluation-routing ]]; then
    run_repository_script "$META_ROOT/agent/dev/testing/evaluation-routing/run.sh"
    return
  elif [[ "$name" == */* ]]; then
    runner="$META_ROOT/$name"
  else
    runner="${SUITE_TEST_ROOT:-$META_ROOT/agent/dev/testing}/$name/run.sh"
  fi
  [[ -f "$runner" ]] || test_fail "未找到套件 runner: $runner"
  printf '\n'
  printf '########## suite: %s ##########\n' "$name"
  (cd "$META_ROOT" && run_repository_script "$(test_bash5_command)" "$runner")
}
