#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
for item in file alias broken; do
  case "$item" in
    file) echo data >"$home/.codex" ;;
    alias) ln -s "$fixture/file/.codex" "$home/.codex" ;;
    broken) ln -s "$fixture/absent" "$home/.codex" ;;
  esac
  reject preview --meta "$meta" --packages demo
  reject apply --meta "$meta" --packages demo
  mv "$home" "$fixture/$item"
  mkdir "$home"
done
ln -s "$fixture/file" "$fixture/alias-parent"
reject preview --meta "$meta" --target "$fixture/alias-parent/../project"
install_packages demo
assert_file_exists "$ide/demo/SKILL.md"
pass "非目录目标和断链拒绝，缺少 IDE 目录可首次安装"
