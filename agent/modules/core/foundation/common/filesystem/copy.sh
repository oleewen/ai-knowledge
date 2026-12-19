#!/usr/bin/env bash
io_copy_bytes() {
  local src="${1:?}" dst="${2:?}"
  mkdir -p "$(dirname "$dst")" && cp "$src" "$dst"
}
