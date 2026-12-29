#!/usr/bin/env bash
# 只转发新版入口。install.py 的历史 --source 分支不经过回归门禁。
set -euo pipefail

case "${1:-}" in
  preview|apply|-h|--help) ;;
  *) echo "用法: agent-install {preview,apply} [选项]" >&2; exit 2 ;;
esac
if [[ -n "${AGENT_INSTALL_PACKAGES:-}" ]]; then
  echo "AGENT_INSTALL_PACKAGES 已退役，请显式传 --packages" >&2
  exit 2
fi
seen=" "
for arg in "$@"; do
  if [[ -z "$arg" ]]; then
    echo "不接受空参数" >&2
    exit 2
  fi
  option="${arg%%=*}"
  case "$option" in
    --source|--store)
      echo "已退役的参数 $option" >&2
      exit 2 ;;
    --packages|--home|--meta|--approve|--version|--lock|--from)
      if [[ "$seen" == *" $option "* || "$arg" == "$option=" ]]; then
        echo "重复或空参数 $option" >&2
        exit 2
      fi
      seen+="$option " ;;
  esac
done

script_dir="$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
exec "${AGENT_INSTALL_PYTHON:-python3}" -IB "$script_dir/install.py" "$@"
