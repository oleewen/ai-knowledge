#!/usr/bin/env bash
set -euo pipefail

TEST_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
META_ROOT="$(cd "$TEST_ROOT/../../.." && pwd)"
source "$META_ROOT/agent/scripts/lib/bash.sh"
source "$META_ROOT/agent/scripts/test-core.sh"
export PYTHONDONTWRITEBYTECODE=1

# 单注册表：短名 | 相对仓库根的 runner | 最小运行模式（quick 也加入 full）。
SUITE_REGISTRY=(
  'bash-guard|agent/scripts/tests/bash-guard/run.sh|quick'
  'shared-config|agent/scripts/tests/shared-config/run.sh|quick'
  'shared-io|agent/scripts/tests/shared-io/run.sh|quick'
  'shared-runtime|agent/scripts/tests/shared-runtime/run.sh|quick'
  'test-core|agent/scripts/tests/test-core/run.sh|quick'
  'docs-publish|agent/skills/docs-publish/tests/run.sh|quick'
  'forbidden-file-refs|agent/scripts/tests/forbidden-file-refs/run.sh|quick'
  'link-reachable|agent/scripts/tests/link-reachable/run.sh|quick'
  'knowledge-validation|agent/scripts/tests/knowledge-validation/run.sh|quick'
  'federation-write|agent/scripts/tests/federation-write/run.sh|quick'
  'knowledge-evidence|agent/scripts/tests/knowledge-evidence/run.sh|quick'
  'docs-link|cases:agent/skills/docs-link|quick'
  'okf|agent/scripts/tests/okf/run.sh|quick'
  'docs-okf|okf-tests:agent/skills/docs-okf|quick'
  'agent-install|cases:agent/skills/agent-install|quick'
  'bootstrap|agent/scripts/tests/bootstrap/run.sh|quick'
  'docs-install|cases:agent/skills/docs-install|full'
  'docs-agent|agent/skills/docs-agent/tests/test-validate-guide.sh|full'
  'docs-upgrade|agent/skills/docs-upgrade/tests/run.sh|full'
  'docs-indexing|agent/skills/docs-indexing/tests/run.sh|full'
  'sdx-analysis|agent/skills/sdx-analysis/tests/test_validate_analysis.sh|full'
  'sdx-feature|unittest:agent/skills/sdx-feature|full'
  'sdx-prd|unittest:agent/skills/sdx-prd|full'
  'sdx-architect|agent/skills/sdx-architect/tests/test_validate_asd.sh|full'
  'sdx-design|agent/skills/sdx-design/tests/test_validate_dsd.sh|full'
  'sdx-test|agent/skills/sdx-test/tests/test_validate_tdd.sh|full'
  'sdx-solution|agent/skills/sdx-solution/tests/test_validate_solution.sh|full'
  'sdx-domains|unittest:agent/skills/sdx-domains|full'
  'docs-archive|unittest:agent/skills/docs-archive|full'
  'docs-build|unittest:agent/skills/docs-build|full'
  'docs-distill|unittest:agent/skills/docs-distill|full'
  'docs-merge|unittest:agent/skills/docs-merge|full'
  'docs-revise|unittest:agent/skills/docs-revise|full'
  'docs-simplify|unittest:agent/skills/docs-simplify|full'
  'docs-tag|pytest:agent/skills/docs-tag/tests|full'
  'docs-okf-browser|agent/skills/docs-okf/tests/run-browser.sh|explicit'
)

QUICK_SUITES=()
FULL_SUITES=()
for suite_entry in "${SUITE_REGISTRY[@]}"; do
  IFS='|' read -r suite_name suite_path suite_mode <<<"$suite_entry"
  [[ "$suite_mode" == explicit ]] || FULL_SUITES+=("$suite_name")
  [[ "$suite_mode" != quick ]] || QUICK_SUITES+=("$suite_name")
done
unset suite_entry suite_name suite_path suite_mode

# 短名解析使用同一注册表；含路径者仍按仓库根解析。
suite_runner() {
  local entry name runner mode
  for entry in "${SUITE_REGISTRY[@]}"; do
    IFS='|' read -r name runner mode <<<"$entry"
    if [[ "$name" == "$1" ]]; then
      printf '%s\n' "$runner"
      return 0
    fi
  done
  return 1
}

MODE='quick'
SUITE=''

usage() {
  cat <<EOF
用法: bash agent/scripts/tests/run.sh [--quick|--full] [--suite NAME]

  --quick（默认）  ${QUICK_SUITES[*]}
  --full           ${FULL_SUITES[*]}
  --suite NAME     仅运行指定套件（短名或 agent/.../run.sh）
  显式可选套件     docs-okf-browser（需既有 Node/Playwright/浏览器及匹配 SRI 的资产）
EOF
}

parse_args() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
    --quick) MODE='quick'; shift ;;
    --full)  MODE='full'; shift ;;
    --suite)
      [[ $# -ge 2 ]] || test_fail "缺少 --suite 值"
      SUITE="$2"; shift 2 ;;
    --suite=*) SUITE="${1#*=}"; shift ;;
    -h|--help) usage; exit 0 ;;
    *) printf '未知参数: %s\n' "$1" >&2; usage; exit 1 ;;
    esac
  done
}

