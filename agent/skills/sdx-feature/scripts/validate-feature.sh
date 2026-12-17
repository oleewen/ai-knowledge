#!/usr/bin/env bash
# 技能入口：仓库内转调模块实现。安装副本没有 modules 时，继续执行下方随技能复制的实现。
set -euo pipefail
_sdx_here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_sdx_relative="modules/sdx/feature/src/sdx-feature/validate-feature.sh"
_sdx_dir="$_sdx_here"
while true; do
  if [[ -f "$_sdx_dir/$_sdx_relative" ]]; then
    exec "$BASH" "$_sdx_dir/$_sdx_relative" "$@"
  fi
  _sdx_parent="$(dirname "$_sdx_dir")"
  [[ "$_sdx_parent" == "$_sdx_dir" ]] && break
  _sdx_dir="$_sdx_parent"
done
unset _sdx_here _sdx_relative _sdx_dir _sdx_parent

#!/usr/bin/env bash
set -euo pipefail

# FEATURE 结构校验入口；只读，不承担业务语义或用户确认门禁。
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_AGENT_HOME="$(cd "$SCRIPT_DIR/../../.." && pwd)"
if [[ -f "$_AGENT_HOME/modules/core/foundation/scripts/lib/bash.sh" ]]; then
  _BASH_LIB="$_AGENT_HOME/modules/core/foundation/scripts/lib/bash.sh"
elif [[ -f "$_AGENT_HOME/scripts/lib/bash.sh" ]]; then
  _BASH_LIB="$_AGENT_HOME/scripts/lib/bash.sh"
else
  _BASH_LIB=""
fi
if [[ -n "$_BASH_LIB" ]]; then
  # shellcheck disable=SC1090
  source "$_BASH_LIB"
fi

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

if [[ -f "$_BASH_LIB" ]]; then
  _py="$(resolve_python3)" || {
    printf '[ERROR] 未找到 Python 3，无法执行 FEATURE 结构校验。\n' >&2
    exit 1
  }
else
  _py="$(command -v python3 || true)"
  [[ -n "$_py" ]] || _py="$(command -v python || true)"
  [[ -n "$_py" ]] || {
    printf '[ERROR] 未找到 Python 3，无法执行 FEATURE 结构校验。\n' >&2
    exit 1
  }
fi

if [[ -n "$TARGET_FILE" ]]; then
  exec "$_py" -B "$SCRIPT_DIR/validate_feature.py" "${STRICT[@]}" --file "$TARGET_FILE"
fi
if [[ ! -f "$_BASH_LIB" ]]; then
  printf '[ERROR] 未找到共享库: %s\n' "$_BASH_LIB" >&2
  exit 2
fi

if [[ -f "$_AGENT_HOME/modules/core/foundation/scripts/lib/docsconfig.sh" ]]; then
  # shellcheck disable=SC1090
  source "$_AGENT_HOME/modules/core/foundation/scripts/lib/docsconfig.sh"
elif [[ -f "$_AGENT_HOME/scripts/lib/docsconfig.sh" ]]; then
  # shellcheck disable=SC1090
  source "$_AGENT_HOME/scripts/lib/docsconfig.sh"
else
  echo "[ERROR] missing lib/docsconfig.sh" >&2
  exit 1
fi
docsconfig_bootstrap_validate
exec "$_py" -B "$SCRIPT_DIR/validate_feature.py" "${STRICT[@]}" --scan "$(docsconfig_doc_abs)/features"
