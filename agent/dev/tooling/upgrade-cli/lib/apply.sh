#!/usr/bin/env bash
entry="$(dirname "${BASH_SOURCE[0]}")/../../../../modules/platform/distribution/upgrade/cli/lib/apply.sh"
[[ -f "$entry" ]] || { echo "[ERROR] missing required export: $entry" >&2; return 2 2>/dev/null || exit 2; }
source "$entry"
# 旧包切换函数仅供平台回归使用。知识库命令从独立包加载。
entry="$(dirname "${BASH_SOURCE[0]}")/../../../../modules/knowledge/distribution/cli/lib/apply.sh"
source "$entry"
unset entry
