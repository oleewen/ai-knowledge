#!/usr/bin/env bash
set -euo pipefail
TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"

FIXTURE="$(new_fake_home)"
trap 'rm -rf "$FIXTURE"' EXIT

make_publish_meta() {
  local meta="$1"
  mkdir -p "$meta/agent/modules/platform/distribution/catalog"
  cat >"$meta/agent/modules/platform/distribution/catalog/manifest.yaml" <<'YAML'
schema_version: 1
kind: module
name: platform/distribution/catalog
version: "2026.12.19.1"
dependencies: {}
distribution:
  include: [manifest.yaml, __init__.py]
YAML
  printf 'catalog = True\n' >"$meta/agent/modules/platform/distribution/catalog/__init__.py"
  mkdir -p "$meta/agent/modules/platform/distribution/resolution"
  cat >"$meta/agent/modules/platform/distribution/resolution/manifest.yaml" <<'YAML'
schema_version: 1
kind: module
name: platform/distribution/resolution
version: "2026.12.19.1"
dependencies:
  platform/distribution/catalog: ">=2026.12.19.1,<2027.01.01.1"
distribution:
  include: [manifest.yaml, __init__.py]
YAML
  printf 'resolution = True\n' >"$meta/agent/modules/platform/distribution/resolution/__init__.py"
  mkdir -p "$meta/agent/modules/platform/distribution/publishing"
  cat >"$meta/agent/modules/platform/distribution/publishing/manifest.yaml" <<'YAML'
schema_version: 1
kind: module
name: platform/distribution/publishing
version: "2026.12.19.1"
dependencies:
  platform/distribution/resolution: ">=2026.12.19.1,<2027.01.01.1"
distribution:
  include: [manifest.yaml, __init__.py]
YAML
  printf 'publishing = True\n' >"$meta/agent/modules/platform/distribution/publishing/__init__.py"
  for skill in agent-publish kb-publish; do
    mkdir -p "$meta/agent/skills/$skill"
    cat >"$meta/agent/skills/$skill/manifest.yaml" <<YAML
schema_version: 1
kind: skill
name: $skill
version: "2026.12.19.1"
dependencies:
  platform/distribution/publishing: ">=2026.12.19.1,<2027.01.01.1"
distribution:
  include: [manifest.yaml, SKILL.md]
YAML
    printf '# %s\n' "$skill" >"$meta/agent/skills/$skill/SKILL.md"
  done
}

snapshot_tree() {
  local root="$1" py="${TEST_PYTHON:-python3}"
  "$py" -B - "$root" <<'PY'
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
PY
}

META="$FIXTURE/meta"
make_publish_meta "$META"

# 1) 显式包名：两个发布根共用同一依赖闭包，锁、归属记录和链接完整。
home="$FIXTURE/by-name"
mkdir -p "$home"
run_agent_install "$home" --scope=s --meta "$META" --packages "agent-publish,kb-publish" --agents=codex >"$home/out" 2>&1
for skill in agent-publish kb-publish; do
  assert_file_exists "$home/.agents/skills/$skill/SKILL.md"
  assert_symlink_points_to "$home/.codex/skills/$skill" "$home/.agents/skills/$skill"
  assert_contains "name: $skill" "$home/.agents/manifest.lock"
done
assert_file_exists "$home/.agents/modules/platform/distribution/publishing/__init__.py"
assert_file_exists "$home/.agents/modules/platform/distribution/resolution/__init__.py"
assert_file_exists "$home/.agents/modules/platform/distribution/catalog/__init__.py"
assert_file_exists "$home/.agents/.agent-install/ownership.json"
grep -c 'name: platform/distribution/publishing' "$home/.agents/manifest.lock" | grep -qx 1

# 2) 两个直接单技能路径也合并为一次包计划，公共依赖只出现一次。
home="$FIXTURE/by-paths"
mkdir -p "$home"
run_agent_install "$home" --scope=s \
  --packages "$META/agent/skills/agent-publish,$META/agent/skills/kb-publish" \
  --agents=codex >"$home/out" 2>&1
