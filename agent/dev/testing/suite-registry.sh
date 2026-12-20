# 套件注册表 SSOT（由 agent/dev/testing/run.sh 与兼容入口共同 source）
# 调用方须先设定 META_ROOT，并 source foundation bash.sh 与 test-core.sh。

# 单注册表：短名 | 相对仓库根的 runner | 最小运行模式（quick 也加入 full）。
SUITE_REGISTRY=(
  'bash-guard|agent/dev/testing/bash-guard/run.sh|quick'
  'shared-config|agent/dev/testing/shared-config/run.sh|quick'
  'shared-io|agent/dev/testing/shared-io/run.sh|quick'
  'shared-runtime|agent/dev/testing/shared-runtime/run.sh|quick'
  'test-core|agent/dev/testing/test-core/run.sh|quick'
  'kb-publish|unittest:agent/skills/kb-publish|quick'
  'forbidden-file-refs|agent/dev/testing/forbidden-file-refs/run.sh|quick'
  'link-reachable|agent/dev/testing/link-reachable/run.sh|quick'
  'knowledge-validation|agent/dev/testing/knowledge-validation/run.sh|quick'
  'federation-write|agent/dev/testing/federation-write/run.sh|quick'
  'kb-link|unittest:agent/skills/kb-link|quick'
  'kn-ontology|unittest:agent/skills/kn-ontology|quick'
  'agent-install|cases:agent/skills/agent-install|quick'
  'bootstrap|agent/dev/testing/bootstrap/run.sh|quick'
  'kn-agent|unittest:agent/skills/kn-agent|quick'
  'kb-install|unittest:agent/skills/kb-install|full'
  'kb-upgrade|unittest:agent/skills/kb-upgrade|full'
  'kn-index|unittest:agent/skills/kn-index|full'
  'sdx-analysis|unittest:agent/skills/sdx-analysis|full'
  'sdx-feature|unittest:agent/skills/sdx-feature|full'
  'sdx-prd|unittest:agent/skills/sdx-prd|full'
  'sdx-architecture|unittest:agent/skills/sdx-architecture|full'
  'sdx-function-spec|unittest:agent/skills/sdx-function-spec|full'
  'sdx-design|unittest:agent/skills/sdx-design|full'
  'sdx-test|unittest:agent/skills/sdx-test|full'
  'sdx-solution|unittest:agent/skills/sdx-solution|full'
  'sdx-domain-division|unittest:agent/skills/sdx-domain-division|full'
  'sdx-decision|unittest:agent/skills/sdx-decision|full'
  'sdx-review|unittest:agent/skills/sdx-review|full'
  'sdx-architecture-asd|agent/modules/sdx/architecture/tests/test_validate_asd.sh|full'
  'sdx-function-spec-validate|agent/modules/sdx/architecture/tests/test_validate_function.sh|full'
  'sdx-design-validate|agent/modules/sdx/design/tests/test_validate_dsd.sh|full'
  'sdx-test-validate|agent/modules/sdx/testing/tests/test_validate_tdd.sh|full'
  'sdx-analysis-validate|agent/modules/sdx/analysis/tests/test_validate_analysis.sh|full'
  'sdx-solution-validate|agent/modules/sdx/solution/tests/test_validate_solution.sh|full'
  'sdx-feature-validate|unittest:agent/modules/sdx/feature|full'
  'sdx-prd-validate|unittest:agent/modules/sdx/prd|full'
  'sdx-domains-validate|unittest:agent/modules/sdx/domains|full'
  'kn-archive|unittest:agent/skills/kn-archive|full'
  'kn-build|unittest:agent/skills/kn-build|full'
  'kn-distill|unittest:agent/skills/kn-distill|full'
  'doc-merge|unittest:agent/skills/doc-merge|full'
  'doc-revise|unittest:agent/skills/doc-revise|full'
  'doc-simplify|unittest:agent/skills/doc-simplify|full'
  'kn-tag|unittest:agent/skills/kn-tag|full'
  'agent-upgrade|unittest:agent/skills/agent-upgrade|full'
  'agent-repair|unittest:agent/skills/agent-repair|full'
  'agent-remove|unittest:agent/skills/agent-remove|full'
  'agent-publish|unittest:agent/skills/agent-publish|full'
  'kb-reset|unittest:agent/skills/kb-reset|full'
  'kn-extract|unittest:agent/skills/kn-extract|full'
  'kn-review|unittest:agent/skills/kn-review|full'
  'doc-review|unittest:agent/skills/doc-review|full'
  'evaluation-routing|unittest:agent/dev/evaluation|explicit'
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

run_suite() {
  local name="${1:?suite name is required}"
  local runner runner_rel skill_dir
  local test_root="${SUITE_TEST_ROOT:-$META_ROOT/agent/dev/testing}"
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
        test_run_unittest_dir tests 'test_*.py' -v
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
        "${PYTHON:-${TEST_PYTHON:-python3}}" -B -c 'import pytest, hypothesis, yaml' || {
          echo '[ERROR] kn-tag tests require pytest, hypothesis and PyYAML' >&2
          exit 1
        }
        TEST_TMP="$(mktemp -d)"
        trap 'rm -rf "$TEST_TMP"' EXIT
        export HYPOTHESIS_STORAGE_DIRECTORY="$TEST_TMP/hypothesis"
        "${PYTHON:-${TEST_PYTHON:-python3}}" -B -m pytest -p no:cacheprovider "$pytest_dir"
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
    runner="$test_root/$name/run.sh"
  fi
  [[ -f "$runner" ]] || test_fail "未找到套件 runner: $runner"
  printf '\n'
  printf '########## suite: %s ##########\n' "$name"
  (cd "$META_ROOT" && "$(test_bash5_command)" "$runner")
}