run_suite() {
  local name="${1:?suite name is required}"
  local runner runner_rel skill_dir
  if runner_rel="$(suite_runner "$name")"; then
    if [[ "$runner_rel" == unittest:* ]]; then
      skill_dir="$META_ROOT/${runner_rel#unittest:}"
      [[ -d "$skill_dir/tests" ]] || test_fail "未找到 unittest 套件目录: $skill_dir/tests"
      printf '\n'
      printf '########## suite: %s ##########\n' "$name"
      (
        cd "$skill_dir"
        export PYTHONDONTWRITEBYTECODE=1
        export PATH="$(dirname "$(test_bash5_command)"):$PATH"
        python3 -B -m unittest discover -s tests -v
      )
      return
    fi
    if [[ "$runner_rel" == pytest:* ]]; then
      local pytest_dir="$META_ROOT/${runner_rel#pytest:}"
      [[ -d "$pytest_dir" ]] || test_fail "未找到 pytest 套件目录: $pytest_dir"
      printf '\n'
      printf '########## suite: %s ##########\n' "$name"
      (
        export PYTHONDONTWRITEBYTECODE=1
        python3 -B -c 'import pytest, hypothesis, yaml' || {
          echo '[ERROR] docs-tag tests require pytest, hypothesis and PyYAML' >&2
          exit 1
        }
        TEST_TMP="$(mktemp -d)"
        trap 'rm -rf "$TEST_TMP"' EXIT
        export HYPOTHESIS_STORAGE_DIRECTORY="$TEST_TMP/hypothesis"
        python3 -B -m pytest -p no:cacheprovider "$pytest_dir"
      )
      return
    fi
    if [[ "$runner_rel" == okf-tests:* ]]; then
      local okf_skill="$META_ROOT/${runner_rel#okf-tests:}"
      local okf_tests="$okf_skill/tests"
      local okf_cases="$okf_tests/cases"
      [[ -d "$okf_cases" ]] || test_fail "未找到 docs-okf cases: $okf_cases"
      printf '\n'
      printf '########## suite: %s ##########\n' "$name"
      (
        local bash5 case_file
        bash5="$(test_bash5_command)"
        export BASH="$bash5"
        export PYTHONDONTWRITEBYTECODE=1
        shopt -s nullglob
        local -a cases=( "$okf_cases"/*.sh )
        shopt -u nullglob
        ((${#cases[@]})) || test_fail "docs-okf cases 为空: $okf_cases"
        local IFS=$'\n'
        local -a sorted=( $(printf '%s\n' "${cases[@]}" | sort) )
        unset IFS
        for case_file in "${sorted[@]}"; do
          printf '>>> %s\n' "$(basename "$case_file")"
          "$bash5" "$case_file"
        done
        python3 -B "$okf_tests/test_entrypoints.py"
        python3 -B "$okf_tests/test_validation.py"
        python3 -B "$okf_tests/test_artifact_safety.py"
        python3 -B "$okf_tests/test_visualize_security.py"
        echo "[OK] docs-okf tests passed"
      )
      return
    fi
    if [[ "$runner_rel" == cases:* ]]; then
      local cases_skill="$META_ROOT/${runner_rel#cases:}"
      local cases_dir="$cases_skill/tests/cases"
      [[ -d "$cases_dir" ]] || test_fail "未找到 cases 目录: $cases_dir"
      printf '\n'
      printf '########## suite: %s ##########\n' "$name"
      (
        local bash5
        bash5="$(test_bash5_command)"
        export BASH="$bash5"
        local -a case_files=()
        while IFS= read -r case_file; do case_files+=("$case_file"); done < <(test_collect_case_scripts "$cases_dir")
        test_run_case_suite "$name 测试" "$bash5" "${case_files[@]}"
      )
      return
    fi
    runner="$META_ROOT/$runner_rel"
  elif [[ "$name" == */* ]]; then
    runner="$META_ROOT/$name"
  else
    runner="$TEST_ROOT/$name/run.sh"
  fi
  [[ -f "$runner" ]] || test_fail "未找到套件 runner: $runner"
  printf '\n'
  printf '########## suite: %s ##########\n' "$name"
  (cd "$META_ROOT" && "$(test_bash5_command)" "$runner")
}

main() {
  parse_args "$@"

  if [[ -n "$SUITE" ]]; then
    run_suite "$SUITE"
    exit $?
  fi

  local -a suites=()
  local failed=0
  local s

  if [[ "$MODE" == 'full' ]]; then
    suites=("${FULL_SUITES[@]}")
  else
    suites=("${QUICK_SUITES[@]}")
  fi

  for s in "${suites[@]}"; do
    run_suite "$s" || failed=$((failed + 1))
  done

  printf '\n'
  printf '== agent/scripts/tests 聚合结果 ==\n'
  if [[ "$failed" -gt 0 ]]; then
    printf '失败套件数: %d\n' "$failed"
    exit 1
  fi
  printf '[OK] 全部套件通过（mode=%s）\n' "$MODE"
}

main "$@"
