"""08 独立回放。根目录下 PYTHONPATH=agent:agent/dev/integration python -B -m efficiency_replay_08

依据 feature-enterprise-knowledge/spec.md 和 issues/15，编号均属历史案例。
旧树由 enterprise_cutover_14 从 1906be52 解包，候选取运行时工作树。
历史 evidence/acceptance.md 与 15 票记录 34 章 95 节、旧 73 行、42 个原身份。
本轮 history.log (217c32d0, 133 项) 和 downstream.log (b6da867f, 83 项)
只作前批参照。B24/B25 重放检查同根字节恢复、外改及重试，不保证 mtime。
B16 另跑 test_efficiency_replay_08.py，维护者保留前后日志并按失败批次执行回退。
真实联邦、生产、三次可比耗时均未核实，不授权推广。
仅统计实际通过的方法。历史报告、收集预览和耗时均不能放行。
"""
import subprocess
from hashlib import sha256
from pathlib import Path


def cases(module, *methods):
    return {f"test_{module}.py::test_{name}" for name in methods}


CASES = {
    "B01": cases("four_layer_federation", "schema_registers_the_44_entity_types",
                 "all_44_types_land_in_four_layers_and_five_perspectives"),
    "B02": cases("enterprise_cutover_14", "published_chapters", "migrate_archive"),
    "B03": cases("enterprise_business_12", "approved_goal_to_delivery_assignments"),
    "B04": cases("value_responsibility_03", "chain", "unique_stream_owner", "enterprise_value_examples"),
    "B05": cases("enterprise_domains", "domain_chain", "exactly_one_resolved_owner"),
    "B06": cases("enterprise_domains", "decomposition_and_sibling_reuse",
                 "sibling_domain_uses_capability_without_owning_it"),
    "B07": cases("value_responsibility_03", "shared_ec_impact", "only_required_ec_establishes_stage_dependencies"),
    "B08": cases("solution_bootstrap_04", "domains_from_capabilities"),
    "B09": cases("solution_bootstrap_04", "formal_missing_evidence", "reserve_ec_and_exempt_assignment_cannot_replace_core"),
    "B10": cases("solution_bootstrap_04", "non_core_stage_exemption_is_revocable"),
    "B11": cases("solution_bootstrap_04", "stage_responsibility", "binding", "ambiguous_scope"),
    "B12": cases("solution_bootstrap_04", "overlap_blocks_binding_until_stage_disambiguation"),
    "B13": cases("solution_bootstrap_04", "usage_requires_verified_stage_coverage_for_gap",
                 "incomplete_primary_evidence_is_not_a_confirmed_gap"),
    "B14": cases("order_identity_07", "cross_border_order", "missing_evidence"),
    "B15": cases("product_landscape_09", "dimensions_preserve_single_owner_and_derive_domain",
                 "invalid_selections_locate_line_and_dimension"),
    "B16": cases("product_landscape_09", "planned_line_reused_across_solutions_and_partial_coverage"),
    "B17": cases("application_principles_10", "reading_order_and_archive_targets", "order_scope_and_exception"),
    "B18": cases("enterprise_data_11", "chapter_and_archive_order", "standard_scope_against_lineage"),
    "B19": cases("platform_supply_12", "portfolio", "adoption", "enterprise_policy", "platform_governance"),
    "B20": cases("technology_catalog_19", "external_platform_without_internal_system_and_catalog_fields_are_known")
           | cases("technology_runtime_11", "runtime_evidence_missing_unverified_and_secret_fails"),
    "B21": cases("order_journey_13", "trade_chain", "fulfilment_and_supply", "navigation_does_not_register_downstream_ids"),
    "B22": cases("order_journey_13", "cancel_chain", "cancel_receipts"),
    "B23": cases("order_journey_13", "two_parcels"),
    "B24": cases("enterprise_cutover_14", "full_preview", "migrate_archive", "rehearsal"),
    "B25": cases("enterprise_cutover_14", "rollback_skips_external_change", "approved_original_change_refuses_cutover", "rehearsal"),
}

