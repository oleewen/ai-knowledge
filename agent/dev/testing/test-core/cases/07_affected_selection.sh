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
assert_contains 'forbidden-file-refs' "$fixture/out"
assert_contains 'knowledge-validation' "$fixture/out"
assert_not_contains 'kn-build' "$fixture/out"
assert_contains 'integration=0' "$fixture/out"

rm -f "$repo/INDEX-GUIDE.md"
printf 'cross\n' >"$repo/agent/dev/testing/run.sh"
run_affected
assert_contains 'mode=full' "$fixture/out"
assert_contains 'reason=cross-cutting' "$fixture/out"

pass 'Affected 按变更、反向依赖、文档门禁与横切回退选择套件'
