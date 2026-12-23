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
  for category in rules skills scripts modules; do
    mkdir -p "$meta/agent/$category"
    printf '%s\n' "$category" >"$meta/agent/$category/item.txt"
  done
  printf '#!/usr/bin/env bash\n' >"$meta/agent/scripts/docs-core.sh"
  mkdir -p "$meta/agent/skills/demo/nested"
  printf 'payload\n' >"$meta/agent/skills/demo/nested/data.txt"
  printf 'not installed\n' >"$meta/agent/skills/demo/README.md"
  printf 'not installed\n' >"$meta/agent/skills/demo/nested/readme.md"
}
