#!/usr/bin/env bash
set -euo pipefail
TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../test-lib.sh
source "$TEST_DIR/../test-lib.sh"

FIXTURE="$(new_fake_home)"
trap 'rm -rf "$FIXTURE"' EXIT

PY="${TEST_PYTHON:-python3}"
META="$FIXTURE/meta"

make_publish_meta() {
  local meta="$1"
  make_meta_fixture "$meta"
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


make_publish_meta "$META"
PUBLISH_SKILL="$META/agent/skills/agent-publish"
KB_SKILL="$META/agent/skills/kb-publish"

# 固定计划与精确锁：按已校验计划的版本、来源和摘要生成，供多个入口复用。
PLAN="$FIXTURE/plan.json"
LOCK="$FIXTURE/manifest.lock"
"$PY" -B - "$META" "$ROOT_DIR/agent/modules/platform/distribution/src" "$PLAN" "$LOCK" <<'PY'
import sys
from pathlib import Path
meta, resolver, plan_path, lock_path = (Path(a) for a in sys.argv[1:5])
sys.path.insert(0, str(resolver))
from install_plan import build_install_plan, serialize_plan, write_lock
plan = build_install_plan(meta / "agent", ["agent-publish"], target="")
plan_path.write_text(serialize_plan(plan), encoding="utf-8")
lock_path.write_text(write_lock(plan["packages"]), encoding="utf-8")
PY

# 1) AGENT_INSTALL_PACKAGES 只收包名：显式包名照常解析并安装。
home="$FIXTURE/env-name"
mkdir -p "$home"
HOME="$home" AGENT_INSTALL_PACKAGES=agent-publish \
  "${BASH:-$(command -v bash)}" "$AGENT_INSTALL_SCRIPT" \
  --meta "$META" --scope=s --agents=codex --workspace "$home/workspaces" >"$FIXTURE/out" 2>&1
assert_file_exists "$home/.agents/skills/agent-publish/SKILL.md"
assert_symlink_points_to "$home/.codex/skills/agent-publish" "$home/.agents/skills/agent-publish"

# 2) AGENT_INSTALL_PACKAGES 收到路径 token：零写入失败。
for token in "$PUBLISH_SKILL" "$KB_SKILL"; do
  home="$FIXTURE/env-path-${token##*/}"
  mkdir -p "$home"
  before="$(snapshot_tree "$home")"
  if HOME="$home" AGENT_INSTALL_PACKAGES="$token" \
    "${BASH:-$(command -v bash)}" "$AGENT_INSTALL_SCRIPT" \
    --meta "$META" --scope=s --agents=codex --workspace "$home/workspaces" >"$FIXTURE/out" 2>&1; then
    fail "AGENT_INSTALL_PACKAGES=路径 应失败: $token"
  fi
  [[ "$(snapshot_tree "$home")" == "$before" ]] || fail "AGENT_INSTALL_PACKAGES=路径 时发生写入: $token"
done

# 2b) 冻结入口的包名判定不受 cwd 同名目录影响；--packages --lock 同样保持包名语义。
same_cwd="$FIXTURE/cwd-same-name"
mkdir -p "$same_cwd/agent-publish"
home="$FIXTURE/env-name-same-cwd"
mkdir -p "$home"
(
  cd "$same_cwd"
  HOME="$home" AGENT_INSTALL_PACKAGES=agent-publish \
    "${BASH:-$(command -v bash)}" "$AGENT_INSTALL_SCRIPT" \
    --meta "$META" --scope=s --agents=codex --workspace "$home/workspaces" >"$FIXTURE/out" 2>&1
)
assert_file_exists "$home/.agents/skills/agent-publish/SKILL.md"
home="$FIXTURE/lock-same-cwd"
mkdir -p "$home"
(
  cd "$same_cwd"
  run_agent_install "$home" --meta "$META" --scope=s \
    --packages agent-publish --lock "$LOCK" --agents=codex >"$FIXTURE/out" 2>&1
)
assert_file_exists "$home/.agents/skills/agent-publish/SKILL.md"

# 2c) 冻结入口拒绝路径形 token（绝对、相对、点路径）且在写入前失败。
for token in "$PUBLISH_SKILL" "relative/missing/agent-publish" "./missing-agent-publish" "../missing-agent-publish"; do
  home="$FIXTURE/env-path-${token##*/}-${RANDOM}"
  mkdir -p "$home"
  before="$(snapshot_tree "$home")"
  if HOME="$home" AGENT_INSTALL_PACKAGES="$token" \
    "${BASH:-$(command -v bash)}" "$AGENT_INSTALL_SCRIPT" \
    --meta "$META" --scope=s --agents=codex --workspace "$home/workspaces" >"$FIXTURE/out" 2>&1; then
    fail "AGENT_INSTALL_PACKAGES 路径应失败: $token"
  fi
  [[ "$(snapshot_tree "$home")" == "$before" ]] || fail "路径 token 发生写入: $token"
done

# 2d) 同名真实目录也不能把冻结入口中的包名改判成路径。
same_dir="$FIXTURE/cwd-same-name"
mkdir -p "$same_dir/agent-publish"
home="$FIXTURE/env-name-same-dir"
mkdir -p "$home"
(cd "$same_dir" && HOME="$home" AGENT_INSTALL_PACKAGES=agent-publish \
  "${BASH:-$(command -v bash)}" "$AGENT_INSTALL_SCRIPT" \
  --meta "$META" --scope=s --agents=codex --workspace "$home/workspaces" >"$FIXTURE/out" 2>&1)
assert_file_exists "$home/.agents/skills/agent-publish/SKILL.md"

# 3) 固定计划显式列出发布技能：按计划的版本、来源、摘要照常执行，不被默认排除静默过滤。
home="$FIXTURE/fixed-plan"
mkdir -p "$home"
run_agent_install "$home" --meta "$META" --scope=s \
  --packages-file "$PLAN" --agents=codex >"$FIXTURE/out" 2>&1
assert_file_exists "$home/.agents/skills/agent-publish/SKILL.md"
assert_file_exists "$home/.agents/modules/platform/distribution/publishing/__init__.py"
assert_file_exists "$home/.agents/modules/platform/distribution/resolution/__init__.py"
assert_file_exists "$home/.agents/manifest.lock"
assert_contains 'name: agent-publish' "$home/.agents/manifest.lock"
assert_exists() { [[ -e "$1" || -L "$1" ]] || fail "缺少: $1"; }
assert_exists "$home/.codex/skills/agent-publish"

# 4) 固定计划 + 精确锁（包名选择）：显式发布包照常执行。
home="$FIXTURE/fixed-plan-lock"
mkdir -p "$home"
run_agent_install "$home" --meta "$META" --scope=s \
  --packages agent-publish --lock "$LOCK" --agents=codex >"$FIXTURE/out" 2>&1
assert_file_exists "$home/.agents/skills/agent-publish/SKILL.md"
assert_file_exists "$home/.agents/manifest.lock"
assert_symlink_points_to "$home/.codex/skills/agent-publish" "$home/.agents/skills/agent-publish"

# 5) --packages-file 是固定计划：额外 --packages/--lock 一律组合拒绝（不能混用）。
for extra in "packages" "lock"; do
  home="$FIXTURE/planfile-extra-$extra"
  mkdir -p "$home"
  before="$(snapshot_tree "$home")"
  if [[ "$extra" == packages ]]; then
    if run_agent_install "$home" --meta "$META" --scope=s --packages-file "$PLAN" \
      --packages agent-publish --agents=codex >"$FIXTURE/out" 2>&1; then
      fail "--packages-file 与 --packages 应失败"
    fi
  else
    if run_agent_install "$home" --meta "$META" --scope=s --packages-file "$PLAN" \
      --lock "$LOCK" --agents=codex >"$FIXTURE/out" 2>&1; then
      fail "--packages-file 与 --lock 应失败"
    fi
  fi
  [[ "$(snapshot_tree "$home")" == "$before" ]] || fail "--packages-file 组合冲突发生写入: $extra"
done

# 6) --packages-file 时，AGENT_INSTALL_PACKAGES 路径 token 同样零写入失败。
home="$FIXTURE/planfile-env-path"
mkdir -p "$home"
before="$(snapshot_tree "$home")"
if HOME="$home" AGENT_INSTALL_PACKAGES="$PUBLISH_SKILL" \
  "${BASH:-$(command -v bash)}" "$AGENT_INSTALL_SCRIPT" \
  --meta "$META" --scope=s --packages-file "$PLAN" --agents=codex --workspace "$home/workspaces" >"$FIXTURE/out" 2>&1; then
  fail "--packages-file 时 AGENT_INSTALL_PACKAGES=路径 应失败"
fi
[[ "$(snapshot_tree "$home")" == "$before" ]] || fail "固定计划 + 环境路径 token 发生写入"

# 7) --lock 只收包名：--packages 收到路径 token 时零写入失败。
home="$FIXTURE/lock-path"
mkdir -p "$home"
before="$(snapshot_tree "$home")"
if run_agent_install "$home" --meta "$META" --scope=s \
  --packages "$PUBLISH_SKILL" --lock "$LOCK" --agents=codex >"$FIXTURE/out" 2>&1; then
  fail "--lock 与路径 token 应失败"
fi
[[ "$(snapshot_tree "$home")" == "$before" ]] || fail "--lock 路径 token 发生写入"
assert_contains "包名" "$FIXTURE/out"

# 7b) 固定计划也不能叠加 --from 路径选择，避免计划外的安装入口。
home="$FIXTURE/planfile-from"
mkdir -p "$home"
before="$(snapshot_tree "$home")"
if run_agent_install "$home" --meta "$META" --scope=s --packages-file "$PLAN" \
  --from "$PUBLISH_SKILL" --agents=codex >"$FIXTURE/out" 2>&1; then
  fail "--packages-file 与 --from 应失败"
fi
[[ "$(snapshot_tree "$home")" == "$before" ]] || fail "--packages-file 与 --from 发生写入"

# 8) 固定计划必须校验版本、来源与摘要；篡改计划后零写入拒绝。
for tamper in requested source manifest_digest artifact_digest; do
  home="$FIXTURE/planfile-tamper-$tamper"
  mkdir -p "$home"
  tampered="$FIXTURE/planfile-$tamper.json"
  "$PY" -B - "$PLAN" "$tampered" "$tamper" <<'PYTAMPER'
import json
import sys
from pathlib import Path
plan = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
key = sys.argv[3]
if key == "requested":
    plan["packages"][0]["version"] = "2099.1.1.1"
elif key in {"manifest_digest", "artifact_digest"}:
    plan["packages"][0][key] = "0" * 64
else:
    plan["packages"][0][key] = "/tmp/not-the-declared-source"
Path(sys.argv[2]).write_text(json.dumps(plan) + "\n", encoding="utf-8")
PYTAMPER
  before="$(snapshot_tree "$home")"
  if run_agent_install "$home" --meta "$META" --scope=s \
    --packages-file "$tampered" --agents=codex >"$FIXTURE/out" 2>&1; then
    fail "固定计划 $tamper 篡改应失败"
  fi
  [[ "$(snapshot_tree "$home")" == "$before" ]] || fail "固定计划 $tamper 篡改发生写入"
done

# 9) 固定计划的 requested 必须只含包名；路径 token 即使其余摘要有效也零写入拒绝。
BAD_PLAN="$FIXTURE/bad-requested-plan.json"
"$PY" -B - "$PLAN" "$BAD_PLAN" <<'PYBAD'
import json
import sys
from pathlib import Path
plan = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
plan["requested"] = ["../agent-publish"]
Path(sys.argv[2]).write_text(json.dumps(plan) + "\n", encoding="utf-8")
PYBAD
home="$FIXTURE/planfile-invalid-requested"
mkdir -p "$home"
before="$(snapshot_tree "$home")"
if run_agent_install "$home" --meta "$META" --scope=s \
  --packages-file "$BAD_PLAN" --agents=codex >"$FIXTURE/out" 2>&1; then
  fail "固定计划 requested 路径 token 应失败"
fi
[[ "$(snapshot_tree "$home")" == "$before" ]] || fail "固定计划 invalid requested 发生写入"
assert_contains "requested" "$FIXTURE/out"

pass '冻结入口：固定计划/锁按计划执行，AGENT_INSTALL_PACKAGES 与 --packages-file/--lock 拒绝路径 token 且零写入'
