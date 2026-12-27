#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
AGENT_INSTALL_SCRIPT="$ROOT_DIR/agent/skills/agent-install/scripts/agent-install.sh"
source "$ROOT_DIR/agent/dev/testing/test-core.sh"

new_fake_home() {
  local fixture
  fixture="$(mktemp -d "${TMPDIR:-/tmp}/agent-install-tests.XXXXXX")"
  (cd "$fixture" && pwd -P)
}


# Snapshot a temporary tree without following symlinks; used for zero-write assertions.
snapshot_tree() {
  local root="$1" py="${TEST_PYTHON:-python3}"
  "$py" -B - "$root" <<'PY_SNAPSHOT'
import hashlib, json, os, sys
from pathlib import Path
root = Path(sys.argv[1])
out = {}
if root.exists():
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.is_symlink():
            out[rel] = ["link", os.readlink(path)]
        elif path.is_file():
            out[rel] = ["file", hashlib.sha256(path.read_bytes()).hexdigest()]
        elif path.is_dir():
            out[rel] = ["dir"]
print(json.dumps(out, sort_keys=True))
PY_SNAPSHOT
}

run_agent_install() {
  local fake_home="$1"
  shift
  HOME="$fake_home" "${BASH:-$(command -v bash)}" "$AGENT_INSTALL_SCRIPT" --workspace "$fake_home/workspaces" "$@"
}

# 不传 --workspace；依赖 cwd 上溯 .docsconfig + HOME 下 configs 推断
run_agent_install_infer_workspace() {
  local fake_home="$1"
  shift
  HOME="$fake_home" "${BASH:-$(command -v bash)}" "$AGENT_INSTALL_SCRIPT" "$@"
}

# Small source tree for behavioral tests; ordinary baseline cases use the repository.
make_meta_fixture() {
  local meta="$1" category
  for category in skills modules; do
    mkdir -p "$meta/agent/$category"
    printf '%s\n' "$category" >"$meta/agent/$category/item.txt"
  done
  mkdir -p "$meta/agent/skills/demo/nested"
  printf 'name: demo\n' >"$meta/agent/skills/demo/SKILL.md"
  printf 'payload\n' >"$meta/agent/skills/demo/nested/data.txt"
  printf 'not installed\n' >"$meta/agent/skills/demo/README.md"
  printf 'not installed\n' >"$meta/agent/skills/demo/nested/readme.md"
}

# scope=a 校验整套导出，使用真实模块，技能仍由各用例控制。
make_runtime_fixture() {
  make_meta_fixture "$1"
  cp -R "$ROOT_DIR/agent/modules/." "$1/agent/modules/"
}

make_installed_entry() {
  local store="$1/.agents"
  mkdir -p "$store/skills/agent-install"
  cp -R "$ROOT_DIR/agent/skills/agent-install/scripts" "$store/skills/agent-install/"
  cp -R "$ROOT_DIR/agent/modules" "$store/"
}

# 只暴露安装所需工具，确保复制回退测试找不到 rsync。
make_fallback_path() {
  local bin="$1" tool
  mkdir -p "$bin"
  for tool in dirname basename date mkdir cp mv rm rmdir ln readlink find sed tr cat rg cmp chmod mktemp grep sort cut head tail awk shasum uname xargs touch; do
    ln -s "$(command -v "$tool")" "$bin/$tool"
  done
  ln -s "$BASH5" "$bin/bash"
  export AGENT_INSTALL_PYTHON="$TEST_PYTHON"
}
