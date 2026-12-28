#!/usr/bin/env bash

version_normalize() {
  local raw="$1" y m d limit=31
  [[ "$raw" =~ ^([0-9]{4})\.([0-9]{2})([0-9]{2})\.([1-9][0-9]*)$ ]] || return 1
  y=$((10#${BASH_REMATCH[1]}))
  m=$((10#${BASH_REMATCH[2]}))
  d=$((10#${BASH_REMATCH[3]}))
  case "$m" in
    2) limit=28
       if ((y%4 == 0 && (y%100 != 0 || y%400 == 0))); then limit=29; fi ;;
    4|6|9|11) limit=30 ;;
  esac
  ((y && m >= 1 && m <= 12 && d >= 1 && d <= limit)) || return 1
  printf '%s\n' "$raw"
}

# 包版本：yyyy.MM.dd 或 yyyy.MM.dd.N。缺省流水号按 0 参与整数比较，写出的 N 去掉前导零。
package_version_normalize() {
  local raw="${1:-}" year month day serial
  if [[ "$raw" =~ ^([0-9]{4})\.([0-9]{2})\.([0-9]{2})\.([0-9]+)$ ]]; then
    year="${BASH_REMATCH[1]}"
    month="${BASH_REMATCH[2]}"
    day="${BASH_REMATCH[3]}"
    serial="${BASH_REMATCH[4]}"
    ((10#$month >= 1 && 10#$month <= 12 && 10#$day >= 1 && 10#$day <= 31)) || return 1
    ((10#$serial >= 1)) || return 1
    printf '%s.%s.%s.%s\n' "$year" "$month" "$day" "$((10#$serial))"
  elif [[ "$raw" =~ ^([0-9]{4})\.([0-9]{2})\.([0-9]{2})$ ]]; then
    year="${BASH_REMATCH[1]}"
    month="${BASH_REMATCH[2]}"
    day="${BASH_REMATCH[3]}"
    ((10#$month >= 1 && 10#$month <= 12 && 10#$day >= 1 && 10#$day <= 31)) || return 1
    printf '%s.%s.%s.0\n' "$year" "$month" "$day"
  else
    return 1
  fi
}

# 与 version_compare 相同：0 表示左高，1 表示相等，2 表示左低。流水号按整数，不按字符串。
package_version_compare() {
  local a b i ai bi
  local -a ap=() bp=()
  a="$(package_version_normalize "$1")" || return 2
  b="$(package_version_normalize "$2")" || return 2
  IFS='.' read -r -a ap <<<"$a"
  IFS='.' read -r -a bp <<<"$b"
  for i in 0 1 2 3; do
    ai=$((10#${ap[$i]}))
    bi=$((10#${bp[$i]}))
    if ((ai > bi)); then
      return 0
    fi
    if ((ai < bi)); then
      return 2
    fi
  done
  return 1
}

version_key() {
  local raw serial
  raw="$(version_normalize "$1")" || return 1
  serial="${raw##*.}"
  printf '%s.%010d.%s\n' "${raw%.*}" "${#serial}" "$serial"
}

version_compare() {
  local a b
  a="$(version_key "$1")" || return 2
  b="$(version_key "$2")" || return 2
  if [[ "$a" > "$b" ]]; then return 0; fi
  if [[ "$a" == "$b" ]]; then return 1; fi
  return 2
}

version_next_from_files() {
  local current='' file value today
  for file in "$@"; do
    value="$(sed -n 's/^version:[[:space:]]*//p' "$file")" || return 2
    version_normalize "$value" >/dev/null || return 2
    [[ -z "$current" || "$current" == "$value" ]] || return 3
    current="$value"
  done
  today="$(date +%Y.%m%d)"
  [[ "${current%.*}" > "$today" ]] && return 4
  if [[ "${current%.*}" == "$today" ]]; then
    printf '%s.%s\n' "$today" "$((${current##*.}+1))"
  else
    printf '%s.1\n' "$today"
  fi
}

# 缺少唯一切换提交时不推测代际。
version_history() {
  local repo="$1" revision="${2:-HEAD}" cut sha subject version layer actual
  local rows='' newer=''
  cut="$(git -C "$repo" log --first-parent --format=%H "$revision" --grep='^KB-Cutover: 1$')" || return 1
  [[ -n "$cut" && "$cut" != *$'\n'* ]] || return 1
  while IFS=$'\t' read -r sha subject; do
    [[ "$subject" == "docs-publish: version "* ]] || return 1
    version="${subject#docs-publish: version }"
    version_normalize "$version" >/dev/null || return 1
    [[ -z "$newer" ]] || version_compare "$newer" "$version" || return 1
    for layer in application system business enterprise; do
      actual="$(git -C "$repo" show "$sha:$layer/DESIGN.md" | sed -n 's/^version:[[:space:]]*//p')"
      [[ "$actual" == "$version" ]] || return 1
    done
    if [[ -n "$newer" ]]; then
      if [[ "${newer%.*}" == "${version%.*}" ]]; then
        ((${newer##*.} == ${version##*.} + 1)) || return 1
      else
        [[ "${newer##*.}" == 1 ]] || return 1
      fi
    fi
    [[ "$sha" != "$cut" || "${version##*.}" == 1 ]] || return 1
    rows+="$sha"$'\t'"$subject"$'\n'
    newer="$version"
    if [[ "$sha" == "$cut" ]]; then printf '%s' "$rows"; return 0; fi
  done < <(git -C "$repo" log --first-parent --format='%H%x09%s' "$revision" --grep='^docs-publish:')
  return 1
}

version_commit_sha() {
  local repo="$1" version="$2" revision="${3:-HEAD}" subject sha candidate
  version="$(version_normalize "$version")" || return 1
  while IFS=$'\t' read -r sha subject; do
    [[ "$subject" == docs-publish:\ version\ * ]] || continue
    candidate="$(version_normalize "${subject#docs-publish: version }")" || continue
    if [[ "$candidate" == "$version" ]]; then
      printf '%s\n' "$sha"
      return 0
    fi
  done < <(version_history "$repo" "$revision")
  return 1
}

version_previous_commit_sha() {
  local repo="$1" version="$2" sha
  sha="$(version_commit_sha "$repo" "$version" || true)"
  [[ -n "$sha" ]] || return 1
  version_last_commit_sha "$repo" "$sha^"
}

version_previous_distinct_commit_sha() {
  local repo="$1" version="$2" revision="${3:-HEAD}" sha subject candidate best='' best_sha=''
  version="$(version_normalize "$version")" || return 1
  while IFS=$'\t' read -r sha subject; do
    [[ "$subject" == docs-publish:\ version\ * ]] || continue
    candidate="$(version_normalize "${subject#docs-publish: version }")" || continue
    version_compare "$version" "$candidate" || continue
    if [[ -z "$best" ]] || version_compare "$candidate" "$best"; then
      best="$candidate"
      best_sha="$sha"
    fi
  done < <(version_history "$repo" "$revision")
  [[ -n "$best_sha" ]] || return 1
  printf '%s\n' "$best_sha"
}

version_last_commit_sha() {
  local repo="$1" revision="${2:-HEAD}" sha subject
  while IFS=$'\t' read -r sha subject; do
    [[ "$subject" == docs-publish:\ version\ * ]] || continue
    version_normalize "${subject#docs-publish: version }" >/dev/null 2>&1 || continue
    printf '%s\n' "$sha"
    return 0
  done < <(version_history "$repo" "$revision")
  return 1
}

version_latest_from_log() {
  local repo="$1" revision="${2:-HEAD}" line subject version best=""
  while IFS= read -r line; do
    subject="${line#*$'\t'}"
    version="${subject#docs-publish: version }"
    [[ "$subject" == docs-publish:\ version\ * ]] || continue
    version_normalize "$version" >/dev/null 2>&1 || continue
    if [[ -z "$best" ]] || version_compare "$version" "$best"; then best="$(version_normalize "$version")"; fi
  done < <(version_history "$repo" "$revision")
  [[ -n "$best" ]] && printf '%s\n' "$best"
}
