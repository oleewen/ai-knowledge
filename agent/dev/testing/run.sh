#!/usr/bin/env bash
# 测试聚合入口（包声明与仓库策略）：Affected 默认、quick/full 显式全量、可选并行。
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
# Replay caller inputs for release verification, before test-core selects tools
# and the suite runner sets its own parallelism and pytest options.
release_env=(env)
release_values=()
for key in AGENT_REGRESSION_ACTIVE BASH5 TEST_PYTHON KNOWLEDGE_PYTHON PYTHON TEST_JOBS PYTEST_ADDOPTS; do
  if [[ -n "${!key+x}" ]]; then
    release_values+=("$key=${!key}")
  else
    release_env+=(-u "$key")
  fi
done
release_env+=("${release_values[@]}")
# shellcheck source=../../modules/core/foundation/scripts/lib/bash.sh
source "$ROOT/agent/modules/core/foundation/scripts/lib/bash.sh"
# shellcheck source=test-core.sh
source "$ROOT/agent/dev/testing/test-core.sh"
# A nested checkout owns its profile, including when it defines no switch.
unset REPOSITORY_PREFLIGHT
# shellcheck source=repository/profiles.sh
source "$ROOT/agent/dev/testing/repository/profiles.sh"
export PYTHONDONTWRITEBYTECODE=1
export AGENT_REGRESSION_ACTIVE=1

# These controls belong to this dispatcher only.
peer_done="${AGENT_PEER_DONE:-}"
total_jobs="${AGENT_TOTAL_JOBS:-}"
file_order="${AGENT_FILE_ORDER:-}"
unset AGENT_PEER_DONE AGENT_TOTAL_JOBS AGENT_FILE_ORDER
if [[ ! "$total_jobs" =~ ^[1-9][0-9]{0,5}$ ]]; then
  peer_done=''
  file_order=''
fi
INTEGRATION="$ROOT/agent/dev/integration"
LIST=0
MODE='affected'
SUITE=''
RUN_INTEGRATION=1
RESULTS_DIR=''
JOBS=''
FAIL_FAST=0
AFFECTED_BASE_ARGS=()
AFFECTED_REASON=''
AFFECTED_CASES=''
PREFLIGHT=0
STRICT=0
RELEASE=0

usage() {
  cat <<EOF
用法: bash agent/dev/testing/run.sh [--affected|--quick|--full] [--suite NAME] [--jobs N] [--fail-fast] [--no-integration] [--results-dir DIR] [--affected-base REF]

  无参数           按 Git 变更选择 Affected；干净树或无法映射时回退 --full
  --affected       显式 Affected
  --quick          quick 包套件及 ${REPOSITORY_QUICK[*]}
  --full           快速检查和所有常规包套件
  --preflight      仅核对 Full、依赖、架构及安装引用，可指定 --affected-base
  --print-plan     只列出标签与完整套件身份
  --list           列出场景模块或 Affected/Quick/Full 选集后退出
  --suite NAME     仅运行指定套件（短名、路径，或 integration / model-version / install / release / compatibility / repository / cutover / architecture）
  --jobs N         并行度，默认本机核数；1 为串行
  --fail-fast      出现失败后停止派发新套件，已在跑的结束后再汇总
  --no-integration 不跑 agent/dev/integration
  --results-dir DIR 写入套件日志、逐项退出码及总退出码（目录必须尚不存在）
  --affected-base REF  Affected 比较基线，默认 HEAD
  --strict         严格套件发现；无法识别的测试布局改为失败
  --release        汇总 Full、Integration、架构和隔离安装；任一必要项未通过则阻断
EOF
}

default_jobs() {
  sysctl -n hw.ncpu 2>/dev/null || getconf _NPROCESSORS_ONLN 2>/dev/null || printf '1'
}

