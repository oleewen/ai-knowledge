#!/usr/bin/env bash
set -euo pipefail
TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../test-lib.sh
source "$TEST_DIR/../test-lib.sh"

FIXTURE="$(new_fake_home)"
trap 'rm -rf "$FIXTURE"' EXIT

PY="${TEST_PYTHON:-python3}"
META="$FIXTURE/meta"

# 仅公开 CLI 入口的回归：不调用安装器内部函数，只看进程退出码、错误输出与最终文件系统。
make_publish_meta() {
  local meta="$1"
  make_meta_fixture "$meta"
  mkdir -p "$meta/agent/modules/platform/distribution/catalog" \
    "$meta/agent/modules/platform/distribution/resolution" \
    "$meta/agent/modules/platform/distribution/publishing"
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


expect_zero_write_failure() {
  local home="$1" label="$2"
  shift 2
  local before after
  mkdir -p "$home"
  before="$(snapshot_tree "$home")"
  if env -u AGENT_INSTALL_PACKAGES HOME="$home" \
    "${BASH:-$(command -v bash)}" "$AGENT_INSTALL_SCRIPT" \
    --workspace "$home/workspaces" "$@" >"$FIXTURE/out" 2>&1; then
    fail "$label: 应失败"
  fi
  after="$(snapshot_tree "$home")"
  [[ "$before" == "$after" ]] || fail "$label: 失败时发生了写入"
  assert_not_contains "Traceback" "$FIXTURE/out"
}

make_publish_meta "$META"
PUBLISH_SKILL="$META/agent/skills/agent-publish"
KB_SKILL="$META/agent/skills/kb-publish"

# 1) --from 仍是只接受路径的兼容别名：单技能与父目录均可。
home="$FIXTURE/from-path"
mkdir -p "$home"
run_agent_install "$home" --scope=s --meta "$META" --from "$PUBLISH_SKILL" --agents=codex >"$FIXTURE/out" 2>&1
assert_file_exists "$home/.agents/skills/agent-publish/SKILL.md"
assert_symlink_points_to "$home/.codex/skills/agent-publish" "$home/.agents/skills/agent-publish"

expect_zero_write_failure "$FIXTURE/from-name" "--from 包名" --scope=s --meta "$META" --from agent-publish --agents=codex
assert_contains "不是目录" "$FIXTURE/out"

# 2) 目录优先于包名：同名 token 在存在目录时按路径解释。
precedence="$FIXTURE/precedence"
mkdir -p "$precedence/path-skill"
printf 'name: path-skill\n' >"$precedence/path-skill/SKILL.md"
home="$FIXTURE/precedence-home"
mkdir -p "$home"
(cd "$precedence" && run_agent_install "$home" --scope=s --packages path-skill --agents=codex >"$FIXTURE/out" 2>&1)
assert_file_exists "$home/.agents/skills/path-skill/SKILL.md"

# 3) 参数内逗号分隔同类值、重复 --packages、混用路径/包名、未知/空/间隙 token 零写入失败。
home="$FIXTURE/comma-paths"
mkdir -p "$home"
mkdir -p "$FIXTURE/ext/path-one" "$FIXTURE/ext/path-two"
for name in path-one path-two; do
  printf 'name: %s\n' "$name" >"$FIXTURE/ext/$name/SKILL.md"
  printf 'payload\n' >"$FIXTURE/ext/path-skill-$name"
done
run_agent_install "$home" --scope=s \
  --packages "$FIXTURE/ext/path-one,$FIXTURE/ext/path-two" --agents=codex >"$FIXTURE/out" 2>&1
assert_file_exists "$home/.agents/skills/path-one/SKILL.md"
assert_file_exists "$home/.agents/skills/path-two/SKILL.md"

expect_zero_write_failure "$FIXTURE/dup-option" "重复 --packages" --scope=s --meta "$META" \
  --packages agent-publish --packages kb-publish --agents=codex
assert_contains "重复的 --packages" "$FIXTURE/out"

expect_zero_write_failure "$FIXTURE/mixed-token" "混用路径与包名" --scope=s --meta "$META" \
  --packages "$PUBLISH_SKILL,agent-publish" --agents=codex
assert_contains "不能混用路径和包名" "$FIXTURE/out"

expect_zero_write_failure "$FIXTURE/mixed-option" "混用 --from 路径与 --packages 包名" --scope=s --meta "$META" \
  --from "$PUBLISH_SKILL" --packages agent-publish --agents=codex
assert_contains "不能混用路径和包名" "$FIXTURE/out"

for bad in ",," "agent-publish," "agent-publish,,kb-publish" "missing-token-xyz"; do
  expect_zero_write_failure "$FIXTURE/bad-${bad//[^a-zA-Z0-9]/_}" "无效 token: $bad" \
    --scope=s --meta "$META" --packages "$bad" --agents=codex
done
expect_zero_write_failure "$FIXTURE/empty-packages" "空 --packages" \
  --scope=s --meta "$META" --packages= --agents=codex

# 3b) 只有真实发布技能根（SKILL.md + manifest.yaml）才算显式；空同名目录不得冒充。
empty_publish="$FIXTURE/empty-publish/agent-publish"
mkdir -p "$empty_publish"
expect_zero_write_failure "$FIXTURE/empty-publish-home" "空同名发布目录" \
  --scope=s --meta "$META" --packages "$empty_publish" --agents=codex
assert_contains "无法识别" "$FIXTURE/out"

# 仅含 SKILL.md 的同名目录也不是完整发布技能根，必须在写入前失败。
partial_publish="$FIXTURE/partial-publish/agent-publish"
mkdir -p "$partial_publish"
printf '# incomplete\n' >"$partial_publish/SKILL.md"
expect_zero_write_failure "$FIXTURE/partial-publish-home" "不完整发布技能根" \
  --scope=s --meta "$META" --packages "$partial_publish" --agents=codex
assert_contains "manifest" "$FIXTURE/out"

# 3c) 同名目录只影响普通目录优先判定；显式发布路径仍要求真实技能根。
# 同时确认普通与冻结入口在 cwd 有同名目录时，包名仍按包名解析。
same_name_dir="$FIXTURE/not-a-publish/agent-publish"
mkdir -p "$same_name_dir"
home="$FIXTURE/not-publish-root"
mkdir -p "$home"
if run_agent_install "$home" --scope=s --meta "$META" \
  --packages "$same_name_dir" --agents=codex >"$FIXTURE/out" 2>&1; then
  fail "空同名目录作为显式发布路径应失败"
fi
assert_contains "无法识别" "$FIXTURE/out"

# 坏清单不能作为可推断来源；若全局解析会失败，必须保持零写入。
broken_meta="$FIXTURE/broken-unrelated"
make_publish_meta "$broken_meta"
mkdir -p "$broken_meta/agent/manual"
printf 'not: [valid: yaml\n' >"$broken_meta/agent/manual/manifest.yaml"
broken_skill="$broken_meta/agent/skills/agent-publish"
home="$FIXTURE/broken-unrelated-home"
mkdir -p "$home"
before="$(snapshot_tree "$home")"
if run_agent_install "$home" --scope=s --packages "$broken_skill" --agents=codex >"$FIXTURE/out" 2>&1; then
  fail "坏清单场景不能成功安装"
fi
[[ "$(snapshot_tree "$home")" == "$before" ]] || fail "坏清单失败时发生写入"

# 4) 显式包名与单技能路径都解析完整依赖闭包（含 platform/distribution/publishing）。
for explicit in by-name by-path; do
  home="$FIXTURE/$explicit"
  mkdir -p "$home"
  if [[ "$explicit" == by-name ]]; then
    run_agent_install "$home" --scope=s --meta "$META" --packages kb-publish --agents=codex >"$FIXTURE/out" 2>&1
  else
    run_agent_install "$home" --scope=s --meta "$META" --packages "$KB_SKILL" --agents=codex >"$FIXTURE/out" 2>&1
  fi
  assert_file_exists "$home/.agents/skills/kb-publish/SKILL.md"
  assert_file_exists "$home/.agents/modules/platform/distribution/publishing/__init__.py"
  assert_file_exists "$home/.agents/modules/platform/distribution/resolution/__init__.py"
  assert_file_exists "$home/.agents/manifest.lock"
  assert_contains 'name: kb-publish' "$home/.agents/manifest.lock"
  assert_symlink_points_to "$home/.codex/skills/kb-publish" "$home/.agents/skills/kb-publish"
done

# 5) 元库推断：唯一候选可推断；多候选/无候选在写入前失败。
home="$FIXTURE/infer-unique"
mkdir -p "$home"
run_agent_install "$home" --scope=s --packages "$PUBLISH_SKILL" --agents=codex >"$FIXTURE/out" 2>&1
assert_file_exists "$home/.agents/skills/agent-publish/SKILL.md"
assert_file_exists "$home/.agents/modules/platform/distribution/publishing/__init__.py"

ambiguous_root="$FIXTURE/ambiguous"
mkdir -p "$ambiguous_root/one/agent/skills" "$ambiguous_root/two/agent/skills"
cp -R "$PUBLISH_SKILL" "$ambiguous_root/one/agent/skills/agent-publish"
cp -R "$PUBLISH_SKILL" "$ambiguous_root/two/agent/skills/agent-publish"
expect_zero_write_failure "$FIXTURE/infer-ambiguous" "多候选元库" \
  --scope=s --packages "$ambiguous_root/one/agent/skills/agent-publish" --agents=codex

isolated="$FIXTURE/isolated/agent/skills/agent-publish"
mkdir -p "$isolated"
cp "$PUBLISH_SKILL/SKILL.md" "$isolated/SKILL.md"
cp "$PUBLISH_SKILL/manifest.yaml" "$isolated/manifest.yaml"
expect_zero_write_failure "$FIXTURE/infer-none" "无候选元库" \
  --scope=s --packages "$isolated" --agents=codex
assert_contains "无法推断" "$FIXTURE/out"

# 6) 显式 --meta 优先于路径推断：技能文件来自 A 元库，依赖按 B 元库解析。
other="$FIXTURE/other-meta"
make_publish_meta "$other"
home="$FIXTURE/meta-precedence"
mkdir -p "$home"
run_agent_install "$home" --scope=s --meta "$other" \
  --packages "$PUBLISH_SKILL" --agents=codex >"$FIXTURE/out" 2>&1
assert_contains "$other/agent/skills/agent-publish" "$home/.agents/.agent-install/ownership.json"

pass '公开 CLI 回归：--from 仅路径、目录优先、逗号与重复/混用/无效 token、显式闭包、元库推断与 --meta 优先均符合契约'
