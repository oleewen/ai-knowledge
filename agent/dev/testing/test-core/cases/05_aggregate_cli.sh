#!/usr/bin/env bash
set -euo pipefail
AGENT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
META_SRC="$(cd "$AGENT_ROOT/.." && pwd)"
TESTING="$AGENT_ROOT/dev/testing"
source "$TESTING/test-core.sh"

fixture="$(mktemp -d)"
trap 'rm -rf "$fixture"' EXIT
mkdir -p \
  "$fixture/agent/dev/testing/lib" \
  "$fixture/agent/modules/core/foundation/scripts/lib"
# 夹具物化聚合入口依赖：foundation lib + testing test-core/lib + 仓库策略/入口
# 只复制运行库，避免自动发现真实包内套件。
cp "$META_SRC/agent/modules/core/foundation/scripts/lib/"*.sh "$fixture/agent/modules/core/foundation/scripts/lib/"
cp "$TESTING/"{test-core,env}.sh "$fixture/agent/dev/testing/"
cp "$TESTING/lib/"{assertions,runner}.sh "$fixture/agent/dev/testing/lib/"
cp -R "$TESTING/repository" "$fixture/agent/dev/testing/"
cp "$TESTING/high_risk_acceptance.py" "$fixture/agent/dev/testing/high_risk_acceptance.py"
cp -R "$META_SRC/agent/dev/evaluation" "$fixture/agent/dev/evaluation"
cp "$TESTING/run.sh" "$fixture/agent/dev/testing/run.sh"
cp "$TESTING/"{runner,discovery,reporting,case_runner}.py "$fixture/agent/dev/testing/"
[[ -f "$TESTING/affected.py" ]] && cp "$TESTING/affected.py" "$fixture/agent/dev/testing/affected.py"

aggregate="$fixture/agent/dev/testing/run.sh"

expected_quick=$'bash-guard\nshared-config\nshared-io\nshared-runtime\ntest-core\ntesting-tests\nkb-publish\nlink-reachable\nknowledge-validation\nfederation-write\nkb-link\nkn-ontology\nagent-install\nbootstrap\nkn-agent'
skill_suites=(kb-install kb-upgrade kn-index sdx-analysis sdx-srs sdx-prd sdx-architecture sdx-fsd sdx-design sdx-test sdx-solution sdx-domain-division sdx-decision sdx-review sdx-architecture-asd sdx-fsd-validate sdx-design-validate sdx-test-validate sdx-analysis-validate sdx-solution-validate sdx-srs-validate sdx-prd-validate sdx-domains-validate kn-archive kn-build kn-distill doc-merge doc-revise doc-simplify kn-tag agent-upgrade agent-remove agent-publish kb-reset kn-extract kn-review doc-review)
expected_full="${expected_quick}"$'\n'"$(printf '%s\n' "${skill_suites[@]}")"
# 冻结切换前的短名集合，只比较计划，不重复执行真实套件。
for mode in quick full; do
  expected="expected_$mode"
  "$BASH" "$TESTING/run.sh" --list "--$mode" --no-integration >"$fixture/plan"
  [[ -z "$(sort "$fixture/plan" | uniq -d)" ]] || fail "$mode 重复派发"
  if grep -Fxq agent-repair "$fixture/plan"; then fail "$mode 仍派发退役的修复入口"; fi
  missing="$(comm -23 <(sort <<<"${!expected}") <(sort "$fixture/plan"))"
  [[ -z "$missing" ]] || fail "$mode 漏掉旧套件 $missing"
done
python3 - "$fixture" <<'PY'
from pathlib import Path
import sys

fixture = Path(sys.argv[1])
def write_stub(path: Path, suite_name: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        f'printf "%s\\n" {suite_name!r} >>"${{SUITE_TRACE:?}}"\n'
        f'[[ "${{FAIL_SUITE:-}}" != {suite_name!r} ]]\n',
        encoding="utf-8",
    )
    path.chmod(0o755)

for name in "bash-guard shared-runtime test-core testing-tests link-reachable bootstrap evaluation-routing high-risk-acceptance".split():
    write_stub(fixture / "agent/dev/testing" / name / "run.sh", name)
