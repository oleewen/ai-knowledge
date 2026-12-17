#!/usr/bin/env bash
# 技能入口：仓库内转调模块实现。安装副本没有 modules 时，继续执行下方随技能复制的实现。
set -euo pipefail
_sdx_here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_sdx_relative="modules/sdx/prd/src/sdx-prd/validate-prd.sh"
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

# Bash 入口只负责参数与共享配置；文档检查使用 Python 3 标准库。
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
  cat <<'EOF'
用法：bash validate-prd.sh [--file <path>] | --help
  --file  按调用目录解析文件；不依赖 .docsconfig。
  无参数  读取当前工程 .docsconfig，扫描 DOC_DIR/requirements/PRD-*.md。
依赖：Bash 5+、Python 3.8+（标准库）。只读，不改原文。
frontmatter 子集：顶层标量；单引号；双引号（JSON 转义）；reviewers 字符串列表。
支持行尾注释、reviewers 行内/缩进列表、UTF-8 BOM 与 CRLF。
不支持嵌套映射、多行标量、锚点/别名或标签；遇到时明确报错。
退出码：0=结构通过或扫描无目标；1=文档错误；2=用法/环境错误。
无目标会标记 NOT_VALIDATED（未校验）；结构通过不等于语义验收。
EOF
}

if [[ $# -eq 1 && "$1" == --help ]]; then
  usage
  exit 0
fi
if [[ $# -ne 0 && ( $# -ne 2 || "$1" != --file || -z "${2:-}" || "${2:-}" == --* ) ]]; then
  printf '[ERROR] 参数错误；使用 --help 查看用法。\n' >&2
  exit 2
fi
if [[ -f "$_BASH_LIB" ]]; then
  _py="$(resolve_python3)" || {
    printf '[ERROR] 需要 Python 3.8+。\n' >&2
    exit 2
  }
else
  _py="$(command -v python3 || true)"
  [[ -n "$_py" ]] || _py="$(command -v python || true)"
  [[ -n "$_py" ]] || {
    printf '[ERROR] 需要 Python 3.8+。\n' >&2
    exit 2
  }
fi
if [[ $# -eq 2 ]]; then
  exec "$_py" "$SCRIPT_DIR/validate_prd.py" --file "$2"
fi

# 显式检查失败，统一映射配置/环境错误为 2；不切换调用目录。
if ! doc_abs="$(
  _rt_home="$(cd "$SCRIPT_DIR/../../.." && pwd)"
  if [[ -f "$_rt_home/modules/core/foundation/scripts/lib/docsconfig.sh" ]]; then
    # shellcheck disable=SC1090
    source "$_rt_home/modules/core/foundation/scripts/lib/docsconfig.sh"
  elif [[ -f "$_rt_home/scripts/lib/docsconfig.sh" ]]; then
    # shellcheck disable=SC1090
    source "$_rt_home/scripts/lib/docsconfig.sh"
  else
    echo "[ERROR] missing lib/docsconfig.sh" >&2
    exit 1
  fi
  docsconfig_bootstrap_validate || exit 2
  docsconfig_doc_abs || exit 2
)"; then
  exit 2
fi
exec "$_py" "$SCRIPT_DIR/validate_prd.py" --scan-root "$doc_abs/requirements"
