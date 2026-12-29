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

# 与 12 的 TinyCheckout 一样，只在临时仓跑真实双套件门禁。
fixture_setup() {
  fixture="$(new_fake_home)"
  trap 'rm -rf "$fixture"' EXIT
  home="$fixture/home"
  meta="$fixture/source tree"
  store="$home/.agents"
  ide="$home/.codex/skills"
  demo="$meta/agent/skills/demo"
  plan="$fixture/preview"
  log="$fixture/log"
  export HOME="$fixture/operator" AGENT_INSTALL_PYTHON="$TEST_PYTHON"
  export AGENT_OFFICIAL_GIT="$fixture/no-origin" PYTHONDONTWRITEBYTECODE=1
  unset AGENT_INSTALL_PACKAGES AGENT_REGRESSION_ACTIVE
  mkdir -p "$HOME" "$home" "$meta/agent/dev/integration" "$meta/agent/modules/core/foundation/scripts"
  cp -R "$ROOT_DIR/agent/dev/testing" "$meta/agent/dev/"
  cp -R "$ROOT_DIR/agent/modules/core/foundation/scripts/lib" "$meta/agent/modules/core/foundation/scripts/"
  cat >"$meta/agent/dev/testing/repository/profiles.sh" <<'PROFILE'
REPOSITORY_QUICK=(syntax)
run_suite() {
  local script
  while IFS= read -r -d '' script; do
    bash -n "$script" || return 1
  done < <(find agent/modules agent/skills -type f -name '*.sh' -print0)
  echo "Shell syntax OK"
}
PROFILE
  cat >"$meta/agent/dev/integration/test_source.py" <<'TEST'
from pathlib import Path
import unittest

class Source(unittest.TestCase):
    def test_sources_compile(self):
        agent = Path(__file__).resolve().parents[2]
        for top in ("skills", "modules"):
            for path in (agent / top).rglob("*.py"):
                compile(path.read_bytes(), str(path), "exec")
        self.assertTrue((agent / "skills/demo/SKILL.md").is_file())
TEST
  package skill demo
}

# 参数为类型、包名、逗号分隔的模块依赖、可选的运行资源列表。
package() {
  "$TEST_PYTHON" -B - "$meta/agent" "$@" <<'PY'
import json, sys
from pathlib import Path
agent, kind, name, *args = sys.argv[1:]
deps = args[0].split(",") if args and args[0] else []
root = Path(agent) / (kind + "s") / name
root.mkdir(parents=True, exist_ok=True)
entry = "SKILL.md" if kind == "skill" else "__init__.py"
if not (root / entry).exists():
    (root / entry).write_text(f"---\nname: {name}\n---\nhello\n" if kind == "skill" else "")
manifest = dict(schema=2, kind=kind, name=name, version="2026.1228.1", contract="1.0.0",
                exports={"entry": entry}, dependencies={d: "[1.0.0, 2.0.0)" for d in deps},
                distribution={"include": [entry, *args[1:]]})
(root / "manifest.yaml").write_text(json.dumps(manifest))
PY
}

public_modules() {
  local name
  for name in core/engineering/contracts core/writing core/foundation/scripts/lib; do
    package module "$name"
  done
}

publish_packages() {
  package module core/shared
  package module platform/distribution/publishing core/shared
  package skill agent-publish platform/distribution/publishing
  package skill kb-publish platform/distribution/publishing
}

invoke() {
  local action="$1"
  shift
  "$BASH5" "$AGENT_INSTALL_SCRIPT" "$action" --home "$home" "$@"
}

preview() {
  local original
  original="$(snapshot_tree "$home")"
  invoke preview "$@" >"$plan"
  [[ "$(snapshot_tree "$home")" == "$original" ]] || fail "预览改动目标"
}

approval() {
  "$TEST_PYTHON" -B -c 'import json,sys; print(json.load(sys.stdin)["approval"])' <"$plan"
}

install_packages() {
  local args=(--meta "$meta")
  if (($#)); then args+=(--packages "$1"); fi
  preview "${args[@]}"
  invoke apply "${args[@]}" --approve "$(approval)" >"$fixture/applied"
}

reject() {
  local original
  original="$(snapshot_tree "$home")"
  if invoke "$@" >"$log" 2>&1; then fail "不应接受 $*"; fi
  [[ -s "$log" && "$(snapshot_tree "$home")" == "$original" ]] || fail "未给出诊断或修改了目标 $*"
}