PY

export SUITE_TRACE="$fixture/trace"
expected_quick=$'bash-guard\nshared-runtime\ntest-core\ntesting-tests\nlink-reachable\nbootstrap\nevaluation-routing\nhigh-risk-acceptance'
expected_full="$expected_quick"
"$BASH" "$aggregate" --help >"$fixture/help"
[[ ! -e "$SUITE_TRACE" ]] || fail '帮助调用执行了套件'
assert_contains 'shared-runtime test-core' "$fixture/help"
grep -F -- '--affected' "$fixture/help" >/dev/null || fail '帮助未列出 --affected'
grep -F -- '--jobs' "$fixture/help" >/dev/null || fail '帮助未列出 --jobs'
grep -F -- '--fail-fast' "$fixture/help" >/dev/null || fail '帮助未列出 --fail-fast'

"$BASH" "$aggregate" --jobs 1 --no-integration >"$fixture/output"
[[ "$(cat "$SUITE_TRACE")" == "$expected_full" ]] || fail '默认入口回退 full 后套件集合或顺序改变'
assert_contains '回退 --full（not-git）' "$fixture/output"
: >"$SUITE_TRACE"
"$BASH" "$aggregate" --quick --jobs 1 --no-integration >"$fixture/output"
[[ "$(cat "$SUITE_TRACE")" == "$expected_quick" ]] || fail 'quick 套件集合或顺序改变'
: >"$SUITE_TRACE"
"$BASH" "$aggregate" --full --jobs 1 --no-integration --results-dir "$fixture/skipped" >"$fixture/output"
assert_contains '未执行' "$fixture/output"
if grep -F '"identity": "integration"' "$fixture/skipped/report.json" >/dev/null; then
  fail '分开取证的 Full 不应包含 Integration 占位'
fi
assert_contains '"complete": true' "$fixture/skipped/report.json"
[[ "$(cat "$SUITE_TRACE")" == "$expected_full" ]] || fail 'full 套件集合或顺序改变'

for selection in test-core agent/dev/testing/test-core/run.sh; do
  : >"$SUITE_TRACE"
  "$BASH" "$aggregate" --suite "$selection" --no-integration >"$fixture/output"
  expected_selection=test-core
  [[ "$(cat "$SUITE_TRACE")" == "$expected_selection" ]] || fail '单套件短名或路径选择失效'
done
: >"$SUITE_TRACE"
if FAIL_SUITE=test-core "$BASH" "$aggregate" --quick --jobs 1 --no-integration >"$fixture/output"; then
  fail '聚合器吞掉失败套件退出码'
fi
[[ "$(cat "$SUITE_TRACE")" == "$expected_quick" ]] || fail '聚合器遇到失败后未继续'
assert_contains '失败套件数: 1' "$fixture/output"
: >"$SUITE_TRACE"
if FAIL_SUITE=bash-guard "$BASH" "$aggregate" --quick --jobs 1 --fail-fast --no-integration >"$fixture/output"; then
  fail 'fail-fast 未传播失败套件退出码'
fi
[[ "$(cat "$SUITE_TRACE")" == "bash-guard" ]] || fail 'fail-fast 在首个失败后仍继续派发'
if "$BASH" "$aggregate" --suite absent --no-integration >"$fixture/output" 2>&1; then
  fail '聚合器接受了缺失套件'
fi

# 默认并行：集合不变，结束时统一汇总。
: >"$SUITE_TRACE"
"$BASH" "$aggregate" --quick --jobs 4 --no-integration >"$fixture/output"
got="$(sort "$SUITE_TRACE")"
want="$(sort <<<"$expected_quick")"
[[ "$got" == "$want" ]] || fail '并行 quick 套件集合改变'
assert_contains '聚合结果' "$fixture/output"
pass '聚合默认 Affected 回退、quick/full、并行、失败继续与 fail-fast 保持'