for skill in agent-publish kb-publish; do
  assert_file_exists "$home/.agents/skills/$skill/SKILL.md"
  assert_symlink_points_to "$home/.codex/skills/$skill" "$home/.agents/skills/$skill"
  assert_contains "name: $skill" "$home/.agents/manifest.lock"
done
assert_file_exists "$home/.agents/modules/platform/distribution/publishing/__init__.py"
assert_file_exists "$home/.agents/modules/platform/distribution/resolution/__init__.py"
assert_file_exists "$home/.agents/modules/platform/distribution/catalog/__init__.py"
grep -c 'name: platform/distribution/publishing' "$home/.agents/manifest.lock" | grep -qx 1

# 3) 整树与技能父目录仍按默认排除规则处理，不因包含发布技能而显式选中。
for mode in tree parent; do
  home="$FIXTURE/$mode"
  mkdir -p "$home"
  if [[ "$mode" == tree ]]; then
    run_agent_install "$home" --scope=s --meta "$META" --agents=codex >"$home/out" 2>&1
  else
    run_agent_install "$home" --scope=s --from "$META/agent/skills" --agents=codex >"$home/out" 2>&1
  fi
  for skill in agent-publish kb-publish; do
    assert_dir_not_exists "$home/.agents/skills/$skill"
    [[ ! -L "$home/.codex/skills/$skill" ]] || fail "$mode: 不应链接 $skill"
  done
done

# 4) 显式 --meta 优先决定清单与依赖来源，即使技能路径来自另一元库。
other="$FIXTURE/other-meta"
make_publish_meta "$other"
home="$FIXTURE/meta-precedence"
mkdir -p "$home"
run_agent_install "$home" --scope=s --meta "$other" \
  --packages "$META/agent/skills/agent-publish" --agents=codex >"$home/out" 2>&1
assert_file_exists "$home/.agents/skills/agent-publish/SKILL.md"
assert_file_exists "$home/.agents/modules/platform/distribution/publishing/__init__.py"
assert_contains 'name: agent-publish' "$home/.agents/manifest.lock"
assert_contains "$other/agent/skills/agent-publish" "$home/.agents/.agent-install/ownership.json"

# 5) 无法推断单技能来源、以及存在多个候选时，在任何写入前失败。
isolated="$FIXTURE/isolated/agent/skills/agent-publish"
mkdir -p "$isolated"
cp "$META/agent/skills/agent-publish/SKILL.md" "$isolated/SKILL.md"
cp "$META/agent/skills/agent-publish/manifest.yaml" "$isolated/manifest.yaml"
home="$FIXTURE/no-candidate"
mkdir -p "$home"
before="$(snapshot_tree "$home")"
if run_agent_install "$home" --scope=s --packages "$isolated" --agents=codex >"$FIXTURE/no-candidate.out" 2>&1; then
  fail "无法推断来源应失败"
fi
assert_contains "无法推断" "$FIXTURE/no-candidate.out"
[[ "$(snapshot_tree "$home")" == "$before" ]] || fail "无法推断时发生写入"

# 名称不一致的发布技能目录也不能回退为无依赖复制。
wrong="$FIXTURE/wrong-parent/kb-publish"
mkdir -p "$wrong"
cp "$META/agent/skills/agent-publish/SKILL.md" "$wrong/SKILL.md"
cp "$META/agent/skills/agent-publish/manifest.yaml" "$wrong/manifest.yaml"
home="$FIXTURE/no-match"
mkdir -p "$home"
if run_agent_install "$home" --scope=s --packages "$wrong" --agents=codex >"$home/out" 2>&1; then
  fail "清单名称不匹配的发布技能路径应失败"
fi
assert_contains "无法推断" "$home/out"
assert_dir_not_exists "$home/.agents"
assert_dir_not_exists "$home/.codex"

pass '显式发布技能完整闭包、共享依赖、默认排除及来源推断边界通过'
