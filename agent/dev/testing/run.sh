#!/usr/bin/env bash
# 测试聚合入口（注册表 SSOT）：34 套 + 可选 dev/integration。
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

usage() {
  cat <<EOF
用法: bash agent/dev/testing/run.sh [--quick|--full] [--suite NAME] [--no-integration]

  --quick（默认）  ${QUICK_SUITES[*]}
  --full           ${FULL_SUITES[*]}
  --suite NAME     仅运行指定套件（短名、路径，或 integration / cutover / architecture / release）
  --no-integration 不跑 agent/dev/integration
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
    python3 -B -m unittest discover -s agent/dev/integration -p "$pattern" -q
  )
}

main() {
  parse_args "$@"
  local failed=0

  if [[ -n "$SUITE" ]]; then
    case "$SUITE" in
    integration)
      run_integration 'test_*.py' || failed=1
      ;;
    cutover)
      run_integration 'test_cutover_*.py' || failed=1
      ;;
    architecture)
      run_integration 'test_architecture.py' || failed=1
      ;;
    release)
      run_integration 'test_release.py' || failed=1
      ;;
    *)
      run_suite "$SUITE" || failed=1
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
      run_suite "$s" || failed=$((failed + 1))
    done
    if [[ "$RUN_INTEGRATION" == 1 ]]; then
      run_integration 'test_*.py' || failed=$((failed + 1))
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