pkg="$fixture/agent/skills/demo"
mkdir -p "$pkg/tests"
printf 'kind: skill\nname: demo\n' >"$pkg/manifest.yaml"
cat >"$pkg/tests/suites.yaml" <<'YAML'
suites:
  - {id: smoke, runner: bash, path: smoke.sh, tags: [quick]}
  - {id: slow, runner: bash, path: slow.sh}
  - {id: manual, runner: bash, path: manual.sh, tags: [quick, explicit]}
YAML
for id in smoke slow manual; do
  echo "echo $id >>\"\$SUITE_TRACE\"" >"$pkg/tests/$id.sh"
done
for mode in quick full; do
  : >"$SUITE_TRACE"
  "$BASH" "$aggregate" "--$mode" --jobs 1 --no-integration >"$fixture/out"
  want="$expected_quick"$'\nsmoke'
  [[ $mode == quick ]] || want="$expected_full"$'\nsmoke\nslow'
  [[ "$(cat "$SUITE_TRACE")" == "$want" ]] || fail "声明选集错误 $mode"
done

echo 'echo "总计: 2, 通过: 2, 失败: 0"' >"$pkg/tests/manual.sh"
for name in manual skill:demo:manual; do
  "$BASH" "$aggregate" --suite "$name" --results-dir "$fixture/$name" >"$fixture/out-$name" &
  pids+=("$!")
done
for pid in "${pids[@]}"; do wait "$pid"; done
for name in manual skill:demo:manual; do
  "$PYTHON" - "$fixture/$name" <<'PY'
import json
import sys
from pathlib import Path

batch = Path(sys.argv[1])
report = json.loads((batch / "report.json").read_text())
assert report["complete"] and (batch / "exit-code").read_text().strip() == "0"
row, = report["results"]
assert row["identity"] == "skill:demo:manual" and row["status"] == "PASS"
assert row["duration_ms"] >= 0 and not row["diagnostics"]
assert row["details"]["exit_code"] == 0 and row["details"]["cases"] == 2
log, = row["artifacts"]
assert (batch / log).is_file() and log in (batch / "results.tsv").read_text()
PY
done

printf 'echo "Authorization: Bearer private-example-static"\necho "Cookie: session=private-cookie"\necho "Set-Cookie: session=private-set-cookie; Path=/; HttpOnly"\necho "$DEMO_TOKEN"\nexit 7\n' >"$pkg/tests/manual.sh"
if DEMO_TOKEN=private-example-env "$BASH" "$aggregate" --suite manual --results-dir "$fixture/bad" >"$fixture/error"; then
  fail '未传播失败'
fi
grep -F -e 'private-example' -e 'private-cookie' -e 'private-set-cookie' "$fixture/error" "$fixture/bad/"* && fail '泄漏凭据'
assert_contains $'manual\t7\t' "$fixture/bad/results.tsv"

echo 'kill -TERM "$(cat "$SUITE_TRACE.pid")"' >"$pkg/tests/manual.sh"
"$BASH" "$aggregate" --suite manual --results-dir "$fixture/interrupted" >"$fixture/interrupted.out" &
pid=$!
echo "$pid" >"$SUITE_TRACE.pid"
if wait "$pid"; then fail '中断未传播'; fi
assert_contains '"complete": false' "$fixture/interrupted/report.json"

# 通过聚合入口观察菱形依赖，两个分支共享同一消费者。
for name in base left right inferred; do
  dir="$fixture/agent/modules/$name"
  mkdir -p "$dir/tests"
  printf 'kind: module\nname: %s\n' "$name" >"$dir/manifest.yaml"
  if [[ $name != base ]]; then echo 'dependencies: {base: "[1.0.0, 2.0.0)"}' >>"$dir/manifest.yaml"; fi
  if [[ $name == inferred ]]; then
    echo 'echo inferred >>"$SUITE_TRACE"' >"$dir/tests/test_auto.sh"
    continue
  fi
  echo 'suites: [{id: check, runner: bash, path: check.sh}]' >"$dir/tests/suites.yaml"
  echo "echo $name >>\"\$SUITE_TRACE\"" >"$dir/tests/check.sh"
