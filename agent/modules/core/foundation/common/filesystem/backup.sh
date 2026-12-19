#!/usr/bin/env bash
# 保留链接末段本身；目录链接和失效链接均不能跟随实体。
_backup_path_abs() {
  local existing="${1:?}"
  if [[ -L "$existing" ]]; then
    local parent base
    parent="$(cd -P "$(dirname "$existing")" 2>/dev/null && pwd -P)" || parent="$(dirname "$existing")"
    base="$(basename "$existing")"
    printf '%s/%s\n' "$parent" "$base"
  else
    abs_path "$existing"
  fi
}

backup_rel_under_root() {
  local repo_root="${1:?}" existing="${2:?}"
  existing="$(_backup_path_abs "$existing")"
  repo_root="$(strip_trailing_slash "$(abs_path "$repo_root")")"
  if [[ "$existing" == "$repo_root"/* ]]; then
    printf '%s' "${existing#"$repo_root"/}"
  else
    printf '%s' "${existing#/}"
  fi
}
