#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
for layout in absolute relative root; do
  home="$fixture/$layout"
  mkdir -p "$home/.agents/skills"
  echo original >"$home/.agents/skills/item"
  if [[ $layout == root ]]; then
    ln -s "$home/.agents" "$home/.codex"
  else
    mkdir "$home/.codex"
    target="$home/.agents/skills"
    if [[ $layout == relative ]]; then target=../.agents/skills; fi
    ln -s "$target" "$home/.codex/skills"
  fi
  reject preview --meta "$meta" --packages demo
  reject apply --meta "$meta" --packages demo
done
pass "绝对、相对和 IDE 根目录链接均拒绝写穿"