done
printf 'dependencies: {left: "[1.0.0, 2.0.0)"}\ncapabilities: {optional: {right: "[1.0.0, 2.0.0)"}}\n' >>"$pkg/manifest.yaml"
echo 'echo manual >>"$SUITE_TRACE"' >"$pkg/tests/manual.sh"
: >"$SUITE_TRACE"
"$BASH" "$aggregate" --full --jobs 1 --no-integration >"$fixture/out"
want="$(printf '%s\n' "$expected_full" base inferred left right smoke slow | sort)"
[[ "$(sort "$SUITE_TRACE")" == "$want" ]] || fail 'Full 漏掉推断套件、重复或误选显式套件'
# 菱形依赖经两条路径到达同一消费者，只能运行一次。
git -C "$fixture" init -q
printf '/*\n!/agent/\n' >"$fixture/.gitignore"
git -C "$fixture" add agent
git -C "$fixture" -c user.name=test -c user.email=test@example.com commit -qm seed
echo change >"$fixture/agent/modules/base/input"
: >"$SUITE_TRACE"
"$BASH" "$aggregate" --affected --jobs 1 --no-integration >"$fixture/out"
[[ "$(sort "$SUITE_TRACE")" == $'base\ninferred\nleft\nright\nslow\nsmoke' ]] || fail '反向闭包漏测、重复或误选'

echo change >"$fixture/agent/modules/right/input"
git -C "$fixture" add agent/modules/base/input
git -C "$fixture" -c user.name=test -c user.email=test@example.com commit -qm base
: >"$SUITE_TRACE"
"$BASH" "$aggregate" --affected --jobs 1 --no-integration >"$fixture/out"
[[ "$(sort "$SUITE_TRACE")" == $'right\nslow\nsmoke' ]] || fail '能力依赖变更漏测消费者'

echo unknown >"$fixture/agent/unmapped.py"
: >"$SUITE_TRACE"
"$BASH" "$aggregate" --affected --jobs 1 --no-integration >"$fixture/out"
assert_contains '回退 --full（unmapped）' "$fixture/out"
want="$(printf '%s\n' "$expected_full" base inferred left right smoke slow | sort)"
[[ "$(sort "$SUITE_TRACE")" == "$want" ]] || fail '未知范围未运行完整常规集合'

printf 'kind: module\nname: base\ndependencies: [bad]\n' >"$fixture/agent/modules/base/manifest.yaml"
: >"$SUITE_TRACE"
if "$BASH" "$aggregate" --affected --no-integration >"$fixture/out" 2>&1; then
  fail '无效依赖未阻断聚合'
fi
assert_contains 'base/manifest.yaml' "$fixture/out"
[[ ! -s "$SUITE_TRACE" ]] || fail '解析失败后仍运行套件'
# 恢复最后可用的依赖声明，确认同一入口可以重跑。
git -C "$fixture" restore agent/modules/base/manifest.yaml
"$BASH" "$aggregate" --affected --jobs 1 --no-integration >"$fixture/restored"
[[ "$(sort "$SUITE_TRACE")" == "$want" ]] || fail '恢复声明后未重建 Full'

# integration 必须在独立 cwd 运行，避免仓库根的 .docsconfig 污染测试夹具。
mkdir -p "$fixture/agent/dev/integration"
printf 'invalid\n' >"$fixture/.docsconfig"
cat >"$fixture/agent/dev/integration/test_cwd_isolation.py" <<PYEOF
import unittest
from pathlib import Path

class CwdIsolationTests(unittest.TestCase):
    def test_cwd_is_not_repo_root(self):
        self.assertNotEqual(Path.cwd().resolve(), Path(r"${fixture}").resolve())
        self.assertFalse((Path.cwd() / ".docsconfig").exists())

if __name__ == "__main__":
    unittest.main()
PYEOF
"$BASH" "$aggregate" --suite integration --results-dir "$fixture/integration-cwd" >"$fixture/integration-cwd.out" 2>&1
assert_contains '"identity": "integration", "status": "PASS"' "$fixture/integration-cwd/report.json"