DECISIONS = {
    "D01": ("B01",), "D02": ("B01", "B02", "B05"), "D03": ("B02", "B03"),
    "D04": ("B05",), "D05": ("B06",), "D06": ("B07",), "D07": ("B08",),
    "D08": ("B09", "B10"), "D09": ("B11", "B12", "B13"), "D10": ("B02", "B15"),
    "D11": ("B15",), "D12": ("B16",), "D13": ("B14", "B21"),
    "D14": ("B21", "B22", "B23"), "D15": ("B19", "B20", "B21"),
    "D16": ("B02", "B17"), "D17": ("B02", "B18"), "D18": ("B02", "B19", "B20"),
    "D19": ("B21",),  # 四个平级 BS，覆盖 D14 的原总数
}


def targets():
    return set().union(*CASES.values())


def missing(passed):
    return {key: sorted(group - passed) for key, group in CASES.items() if group - passed}


REQUIRED = {"维护者获授权", "保护核对通过", "前批证据可核", "独立验收确认覆盖"}
FALLBACK = {1: "原运行入口", 2: "完整相关回归", 3: "串行调度", 4: "停止验收", 5: "停止推广"}


class Pilot:
    """仅用于一次性临时目录，故障入口退出码由验收侧独立判读。"""

    def __init__(self, batch, root):
        self.batch = batch
        self.root = root
        self.entry = root / "run"
        self.original = self.entry.read_bytes()
        self.trial = f"""# batch {batch}
test ! -e unauthorized || exit 11
test "$(cat protected)" = baseline || exit 12
test "$(cat coverage)" = 25 || exit 13
test ! -e fail || exit 1
""".encode()

    def start(self, checks):
        if (not REQUIRED <= checks or (self.root / "before").exists()
                or self.entry.is_symlink() or self.entry.read_bytes() != self.original):
            return False
        (self.root / "before").write_bytes(self.original)
        (self.root / "protected").write_text("baseline")
        (self.root / "coverage").write_text("25")
        (self.root / "trial").write_bytes(self.trial)
        self.entry.write_bytes(self.trial)
        return True

    def unchanged(self):
        return self.entry.is_file() and not self.entry.is_symlink() and self.entry.read_bytes() == self.trial

    def evaluate(self, minutes):
        if not (self.root / "before").exists() or (self.root / "result").exists():
            raise RuntimeError("需要新授权")
        reason = "入口外改"
        if self.unchanged():
            code = subprocess.run(["sh", "./run"], cwd=self.root, check=False).returncode
            if self.unchanged():
                reason = {0: "待复核", 11: "越权", 12: "保护漂移", 13: "覆盖下降"}.get(code, "未解释失败")
                if code:
                    self.entry.write_bytes(self.original)
        after = self.entry.read_bytes() if self.entry.is_file() and not self.entry.is_symlink() else b""
        (self.root / "after").write_bytes(after)
        (self.root / "result").write_text(f"{minutes} {reason}")
        digests = [sha256(data).hexdigest() for data in (self.original, self.trial, after)]
        print(self.batch, minutes, reason, FALLBACK[self.batch] if after == self.original else "待核实", *digests)
        return reason


def key(nodeid):
    file, *_, method = nodeid.split("::")
    return f"{Path(file).name}::{method}"


class Replay:
    def __init__(self):
        self.selected = set()
        self.passed = set()

    def pytest_collection_modifyitems(self, config, items):
        wanted = targets()
        excluded = [item for item in items if key(item.nodeid) not in wanted]
        config.hook.pytest_deselected(items=excluded)
        items[:] = [item for item in items if key(item.nodeid) in wanted]
        self.selected = {key(item.nodeid) for item in items}

    def pytest_runtest_logreport(self, report):
        if report.when == "call" and report.passed and not hasattr(report, "wasxfail"):
            self.passed.add(key(report.nodeid))


def main():
    import argparse
    import pytest

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", action="store_true", help="仅核对收集，不出验收结论")
    plan = parser.parse_args().plan
    run = Replay()
    files = sorted({str(Path(__file__).with_name(t.split("::")[0])) for t in targets()})
    args = ["-p", "no:cacheprovider", "-q", "--tb=short", *files]
    if plan:
        args.append("--collect-only")
    status = pytest.main(args, plugins=[run])
    gaps = missing(run.selected if plan else run.passed)
    for decision, refs in DECISIONS.items():
        print(decision, *refs)
    for case, methods in CASES.items():
        print(case, "未核实" if plan or case in gaps or status else "通过", *sorted(methods))
    if gaps:
        print("覆盖缺失", gaps)
    if status or gaps:
        print("停止推广，保留原始日志，维护者按失败批次回退", FALLBACK)
    return status or int(bool(gaps))


if __name__ == "__main__":
    raise SystemExit(main())
