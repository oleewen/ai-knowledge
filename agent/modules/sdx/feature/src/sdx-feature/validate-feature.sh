#!/usr/bin/env bash
set -euo pipefail

# FEATURE 结构校验入口；只读，不承担业务语义或用户确认门禁。
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_AGENT_HOME="$SCRIPT_DIR"
_sdx_agent_home_has_docsconfig() {
  local home="${1:?}"
  [[ -f "$home/modules/core/foundation/scripts/lib/docsconfig.sh" || -f "$home/scripts/lib/docsconfig.sh" ]]
}
_sdx_lib() {
  local home="${1:?}" name="${2:?}"
  if [[ -f "$home/modules/core/foundation/scripts/lib/$name" ]]; then
    printf '%s\n' "$home/modules/core/foundation/scripts/lib/$name"
  else
    printf '%s\n' "$home/scripts/lib/$name"
  fi
}

_sdx_find_agent_home() {
  local home="$SCRIPT_DIR" parent
  while ! _sdx_agent_home_has_docsconfig "$home"; do
    parent="$(dirname "$home")"
    if [[ "$parent" == "$home" ]]; then
      return 1
    fi
    home="$parent"
  done
  printf '%s\n' "$home"
}

usage() {
  cat <<'USAGE'
用法: validate-feature.sh [--file <path>] [--strict]

  --file <path>  只检查指定文件；相对路径按当前目录解析，无需 .docsconfig
  --strict       内容警告也返回非零；默认仅读取/格式错误返回非零
  -h, --help     显示帮助

未指定 --file 时，从当前目录向上读取 .docsconfig，扫描 DOC_DIR/features/。
依赖 Bash 5+、Python 3 标准库。仅校验结构与可机械检查内容，不检查业务语义或用户确认。
USAGE
}

fail_usage() {
  printf '[ERROR] %s\n' "$1" >&2
  usage >&2
  exit 2
}

TARGET_FILE=''
STRICT=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --file)
      [[ $# -ge 2 && -n "$2" && "$2" != --* ]] || fail_usage '缺少 --file 路径'
      [[ -z "$TARGET_FILE" ]] || fail_usage '--file 不可重复'
      TARGET_FILE="$2"
      shift 2
      ;;
    --file=*)
      [[ -z "$TARGET_FILE" ]] || fail_usage '--file 不可重复'
      TARGET_FILE="${1#*=}"
      [[ -n "$TARGET_FILE" ]] || fail_usage '缺少 --file 路径'
      shift
      ;;
    --strict) STRICT=(--strict); shift ;;
    -h|--help) usage; exit 0 ;;
    *) fail_usage "未知参数: $1" ;;
  esac
done

if _AGENT_HOME="$(_sdx_find_agent_home)"; then
  # shellcheck source=../../../scripts/lib/bash.sh
  source "$(_sdx_lib "$_AGENT_HOME" "bash.sh")"
  _py="$(resolve_python3)" || {
    printf '[ERROR] 未找到 Python 3，无法执行 FEATURE 结构校验。\n' >&2
    exit 1
  }
elif [[ -n "$TARGET_FILE" ]]; then
  _py="$(command -v python3 || true)"
  if [[ -z "$_py" ]]; then
    printf '[ERROR] 未找到 Python 3，无法执行 FEATURE 结构校验。\n' >&2
    exit 1
  fi
else
  printf '[ERROR] 未找到 Agent 根\n' >&2
  exit 1
fi

if [[ -n "$TARGET_FILE" ]]; then
  exec "$_py" -B "$SCRIPT_DIR/validate_feature.py" "${STRICT[@]}" --file "$TARGET_FILE"
fi

# shellcheck source=../../../scripts/lib/docsconfig.sh
source "$(_sdx_lib "$_AGENT_HOME" "docsconfig.sh")"
docsconfig_bootstrap_validate
exec "$_py" -B "$SCRIPT_DIR/validate_feature.py" "${STRICT[@]}" --scan "$(docsconfig_doc_abs)/features"
