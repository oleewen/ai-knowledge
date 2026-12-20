#!/usr/bin/env bash
# forbidden-ref-outer.sh — 库外禁止的文件引用（当前：superpowers 具体文件）
# 在仓库根执行：bash agent/dev/tooling/tools/forbidden-ref-outer.sh
# 规则见 agent/modules/core/engineering/contracts/CONVENTIONS.md §superpowers 引用隔离

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

_source_lib() {
  local name="$1" d="$SCRIPT_DIR"
  if [[ -f "$SCRIPT_DIR/../lib/$name" ]]; then
    scanner_lib="$SCRIPT_DIR/../lib"
    # shellcheck disable=SC1090
    source "$SCRIPT_DIR/../lib/$name"
    return 0
  fi
  while [[ "$d" != "/" ]]; do
    if [[ -f "$d/modules/core/foundation/scripts/lib/$name" ]]; then
      scanner_lib="$d/modules/core/foundation/scripts/lib"
      # shellcheck disable=SC1090
      source "$d/modules/core/foundation/scripts/lib/$name"
      return 0
    fi
    d="$(dirname "$d")"
  done
  echo "[ERROR] cannot find lib/$name from $SCRIPT_DIR" >&2
  exit 1
}

# shellcheck disable=SC1091
_source_lib docsconfig.sh
docsconfig_bootstrap_validate
repo_abs="$(docsconfig_repo_abs)"

# 配置校验沿用共享入口；扫描独立于 Git 忽略规则。
_py="$(resolve_python3)" || exit 1
entry="$scanner_lib/forbidden_file_refs.py"
if [[ "${AGENT_LEGACY_TOOL_ENTRY:-0}" == 1 ]]; then
  entry="$SCRIPT_DIR/forbidden_file_refs.py"
fi
if [[ ! -f "$entry" ]]; then
  printf '[ERROR] missing required export: %s\n' "$entry" >&2
  exit 2
fi
exec "$_py" "$entry" "$repo_abs"
