#!/usr/bin/env bash
# validate-link-reachable.sh — 校验 agent 下 Markdown 链接：agent 内互链须存在；跨出 agent 须落在
# 仓库路径或文档路径下（且非 .git），落实 link-reachability §1.1 强校验。
# 在仓库根执行 bash agent/dev/tooling/tools/validate-link-reachable.sh
# 文档路径来自 .docsconfig 与工作区文件（见 lib/docsconfig.sh；不向子进程 export，仅前缀传参）。
# 只检查可点链接；测试夹具由所属测试校验，输出模板按最终文件位置解析。

set -euo pipefail

SCRIPT_DIR="$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

_source_lib() {
  local name="$1" d="$SCRIPT_DIR"
  if [[ -f "$SCRIPT_DIR/../lib/$name" ]]; then
    # shellcheck disable=SC1090
    source "$SCRIPT_DIR/../lib/$name"
    return 0
  fi
  while [[ "$d" != "/" ]]; do
    if [[ -f "$d/modules/core/foundation/scripts/lib/$name" ]]; then
      # shellcheck disable=SC1090
      source "$d/modules/core/foundation/scripts/lib/$name"
      return 0
    fi
    d="$(dirname "$d")"
  done
  echo "[ERROR] cannot find lib/$name from $SCRIPT_DIR" >&2
  exit 1
}

_discover_agent_tree() {
  local d="$SCRIPT_DIR"
  while [[ "$d" != "/" ]]; do
    if [[ -d "$d/modules/core/foundation/scripts/lib" || ( -d "$d/scripts/tools" && -d "$d/scripts/lib" ) ]]; then
      printf '%s\n' "$d"
      return 0
    fi
    if [[ -d "$d/scripts" && ( -d "$d/modules" || -d "$d/dev" || -d "$d/skills" || -f "$d/DESIGN.md" ) ]]; then
      printf '%s\n' "$d"
      return 0
    fi
    d="$(dirname "$d")"
  done
  return 1
}

# shellcheck disable=SC1091
_source_lib docsconfig.sh
docsconfig_bootstrap_validate

repo_abs="$(docsconfig_repo_abs)"
doc_abs="$(docsconfig_doc_abs)"
configured_agent_tree="${doc_abs%/}/${AGENT_DIR}"
script_agent_tree="$(_discover_agent_tree || true)"
if [[ -n "${script_agent_tree:-}" && "$script_agent_tree" == "$repo_abs"/* ]]; then
  AGENT_TREE="$script_agent_tree"
else
  AGENT_TREE="$configured_agent_tree"
fi

readonly EXIT_FAIL=1

require_agent_dir() {
  [[ -d "$AGENT_TREE" ]] || {
    echo "[ERROR] 未找到 ${AGENT_TREE}（仓库路径=${repo_abs}）" >&2
    exit "$EXIT_FAIL"
  }
}

# §2.2.2：不 export；仅对本次 run_python 进程传入环境变量
run_link_check() {
  DOC_ABS="$doc_abs" REPO_ABS="$repo_abs" AGENT_TREE="$AGENT_TREE" \
    INSTALLED_AGENT="$(expand_tilde "$AGENT_ROOT")/$AGENT_DIR" \
    run_python "$SCRIPT_DIR/validate_link_reachable.py" "$@"
}

main() {
  # 默认模式沿用原预检；显式范围由 Python 参数解析器验证。
  if (( $# == 0 )); then require_agent_dir; fi
  run_link_check "$@"
}

main "$@"
