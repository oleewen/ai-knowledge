#!/usr/bin/env bash
# 测试聚合入口（注册表 SSOT）：34 套 + 可选 dev/integration。
if (( ${BASH_VERSINFO[0]:-0} < 5 )); then
  _self_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  _bash5="$(bash "$_self_dir/env.sh" --bash)" || {
    printf '[FATAL] 需要 Bash 5+\n' >&2
    exit 1
  }
  exec "$_bash5" "$0" "$@"
fi
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
META_ROOT="$ROOT"
# shellcheck source=../../modules/core/foundation/scripts/lib/bash.sh
source "$ROOT/agent/modules/core/foundation/scripts/lib/bash.sh"
# shellcheck source=test-core.sh
source "$ROOT/agent/dev/testing/test-core.sh"
# shellcheck source=suite-registry.sh
source "$ROOT/agent/dev/testing/suite-registry.sh"
export PYTHONDONTWRITEBYTECODE=1

INTEGRATION="$ROOT/agent/dev/integration"
MODE='quick'
SUITE=''
RUN_INTEGRATION=1
RESULTS_DIR=''

usage() {
  cat <<EOF
用法: bash agent/dev/testing/run.sh [--quick|--full] [--suite NAME] [--no-integration] [--results-dir DIR]

  --quick（默认）  ${QUICK_SUITES[*]}
  --full           ${FULL_SUITES[*]}
  --suite NAME     仅运行指定套件（短名、路径，或 integration / cutover / architecture / release）
  --no-integration 不跑 agent/dev/integration
  --results-dir DIR 写入套件日志、逐项退出码及总退出码（目录必须尚不存在）
EOF
}

parse_args() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
    --quick) MODE='quick'; shift ;;
    --full) MODE='full'; shift ;;
    --suite)
      [[ $# -ge 2 ]] || test_fail "缺少 --suite 值"
      SUITE="$2"; shift 2 ;;
    --suite=*) SUITE="${1#*=}"; shift ;;
    --results-dir)
      [[ $# -ge 2 && -n "$2" ]] || test_fail "缺少 --results-dir 值"
      RESULTS_DIR="$2"; shift 2 ;;
    --no-integration) RUN_INTEGRATION=0; shift ;;
    -h|--help) usage; exit 0 ;;
    *) printf '未知参数: %s\n' "$1" >&2; usage; exit 1 ;;
    esac
  done
}

run_integration() {
  local pattern="$1"
  printf '\n########## suite: integration (%s) ##########\n' "$pattern"
  (
    cd "$ROOT"
    export PYTHONDONTWRITEBYTECODE=1
    "$PYTHON" -B -m unittest discover -s agent/dev/integration -p "$pattern" -q
  )
}

run_recorded() {
  local label="$1" code=0
  shift
  if [[ -z "$RESULTS_DIR" ]]; then
    "$@"
    return
  fi
  local log
  log="$(mktemp "$RESULTS_DIR/suite.XXXXXX")" || return 1
  printf '运行 %s，日志 %s\n' "$label" "$log"
  ( "$@" ) >"$log" 2>&1 || code=$?
  printf '%s\t%d\t%s\n' "$label" "$code" "${log##*/}" >>"$RESULTS_DIR/results.tsv" || return 1
  cat "$log"
  return "$code"
}

record_exit() {
  local code="$1"
  printf '%d\n' "$code" >"$RESULTS_DIR/exit-code" || exit 1
}

main() {
  parse_args "$@"
  if [[ -n "$RESULTS_DIR" ]]; then
    mkdir -- "$RESULTS_DIR" || exit 1
    trap 'record_exit "$?"' EXIT
    printf 'suite\texit_code\tlog\n' >"$RESULTS_DIR/results.tsv"
  fi
  local failed=0

  if [[ -n "$SUITE" ]]; then
    case "$SUITE" in
    integration)
      run_recorded integration run_integration 'test_*.py' || failed=1
      ;;
    cutover)
      run_recorded cutover run_integration 'test_cutover_*.py' || failed=1
      ;;
    architecture)
      run_recorded architecture run_integration 'test_architecture.py' || failed=1
      ;;
    release)
      run_recorded release run_integration 'test_release.py' || failed=1
      ;;
    *)
      run_recorded "$SUITE" run_suite "$SUITE" || failed=1
      ;;
    esac
  else
    local -a suites=()
    local s
    if [[ "$MODE" == 'full' ]]; then
      suites=("${FULL_SUITES[@]}")
    else
      suites=("${QUICK_SUITES[@]}")
    fi
    for s in "${suites[@]}"; do
      run_recorded "$s" run_suite "$s" || failed=$((failed + 1))
    done
    if [[ "$RUN_INTEGRATION" == 1 ]]; then
      run_recorded integration run_integration 'test_*.py' || failed=$((failed + 1))
    fi
  fi

  printf '\n== agent/dev/testing 聚合结果 ==\n'
  if [[ "$failed" -gt 0 ]]; then
    printf '失败套件数: %d\n' "$failed"
    exit 1
  fi
  printf '[OK] 全部套件通过（mode=%s integration=%s）\n' "$MODE" "$RUN_INTEGRATION"
}

main "$@"