parse_args() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
    --affected) MODE='affected'; shift ;;
    --strict) STRICT=1; shift ;;
    --release) RELEASE=1; shift ;;
    --preflight) PREFLIGHT=1; shift ;;
    --print-plan) LIST=2; shift ;;
    --list) LIST=1; shift ;;
    --quick) MODE='quick'; shift ;;
    --full) MODE='full'; shift ;;
    --suite)
      [[ $# -ge 2 ]] || test_fail "缺少 --suite 值"
      SUITE="$2"; shift 2 ;;
    --suite=*) SUITE="${1#*=}"; shift ;;
    --jobs)
      [[ $# -ge 2 && "$2" =~ ^[1-9][0-9]*$ ]] || test_fail "缺少或非法 --jobs 值"
      JOBS="$2"; shift 2 ;;
    --jobs=*)
      JOBS="${1#*=}"
      [[ "$JOBS" =~ ^[1-9][0-9]*$ ]] || test_fail "非法 --jobs 值"
      shift ;;
    --fail-fast) FAIL_FAST=1; shift ;;
    --affected-base)
      [[ $# -ge 2 && -n "$2" ]] || test_fail "缺少 --affected-base 值"
      AFFECTED_BASE_ARGS=(--base "$2"); shift 2 ;;
    --results-dir)
      [[ $# -ge 2 && -n "$2" ]] || test_fail "缺少 --results-dir 值"
      RESULTS_DIR="$2"; shift 2 ;;
    --no-integration) RUN_INTEGRATION=0; shift ;;
    -h|--help) usage; exit 0 ;;
    *) printf '未知参数: %s\n' "$1" >&2; usage; exit 1 ;;
    esac
  done
}

# The outer recorder owns log, even when dispatch selects the wrong suite.
record_identity() {
  if [[ "$MODE" == full && "${REPOSITORY_PREFLIGHT:-0}" == 1 ]]; then
    printf '%s\n' "$1" >>"$log.identity" || return 1
  fi
}

run_package() {
  record_identity "${!#}" || return 1
  "$PYTHON" -B "$ROOT/agent/dev/testing/discovery.py" "$ROOT" "$@"
}

run_integration() {
  record_identity integration || return 1
  local item failed=0
  local -a patterns
  read -ra patterns <<<"$1"
  for item in "${patterns[@]}"; do
    run_pattern "$item" || failed=1
  done
  return "$failed"
}

run_pattern() {
  local pattern="$1"
  if [[ "$LIST" == 1 ]]; then
    find "$INTEGRATION" -maxdepth 1 -type f -name "$pattern" | sed 's|.*/||;s/\.py$//' | sort
    return
  fi
  printf '\n########## suite: integration (%s) ##########\n' "$pattern"
  (
    local cwd
    cwd="$(mktemp -d "${TMPDIR:-/tmp}/integration-cwd.XXXXXX")"
    trap 'rm -rf "$cwd"' EXIT
    cd "$cwd"
    export PYTHONDONTWRITEBYTECODE=1
    export PYTHONPATH="$ROOT/agent:$ROOT/agent/dev/integration:$ROOT${PYTHONPATH:+:$PYTHONPATH}"
    local cases=''
    [[ -z "$RESULTS_DIR" ]] || cases="$(suite_log_path "${SUITE:-integration}").cases"
    test_run_unittest_dir "$ROOT/agent/dev/integration" "$pattern" -q "$cases"
  )
}

suite_log_path() {
  local label="$1"
  printf '%s/%s.log\n' "$SUITE_LOG_DIR" "${label//\//_}"
}

run_recorded() {
  local label="$1" code=0 start=${EPOCHREALTIME:-0}
  shift
  local log
  log="$(suite_log_path "$label")"
  ( "$@" ) >"$log" 2>&1 || code=$?
  printf '%s\t%d\t%s\t%s\t%s\n' "$label" "$code" "$log" "$start" "${EPOCHREALTIME:-0}" >>"$SUITE_STATUS_FILE"
  return "$code"
}

record_exit() {
  local code="$1"
  [[ -n "$RESULTS_DIR" ]] || return 0
  printf '%d\n' "$code" >"$RESULTS_DIR/exit-code" || exit 1
}

