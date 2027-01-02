#!/usr/bin/env bash
# 用例收集与套件执行；由 test-core.sh 加载。

test_collect_case_scripts() {
  local case_dir="${1:?case_dir is required}"
  local -a cases=()

  [[ -d "$case_dir" ]] || test_fail "未找到测试目录: $case_dir"
  local file
  while IFS= read -r file; do
    cases+=("$file")
  done < <(find "$case_dir" -maxdepth 1 -type f -name '*.sh' | sort)
  ((${#cases[@]} > 0)) || test_fail "未发现测试用例: $case_dir"
  printf '%s\n' "${cases[@]}"
}

test_bash5_command() {
  local candidate
  for candidate in "${BASH5:-}" "${TEST_BASH5:-}" "${BASH:-}" /opt/homebrew/bin/bash /usr/local/bin/bash "$(command -v bash 2>/dev/null || true)"; do
    [[ -n "$candidate" ]] || continue
    candidate="$(command -v "$candidate" 2>/dev/null)" || continue
    [[ -x "$candidate" ]] || continue
    "$candidate" -c '((BASH_VERSINFO[0] >= 5))' >/dev/null 2>&1 || continue
    printf '%s\n' "$candidate"
    return 0
  done
  return 1
}

test_python_command() {
  local candidate
  for candidate in "${TEST_PYTHON:-}" "${KNOWLEDGE_PYTHON:-}" /opt/homebrew/bin/python3.12 /opt/homebrew/bin/python3.13 /usr/bin/python3 "$(command -v python3 2>/dev/null || true)"; do
    [[ -n "$candidate" ]] || continue
    candidate="$(command -v "$candidate" 2>/dev/null)" || continue
    [[ -x "$candidate" ]] || continue
    if "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1; then
      printf '%s\n' "$candidate"
      return 0
    fi
  done
  return 1
}

test_job_count() {
  local n="${TEST_JOBS:-}"
  if [[ -z "$n" ]]; then
    n="$(sysctl -n hw.ncpu 2>/dev/null || getconf _NPROCESSORS_ONLN 2>/dev/null || printf '1')"
  fi
  [[ "$n" =~ ^[1-9][0-9]*$ ]] || n=1
  printf '%s\n' "$n"
}

test_running_jobs() {
  local count=0 pid
  for pid in $(jobs -rp); do
    [[ -n "$pid" ]] || continue
    ((++count))
  done
  printf '%s\n' "$count"
}

test_run_unittest_dir() {
  local dir="${1:?dir is required}"
  local pattern="${2:-test_*.py}"
  local verbose="${3:-}"
  local python jobs file failed=0
  local -a files=() extra=() entry=(-m unittest)
  if [[ -n "${4:-}" ]]; then
    entry=("$(dirname "${BASH_SOURCE[0]}")/../case_runner.py" "$4")
  fi
  python="${PYTHON:-${TEST_PYTHON:-python3}}"
  jobs="$(test_job_count)"
  [[ "$verbose" == -v ]] && extra+=(-v)
  [[ "$verbose" == -q ]] && extra+=(-q)
  while IFS= read -r file; do
    files+=("$file")
  done < <(find "$dir" -maxdepth 1 -type f -name "$pattern" | sort)
  ((${#files[@]} > 0)) || test_fail "未发现 unittest: $dir/$pattern"
  if [[ -n "${file_order:-}" ]]; then
    local priority
    local -a ordered=()
    while IFS= read -r priority; do
      for file in "${!files[@]}"; do
        if [[ "${files[file]##*/}" == "$priority" ]]; then
          ordered+=("${files[file]}")
          unset 'files[file]'
          break
        fi
      done
    done <<<"$file_order"
    files=("${ordered[@]}" "${files[@]}")
  fi
  if [[ -z "${peer_done:-}" ]] && (( jobs <= 1 || ${#files[@]} == 1 )); then
    TEST_JOBS=1 "$python" -B "${entry[@]}" discover -s "$dir" -p "$pattern" "${extra[@]}"
    return
  fi
  local tmpdir start
  tmpdir="$(mktemp -d "${TMPDIR:-/tmp}/unittest-dir.XXXXXX")"
  for file in "${files[@]}"; do
    while (( $(test_running_jobs) >= jobs )); do
      if [[ -n "${peer_done:-}" && "$jobs" != "$total_jobs" ]]; then
        if [[ -f "$peer_done" ]]; then jobs="$total_jobs"; else sleep .02; fi
      else
        wait -n || true
      fi
    done
    start="${EPOCHREALTIME:-0}"
    (
      if TEST_JOBS=1 "$python" -B "${entry[@]}" discover -s "$dir" -p "$(basename "$file")" "${extra[@]}" \
        >"$tmpdir/$(basename "$file").log" 2>&1; then
        printf '0\n' >"$tmpdir/$(basename "$file").code"
      else
        printf '1\n' >"$tmpdir/$(basename "$file").code"
      fi
      if [[ -n "${SUITE_LOG_DIR:-}" ]]; then
        printf '%s\t%s\t%s\t%s\n' "${file##*/}" "$jobs" "$start" "${EPOCHREALTIME:-0}" \
          >>"$SUITE_LOG_DIR/files.tsv" || true
      fi
    ) &
  done
  wait
  for file in "${files[@]}"; do
    cat "$tmpdir/$(basename "$file").log"
    [[ "$(cat "$tmpdir/$(basename "$file").code")" == 0 ]] || failed=1
  done
  rm -rf "$tmpdir"
  return "$failed"
}

test_run_case_suite() {
  local title="${1:?title is required}"
  local runner_bin="${2:-}"
  shift
  if (($# > 0)); then
    shift
  fi

  local -a cases=("$@")
  ((${#cases[@]} > 0)) || test_fail "未提供测试用例: $title"
  if [[ -z "$runner_bin" ]]; then
    runner_bin="$(test_bash5_command)" || test_fail "未找到 Bash 5+ 运行器"
  fi
  local total=0 passed=0 failed=0
  local case_file case_name jobs
  jobs="$(test_job_count)"

  printf '== %s ==\n' "$title"

  if (( jobs <= 1 )); then
    for case_file in "${cases[@]}"; do
      ((++total))
      case_name="$(basename "$case_file")"
      printf '\n[%d/%d] %s\n' "$total" "${#cases[@]}" "$case_name"
      if TEST_JOBS=1 "$runner_bin" "$case_file" </dev/null; then
        ((++passed))
      else
        ((++failed))
      fi
    done
  else
    local tmpdir case_log
    tmpdir="$(mktemp -d "${TMPDIR:-/tmp}/case-suite.XXXXXX")"
    for case_file in "${cases[@]}"; do
      ((++total))
      case_name="$(basename "$case_file")"
      while (( $(test_running_jobs) >= jobs )); do
        wait -n || true
      done
      if [[ "${TEST_FAIL_FAST:-0}" == 1 && "$failed" -gt 0 ]]; then
        break
      fi
      case_log="$tmpdir/$case_name"
      (
        if TEST_JOBS=1 "$runner_bin" "$case_file" </dev/null >"$case_log.out" 2>&1; then
          printf 'pass\n' >"$case_log.status"
        else
          printf 'fail\n' >"$case_log.status"
        fi
      ) &
    done
    wait
    local status
    for case_file in "${cases[@]}"; do
      case_name="$(basename "$case_file")"
      case_log="$tmpdir/$case_name"
      [[ -f "$case_log.status" ]] || continue
      status="$(cat "$case_log.status")"
      printf '\n== %s ==\n' "$case_name"
      cat "$case_log.out"
      if [[ "$status" == pass ]]; then
        ((++passed))
      else
        ((++failed))
      fi
    done
    rm -rf "$tmpdir"
    total=$((passed + failed))
  fi

  printf '\n== 测试结果 ==\n'
  printf '总计: %d, 通过: %d, 失败: %d\n' "$total" "$passed" "$failed"

  [[ "$failed" -eq 0 ]]
}
