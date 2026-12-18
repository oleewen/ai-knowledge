#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 2 || ! "$1" =~ ^[a-z0-9]+(-[a-z0-9]+)*$ || ! "$2" =~ ^[0-9]{1,2}$ ]]; then
  printf '用法: bash agent/dev/tooling/task-brief.sh FEATURE TASK_NUMBER\n' >&2
  exit 2
fi
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
printf -v number '%02d' "$((10#$2))"
shopt -s nullglob
issues=("$root/.sdd/feature-$1/issues/$number-"*.md)
if [[ ${#issues[@]} != 1 || ! -f "${issues[0]:-}" ]]; then
  printf '任务编号 %s 在 %s 中必须匹配一个任务文件，实际匹配 %s\n' "$number" "$1" "${#issues[@]}" >&2
  exit 1
fi
cat -- "${issues[0]}"