read_affected() {
  local line key value
  local output
  if ! output="$("$PYTHON" -B "$ROOT/agent/dev/testing/affected.py" --root "$ROOT" "${AFFECTED_BASE_ARGS[@]}" --repository "${REPOSITORY_QUICK[@]}")"; then
    return 1
  fi
  while IFS= read -r line; do
    key="${line%%=*}"
    value="${line#*=}"
    case "$key" in
    mode) MODE="$value" ;;
    reason) AFFECTED_REASON="$value" ;;
    suites) AFFECTED_SUITES="$value" ;;
    cases) AFFECTED_CASES="$value" ;;
    integration)
      if [[ "$RUN_INTEGRATION" == 1 ]]; then
        RUN_INTEGRATION="$value"
      fi
      ;;
    esac
  done <<<"$output"
  unset AFFECTED_LOCAL_GATE
}

print_summary() {
  local failed="$1"
  local line label code log
  printf '\n== agent/dev/testing 聚合结果 ==\n'
  if [[ -f "$SUITE_STATUS_FILE" ]]; then
    while IFS=$'\t' read -r label code log start end; do
      if [[ "$code" == 0 ]]; then
        printf '[PASS] %s\n' "$label"
      else
        printf '[FAIL] %s (exit %s)\n' "$label" "$code"
        if [[ -f "$log" ]]; then
          printf -- '----- %s -----\n' "$label"
          cat "$log"
        fi
      fi
    done < <(sort "$SUITE_STATUS_FILE")
  fi
  if [[ "$failed" -gt 0 ]]; then
    printf '失败套件数: %d\n' "$failed"
    return 1
  fi
  printf '[OK] 全部套件通过（mode=%s integration=%s jobs=%s）\n' "$MODE" "$RUN_INTEGRATION" "$TEST_JOBS"
}

launch_suite() {
  local name="$1"
  local log
  STARTED["$name"]=${EPOCHREALTIME:-0}
  log="$(suite_log_path "$name")"
  (
    export TEST_JOBS="$2"
    if [[ "$name" == integration ]]; then
      run_integration 'test_*.py'
    else
      dispatch "$name"
    fi
  ) >"$log" 2>&1 &
  SUITE_PIDS["$name"]=$!
}

reap_finished() {
  local name pid code
  for name in "${!SUITE_PIDS[@]}"; do
    pid="${SUITE_PIDS[$name]}"
    if ! kill -0 "$pid" 2>/dev/null; then
      code=0
      wait "$pid" || code=$?
      printf '%s\t%d\t%s\t%s\t%s\n' "$name" "$code" "$(suite_log_path "$name")" "${STARTED[$name]}" "${EPOCHREALTIME:-0}" >>"$SUITE_STATUS_FILE"
      unset 'SUITE_PIDS[$name]'
      if [[ "$code" -ne 0 ]]; then
        FAILED=$((FAILED + 1))
      fi
    fi
  done
}

