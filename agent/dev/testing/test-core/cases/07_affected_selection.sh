#!/usr/bin/env bash
set -euo pipefail
AGENT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
source "$AGENT_ROOT/dev/testing/test-core.sh"

AFFECTED="$AGENT_ROOT/dev/testing/affected.py"
[[ -f "$AFFECTED" ]] || fail "缺少 Affected 选择器: $AFFECTED"

fixture="$(mktemp -d)"
trap 'rm -rf "$fixture"' EXIT
repo="$fixture/repo"
mkdir -p \
  "$repo/agent/skills/kn-build" \
  "$repo/agent/skills/kn-archive" \
  "$repo/agent/modules/knowledge/ontology/model" \
  "$repo/agent/modules/knowledge/authoring/production/build" \
  "$repo/agent/dev/testing" \
  "$repo/docs-root"
mkdir -p "$repo/agent/dev/testing/repository"
cp -R "$AGENT_ROOT/dev/testing/repository/." "$repo/agent/dev/testing/repository/"
cp "$AGENT_ROOT/dev/testing/"{run,test-core,env}.sh "$repo/agent/dev/testing/"
cp -R "$AGENT_ROOT/dev/testing/lib" "$repo/agent/dev/testing/"
cp "$AGENT_ROOT/dev/testing/"{runner,discovery,reporting,affected}.py "$repo/agent/dev/testing/"
mkdir -p "$repo/agent/modules/core/foundation/scripts/lib"
cp "$AGENT_ROOT/modules/core/foundation/scripts/lib/"*.sh "$repo/agent/modules/core/foundation/scripts/lib/"
# 仅列计划，避免基线解析回归时从 Full 内再次启动 Full。
assert_invalid_base() {
  "$PYTHON" -B - "$BASH" "$repo/agent/dev/testing/run.sh" <<'PYTHON'
import subprocess
import sys

run = subprocess.run([*sys.argv[1:], "--affected", "--list", "--affected-base", "no-such-revision"],
                     capture_output=True, text=True, timeout=10)
if run.returncode == 0 or "no-such-revision" not in run.stderr or "影响分析失败" not in run.stderr:
    sys.exit(f"聚合入口未拒绝非法基线: {run}")
PYTHON
}

assert_invalid_base
git -C "$repo" init -q
git -C "$repo" config user.email 'test@example.com'
git -C "$repo" config user.name 'test'
printf 'seed\n' >"$repo/README.md"
printf 'kind: skill\nname: kn-build\ndependencies:\n  knowledge/authoring/production/build: ">=1"\n' >"$repo/agent/skills/kn-build/manifest.yaml"
printf 'kind: skill\nname: kn-archive\ndependencies: {}\n' >"$repo/agent/skills/kn-archive/manifest.yaml"
printf 'kind: module\nname: knowledge/ontology/model\ndependencies: {}\n' >"$repo/agent/modules/knowledge/ontology/model/manifest.yaml"
printf 'kind: module\nname: knowledge/authoring/production/build\ndependencies:\n  knowledge/ontology/model: ">=1"\n' >"$repo/agent/modules/knowledge/authoring/production/build/manifest.yaml"
printf 'print(1)\n' >"$repo/agent/skills/kn-build/build.py"
printf 'print(1)\n' >"$repo/agent/modules/knowledge/ontology/model/terms.py"
mkdir -p "$repo/agent/dev/testing"
for skill in kn-build kn-archive; do
  tests="$repo/agent/skills/$skill/tests"
  mkdir -p "$tests"
  echo "suites: [{id: $skill, runner: bash, path: check.sh}]" >"$tests/suites.yaml"
  echo true >"$tests/check.sh"
done
git -C "$repo" add .
git -C "$repo" commit -qm 'seed'
assert_invalid_base

run_affected() {
  "$PYTHON" -B "$AFFECTED" --root "$repo" "$@" >"$fixture/out"
}

run_affected
assert_contains 'mode=full' "$fixture/out"
assert_contains 'reason=clean' "$fixture/out"

printf 'print(2)\n' >"$repo/agent/skills/kn-build/build.py"
run_affected
assert_contains 'mode=affected' "$fixture/out"
assert_contains 'kn-build' "$fixture/out"
assert_not_contains 'kn-archive' "$fixture/out"
assert_contains 'integration=0' "$fixture/out"

git -C "$repo" checkout -q -- agent/skills/kn-build/build.py
printf 'kind: skill\nname: kn-build\ndependencies:\n  knowledge/authoring/production/build: ">=1"\n# touch\n' >"$repo/agent/skills/kn-build/manifest.yaml"
run_affected
assert_contains 'integration=1' "$fixture/out"

git -C "$repo" checkout -q -- agent/skills/kn-build/manifest.yaml
printf 'print(2)\n' >"$repo/agent/modules/knowledge/ontology/model/terms.py"
run_affected
assert_contains 'kn-build' "$fixture/out"

