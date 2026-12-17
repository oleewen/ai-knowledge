#!/usr/bin/env bash

# 规范发布版本：yyyy.MM.dd；同版本可有多个发布提交。
# 可读兼容：YY.MM.DD、YYYY.MMdd.patch（均归一到 yyyy.MM.dd，丢弃 patch）。
# 包版本 yyyy.MM.dd.N 也可读，发布标记丢弃流水号；整数比较见 package_version_compare。

version_normalize() {
  local raw="${1:-}" year month day md serial
  if [[ "$raw" =~ ^([0-9]{4})\.([0-9]{2})\.([0-9]{2})$ ]]; then
    year="${BASH_REMATCH[1]}"
    month="${BASH_REMATCH[2]}"
    day="${BASH_REMATCH[3]}"
    ((10#$month >= 1 && 10#$month <= 12 && 10#$day >= 1 && 10#$day <= 31)) || return 1
    printf '%s.%s.%s\n' "$year" "$month" "$day"
  elif [[ "$raw" =~ ^([0-9]{2})\.([0-9]{2})\.([0-9]{2})$ ]]; then
    year="20${BASH_REMATCH[1]}"
    month="${BASH_REMATCH[2]}"
    day="${BASH_REMATCH[3]}"
    ((10#$month >= 1 && 10#$month <= 12 && 10#$day >= 1 && 10#$day <= 31)) || return 1
    printf '%s.%s.%s\n' "$year" "$month" "$day"
  elif [[ "$raw" =~ ^([0-9]{4})\.([0-9]{2})\.([0-9]{2})\.([0-9]+)$ ]]; then
    year="${BASH_REMATCH[1]}"
    month="${BASH_REMATCH[2]}"
    day="${BASH_REMATCH[3]}"
    serial="${BASH_REMATCH[4]}"
    ((10#$month >= 1 && 10#$month <= 12 && 10#$day >= 1 && 10#$day <= 31)) || return 1
    ((10#$serial >= 1)) || return 1
    # 发布标记只保留三段日期。第四段流水号由 package_version_compare 按整数比较。
    printf '%s.%s.%s\n' "$year" "$month" "$day"
  elif [[ "$raw" =~ ^([0-9]{4})\.([0-9]{4})\.([0-9]+)$ ]]; then
    year="${BASH_REMATCH[1]}"
    md="${BASH_REMATCH[2]}"
    month="${md:0:2}"
    day="${md:2:2}"
    ((10#$month >= 1 && 10#$month <= 12 && 10#$day >= 1 && 10#$day <= 31)) || return 1
    printf '%s.%s.%s\n' "$year" "$month" "$day"
  else
    return 1
  fi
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
  local normalized year rest month day
  normalized="$(version_normalize "$1")" || return 1
  year="${normalized%%.*}"
  rest="${normalized#*.}"
  month="${rest%%.*}"
  day="${rest#*.}"
  printf '%s%s%s\n' "$year" "$month" "$day"
}

version_compare() {
  local a b
  a="$(version_key "$1")" b="$(version_key "$2")" || return 2
  if ((10#$a > 10#$b)); then return 0; fi
  if ((10#$a == 10#$b)); then return 1; fi
  return 2
}

version_is_legacy_raw() {
  local raw="${1:-}"
  [[ "$raw" =~ ^[0-9]{2}\.[0-9]{2}\.[0-9]{2}$ || "$raw" =~ ^[0-9]{4}\.[0-9]{4}\.[0-9]+$ ]]
}

version_next_from_files() {
  local current="" value raw file today legacy=0
  for file in "$@"; do
    [[ -f "$file" ]] || continue
    value="$(sed -n 's/^version:[[:space:]]*\([^[:space:]]*\).*/\1/p' "$file" | head -1)"
    [[ -n "$value" ]] || continue
    raw="$value"
    version_is_legacy_raw "$raw" && legacy=1
    value="$(version_normalize "$value")" || return 2
    if [[ -z "$current" ]]; then current="$value"; else [[ "$current" == "$value" ]] || return 3; fi
  done
  today="$(date +%Y.%m.%d)"
  if [[ -z "$current" ]]; then printf '%s\n' "$today"; return; fi
  if [[ "$current" > "$today" ]]; then
    printf '当前版本日期晚于系统日期，请核实版本或时钟\n' >&2
    return 4
  fi
  if [[ "$legacy" == 1 ]]; then
    printf '%s\n' "$today"
    return 0
  fi
  if [[ "$current" == "$today" ]]; then
    printf '%s\n' "$current"
    return 0
  fi
  printf '%s\n' "$today"
}

version_commit_sha() {
  local repo="$1" version="$2" revision="${3:---all}" subject sha candidate
  version="$(version_normalize "$version")" || return 1
  while IFS=$'\t' read -r sha subject; do
    [[ "$subject" == docs-publish:\ version\ * ]] || continue
    candidate="$(version_normalize "${subject#docs-publish: version }")" || continue
    if [[ "$candidate" == "$version" ]]; then
      printf '%s\n' "$sha"
      return 0
    fi
  done < <(git -C "$repo" log --format='%H%x09%s' "$revision" --grep='^docs-publish: version ')
  return 1
}

version_previous_commit_sha() {
  local repo="$1" version="$2" sha
  sha="$(version_commit_sha "$repo" "$version" || true)"
  [[ -n "$sha" ]] || return 1
  git -C "$repo" log --format='%H' --all "${sha}^" --grep='^docs-publish: version ' | head -1
}

version_previous_distinct_commit_sha() {
  local repo="$1" version="$2" revision="${3:---all}" sha subject candidate best='' best_sha=''
  version="$(version_normalize "$version")" || return 1
  while IFS=$'\t' read -r sha subject; do
    [[ "$subject" == docs-publish:\ version\ * ]] || continue
    candidate="$(version_normalize "${subject#docs-publish: version }")" || continue
    version_compare "$version" "$candidate" || continue
    if [[ -z "$best" ]] || version_compare "$candidate" "$best"; then
      best="$candidate"
      best_sha="$sha"
    fi
  done < <(git -C "$repo" log --format='%H%x09%s' "$revision" --grep='^docs-publish: version ')
  [[ -n "$best_sha" ]] || return 1
  printf '%s\n' "$best_sha"
}

version_last_commit_sha() {
  local repo="$1" revision="${2:---all}" sha subject
  while IFS=$'\t' read -r sha subject; do
    [[ "$subject" == docs-publish:\ version\ * ]] || continue
    version_normalize "${subject#docs-publish: version }" >/dev/null 2>&1 || continue
    printf '%s\n' "$sha"
    return 0
  done < <(git -C "$repo" log --format='%H%x09%s' "$revision" --grep='^docs-publish: version ')
  return 1
}

version_latest_from_log() {
  local repo="$1" revision="${2:---all}" line subject version best=""
  while IFS= read -r line; do
    subject="${line#*$'\t'}"
    version="${subject#docs-publish: version }"
    [[ "$subject" == docs-publish:\ version\ * ]] || continue
    version_normalize "$version" >/dev/null 2>&1 || continue
    if [[ -z "$best" ]] || version_compare "$version" "$best"; then best="$(version_normalize "$version")"; fi
  done < <(git -C "$repo" log --format='%H%x09%s' "$revision" --grep='^docs-publish: version ')
  [[ -n "$best" ]] && printf '%s\n' "$best"
}