run_selected_suites() {
  local -a suites=("$@")
  local name jobs
  jobs="$TEST_JOBS"
  declare -gA SUITE_PIDS=() STARTED=()
  FAILED=0
  if (( jobs <= 1 )) && [[ -z "$peer_done" ]]; then
    for name in "${suites[@]}"; do
      if [[ "$name" == integration ]]; then
        run_recorded integration run_integration 'test_*.py' || FAILED=$((FAILED + 1))
      else
        run_recorded "$name" dispatch "$name" || FAILED=$((FAILED + 1))
      fi
      if [[ "$FAIL_FAST" == 1 && "$FAILED" -gt 0 ]]; then
        break
      fi
    done
    return 0
  fi
  local slots=1
  if [[ -z "$peer_done" ]] && (( ${#suites[@]} < jobs )); then
    slots=$(( jobs / ${#suites[@]} ))
  fi
  for name in "${suites[@]}"; do
    while (( ${#SUITE_PIDS[@]} >= jobs )); do
      if [[ -n "$peer_done" && "$jobs" != "$total_jobs" ]]; then
        if [[ -f "$peer_done" ]]; then jobs="$total_jobs"; else sleep .02; fi
      else
        wait -n || true
      fi
      reap_finished
    done
    if [[ "$FAIL_FAST" == 1 && "$FAILED" -gt 0 ]]; then
      break
    fi
    launch_suite "$name" "$slots"
  done
  while (( ${#SUITE_PIDS[@]} > 0 )); do
    wait -n || true
    reap_finished
  done
}

dispatch() {
  local key="${IDENTITIES[$1]}"
  if [[ "$key" == affected-consumers && -n "$AFFECTED_CASES" ]]; then
    local SUITE="$key"
    run_integration "$AFFECTED_CASES"
  elif [[ "$key" == *:* ]]; then
    local cases=''
    if [[ -n "$RESULTS_DIR" || "$MODE" == full ]]; then
      cases="$(suite_log_path "$1").cases"
    fi
    TEST_CASE_DIR="$cases" PATH="$(dirname "$BASH5"):$PATH" run_package --suite "$key"
  else
    run_suite "$key"
  fi
}

plan_suites() {
  local -a strict=()
  (( STRICT == 1 )) && strict=(--strict)
  "$PYTHON" -B "$ROOT/agent/dev/testing/runner.py" "$MODE" "$1" "${strict[@]}" -- "${REPOSITORY_QUICK[@]}"
}

main() {
  # status.tsv requires numeric endpoints. Leave the diagnostic start empty
  # when the clock is missing so the zero placeholders cannot become a sample.
  local measurement_start="${EPOCHREALTIME:-}"
  parse_args "$@"
  if (( PREFLIGHT )); then
    [[ -z "$SUITE$RESULTS_DIR" && "$LIST" == 0 && "$RELEASE" == 0 ]] || test_fail "--preflight 需独立执行"
    MODE=full
    RUN_INTEGRATION=0
    STRICT=1
  fi
  if [[ "$LIST" == 0 && -n "$RESULTS_DIR" ]]; then
    mkdir -m 700 -- "$RESULTS_DIR" || exit 1
    printf '%s\n' '{"complete": false, "results": []}' >"$RESULTS_DIR/report.json"
    trap 'exit 143' TERM
    trap 'exit 130' INT
    trap 'record_exit "$?"' EXIT
    printf 'suite\texit_code\tlog\n' >"$RESULTS_DIR/results.tsv"
  fi

  if (( RELEASE && ! LIST )) && [[ -z "${RELEASE_EVIDENCE_ROOT:-}" ]]; then
    local -a prepare=(--prepare)
    release_env+=("AGENT_RELEASE_JOBS=$JOBS")
    (( ! FAIL_FAST )) || release_env+=("TEST_FAIL_FAST=1")
    [[ -z "$RESULTS_DIR" ]] || prepare+=(--out "$RESULTS_DIR/release.json")
    "${release_env[@]}" "$PYTHON" -B "$ROOT/agent/dev/testing/repository/release.py" "${prepare[@]}"
    return
  fi

  source "$ROOT/agent/dev/testing/repository/scenarios.sh"
  local pattern
  pattern="$(scenario_patterns "$SUITE")"
  if [[ "$SUITE" == affected-consumers ]]; then
    AFFECTED_LOCAL_GATE=1 read_affected || test_fail "消费方影响分析失败"
    [[ -n "$AFFECTED_CASES" && "$RUN_INTEGRATION" == 0 ]] || test_fail "消费方计划已变化"
    pattern="$AFFECTED_CASES"
  fi
  if [[ "$LIST" == 1 && -n "$SUITE" ]]; then
    [[ -n "$pattern" ]] || test_fail "--list 需要指定场景套件"
    run_integration "$pattern"
    return
  fi
  local allow_consumers="$RUN_INTEGRATION" ticket=0
  if [[ "${AFFECTED_LOCAL_GATE:-}" == 1 && -n "$RESULTS_DIR" && ${#AFFECTED_BASE_ARGS[@]} -gt 0 ]]; then
    if [[ "$SUITE" == integration ]]; then
      read_affected || test_fail "Integration 影响分析失败"
      [[ "$MODE" == affected && "$RUN_INTEGRATION" == 1 ]] || test_fail "Integration 影响范围已变化"
      ticket=1
    elif [[ -z "$SUITE" && "$MODE" == affected && "$RELEASE" == 0 ]]; then
      ticket=1
    fi
  fi
  local -a suites=()
  local s
  if [[ -n "$SUITE" ]]; then
    MODE='suite'
    suites=("$SUITE")
    RUN_INTEGRATION=0
  else
    if [[ "$MODE" == affected && "$RELEASE" == 0 ]]; then
      AFFECTED_SUITES=''
      if [[ ! -f "$ROOT/agent/dev/testing/affected.py" ]] || ! read_affected; then
        test_fail "Affected 影响分析失败"
      fi
      if [[ "$MODE" == full ]]; then
        [[ $LIST == 1 ]] || printf 'Affected 回退 --full（%s）\n' "${AFFECTED_REASON:-unknown}"
        suites=("${REPOSITORY_QUICK[@]}")
      else
        [[ $LIST == 1 ]] || printf 'Affected 套件: %s\n' "$AFFECTED_SUITES"
        # shellcheck disable=SC2206
        suites=($AFFECTED_SUITES)
      fi
    else
      suites=("${REPOSITORY_QUICK[@]}")
    fi
    if [[ "$RUN_INTEGRATION" == 1 ]]; then
      suites+=(integration)
    elif [[ -n "$AFFECTED_CASES" && "$allow_consumers" == 1 ]]; then
      suites+=(affected-consumers)
    fi
  fi

  local plan label identity
  declare -gA IDENTITIES=()
  if (( RELEASE == 1 )); then
    suites=("${REPOSITORY_QUICK[@]}")
  fi
  plan="$(plan_suites "${suites[*]}")"
  local -a check=("$PYTHON" -B "$ROOT/agent/dev/testing/preflight.py" "$ROOT")
  local -a required=("${REPOSITORY_QUICK[@]}")
  local project="${REPOSITORY_PREFLIGHT:-0}"
  if [[ "$MODE" == full && "$LIST" != 1 && ( "$project" == 1 || "$PREFLIGHT" == 1 ) ]]; then
    check+=(--project)
    if (( RUN_INTEGRATION && ! RELEASE )); then
      required+=(integration)
      check+=(--integration)
    fi
    check+=(--repository "${required[@]}")
    local -a extra=(--plan-only)
    if (( PREFLIGHT || LIST == 0 )); then
      extra=(--consumers "${AFFECTED_BASE_ARGS[@]}")
    fi
    REPOSITORY_PREFLIGHT="${REPOSITORY_PREFLIGHT:-custom}" "${check[@]}" "${extra[@]}" <<<"$plan"
    if (( PREFLIGHT )); then return 0; fi
  elif [[ "$LIST" == 0 && "$project" == 1 &&
          ( "$SUITE" == integration || "$RUN_INTEGRATION" == 1 ) &&
          "$ticket" == 0 ]]; then
    # A standalone integration run has no Full plan. Check it without dispatching Full.
    local full_plan
    full_plan="$(MODE=full STRICT=1 plan_suites "${required[*]}")"
    "${check[@]}" --project --consumers "${AFFECTED_BASE_ARGS[@]}" \
      --repository "${required[@]}" <<<"$full_plan"
  fi
  if [[ "$LIST" == 2 ]]; then
    printf '%s\n' "$plan"
    return
  fi
  if [[ "$LIST" == 1 ]]; then
    awk 'NF && $1 != "affected-consumers" {print $1}' <<<"$plan"
    if [[ " ${suites[*]} " == *" affected-consumers "* ]]; then
      for pattern in $AFFECTED_CASES; do
        printf '%s\n' "${pattern%.py}"
      done
    fi
    return
  fi
  # Gate dispatches release children without command-line scheduling flags.
  if [[ -z "$JOBS" && "${AGENT_RELEASE_JOBS:-}" =~ ^[1-9][0-9]*$ ]]; then
    JOBS="$AGENT_RELEASE_JOBS"
  fi
  if [[ -n "${AGENT_RELEASE_JOBS+x}" && "${TEST_FAIL_FAST:-}" == 1 ]]; then FAIL_FAST=1; fi
  unset AGENT_RELEASE_JOBS
  if [[ -z "$JOBS" && "${TEST_JOBS:-}" =~ ^[1-9][0-9]*$ ]]; then JOBS="$TEST_JOBS"; fi
  [[ -n "$JOBS" ]] || JOBS="$(default_jobs)"
  TEST_JOBS="$JOBS"
  export TEST_JOBS
  [[ "$FAIL_FAST" == 1 ]] && export TEST_FAIL_FAST=1

  SUITE_LOG_DIR="$(mktemp -d "${TMPDIR:-/tmp}/suite-logs.XXXXXX")"
  export HYPOTHESIS_STORAGE_DIRECTORY="$SUITE_LOG_DIR/hypothesis"
  export PYTEST_ADDOPTS="-p no:cacheprovider ${PYTEST_ADDOPTS:-}"
  SUITE_STATUS_FILE="$SUITE_LOG_DIR/status.tsv"
  : >"$SUITE_STATUS_FILE"

  printf '%s\n' "$plan" >"$SUITE_LOG_DIR/plan"
  suites=()
  while read -r label identity; do
    [[ -n "$label" ]] || continue
    IDENTITIES["$label"]="$identity"
    suites+=("$label")
  done <<<"$plan"

  if [[ -n "$SUITE" ]]; then
    if [[ -n "$pattern" ]]; then
      run_recorded "$SUITE" run_integration "$pattern" || true
    else
      run_recorded "$SUITE" dispatch "$SUITE" || true
    fi
    FAILED=0
    if awk -F'\t' '$2 != 0 { exit 1 }' "$SUITE_STATUS_FILE"; then
      FAILED=0
    else
      FAILED=1
    fi
  else
    run_selected_suites "${suites[@]}"
  fi

  if [[ -z "$SUITE" && "$RUN_INTEGRATION" == 0 ]]; then
    printf '未执行范围：integration（agent/dev/integration/test_*.py）\n'
    [[ "$MODE" == full ]] || printf 'integration integration\n' >>"$SUITE_LOG_DIR/plan"
  fi
  if [[ "$MODE" == full && "$project" == 1 ]]; then
    "${check[@]}" --received "$SUITE_LOG_DIR" <<<"$plan" || return 1
  fi
  "$PYTHON" -B "$ROOT/agent/dev/testing/reporting.py" "$RESULTS_DIR" "$SUITE_LOG_DIR" "$measurement_start"

  local rc=0 release
  if (( RELEASE == 1 )); then
    release="${RELEASE_EVIDENCE_ROOT:-}"
    [[ -n "$release" ]] || release="$SUITE_LOG_DIR/release-evidence"
    mkdir -p "$release"
    if [[ -n "$RESULTS_DIR" ]]; then
      "${release_env[@]}" "$PYTHON" -B "$ROOT/agent/dev/testing/repository/release.py" "$release" \
        --round-id "${TEST_ROUND_ID:-}" --baseline "${TEST_BASELINE:-}" \
        --out "$RESULTS_DIR/release.json" || rc=1
      "$PYTHON" -B - "$RESULTS_DIR/report.json" "$RESULTS_DIR/release.json" <<'PY'
import json
import sys
from pathlib import Path
path = Path(sys.argv[1])
report = json.loads(path.read_text(encoding="utf-8"))
report["release"] = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
report["release_allowed"] = report["release"]["release_allowed"]
path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
PY
    else
      "${release_env[@]}" "$PYTHON" -B "$ROOT/agent/dev/testing/repository/release.py" "$release" \
        --round-id "${TEST_ROUND_ID:-}" --baseline "${TEST_BASELINE:-}" || rc=1
    fi
    (( rc == 0 )) || printf 'Full、Integration、架构或隔离安装检查未通过；发行不放行\n'
  fi
  print_summary "$FAILED" || rc=1
  rm -rf "$SUITE_LOG_DIR"
  exit "$rc"
}

main "$@"