git -C "$repo" checkout -q -- agent/modules/knowledge/ontology/model/terms.py
printf 'doc\n' >"$repo/INDEX-GUIDE.md"
run_affected
assert_contains 'link-reachable' "$fixture/out"
assert_contains 'knowledge-validation' "$fixture/out"
assert_not_contains 'kn-build' "$fixture/out"
assert_contains 'integration=0' "$fixture/out"

rm -f "$repo/INDEX-GUIDE.md"
printf 'cross\n' >"$repo/agent/dev/testing/run.sh"
run_affected
assert_contains 'mode=full' "$fixture/out"
assert_contains 'reason=cross-cutting' "$fixture/out"


# Git 树内的解析失败不得伪装成非 Git 回退，须保留诊断并阻断聚合。
printf 'print(2)\n' >"$repo/agent/skills/kn-build/build.py"
if "$PYTHON" -B "$AFFECTED" --root "$repo" --base no-such-revision >"$fixture/invalid.out" 2>&1; then
  fail '无效基线被当作非 Git 回退'
fi
assert_contains 'no-such-revision' "$fixture/invalid.out"
assert_not_contains 'reason=not-git' "$fixture/invalid.out"
# 同一夹具使用合法基线时，选集恢复且不被诊断污染。
run_affected
assert_contains 'reason=cross-cutting' "$fixture/out"
assert_not_contains '影响分析解析失败' "$fixture/out"
git -C "$repo" checkout -q -- agent/dev/testing/run.sh
# 技能依赖模块时，底层模块变更仍应触达完整技能身份。
printf 'print(3)\n' >"$repo/agent/modules/knowledge/authoring/production/build/terms.py"
run_affected() {
  "$PYTHON" -B "$AFFECTED" --root "$repo" "$@" >"$fixture/out"
}
run_affected
assert_contains 'skill:kn-build:kn-build' "$fixture/out"
assert_not_contains 'skill:kn-archive:kn-archive' "$fixture/out"
"$PYTHON" -B -c 'import sys; from pathlib import Path; Path(sys.argv[1]).unlink()' "$repo/agent/modules/knowledge/authoring/production/build/terms.py"



# 同名模块与技能是不同身份，反向依赖不能越 kind 串扰。
shared="$repo/agent/dev/testing/shared-kind"
mkdir -p "$shared/agent/dev/testing" "$shared/agent/modules/same/tests" "$shared/agent/skills/same/tests" \
  "$shared/agent/skills/consumer/tests"
cp "$AGENT_ROOT/dev/testing/"{discovery,runner,affected}.py "$shared/agent/dev/testing/"
printf 'kind: module\nname: same\ndependencies: {}\n' >"$shared/agent/modules/same/manifest.yaml"
printf 'kind: skill\nname: same\ndependencies: {}\n' >"$shared/agent/skills/same/manifest.yaml"
printf 'kind: skill\nname: consumer\ndependencies: {same: "*"}\n' >"$shared/agent/skills/consumer/manifest.yaml"
for dir in "$shared/agent/modules/same" "$shared/agent/skills/same" "$shared/agent/skills/consumer"; do
  echo "suites: [{id: check, runner: bash, path: check.sh}]" >"$dir/tests/suites.yaml"
  echo "echo $(basename "$dir") module-or-skill-check" >"$dir/tests/check.sh"
done
git -C "$shared" init -q
git -C "$shared" config user.email 'test@example.com'
git -C "$shared" config user.name 'test'
git -C "$shared" add .
git -C "$shared" commit -qm seed
run_affected() {
  "$PYTHON" -B "$AFFECTED" --root "$shared" "$@" >"$fixture/out"
}
run_affected
assert_contains 'reason=clean' "$fixture/out"
printf 'change\n' >"$shared/agent/modules/same/input"
run_affected
assert_contains 'mode=affected' "$fixture/out"
assert_contains 'module:same:check' "$fixture/out"
assert_not_contains 'skill:same:check' "$fixture/out"
assert_not_contains 'skill:consumer:check' "$fixture/out"
"$PYTHON" -B -c 'import sys; from pathlib import Path; Path(sys.argv[1]).unlink()' "$shared/agent/modules/same/input"
printf 'change\n' >"$shared/agent/skills/same/input"
run_affected
assert_contains 'skill:same:check' "$fixture/out"
assert_contains 'skill:consumer:check' "$fixture/out"
assert_not_contains 'module:same:check' "$fixture/out"
for identity in module:same:check skill:same:check; do
  "$PYTHON" -B "$shared/agent/dev/testing/discovery.py" "$shared" --suite "$identity" >"$fixture/run-$identity"
  assert_contains 'module-or-skill-check' "$fixture/run-$identity"
done

pass 'Affected 按变更、反向依赖、文档门禁与横切回退选择套件'
