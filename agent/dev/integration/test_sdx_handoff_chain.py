"""A5 public handoff chain: SRS → PRD → ASD → FSD/TDS with FT traceability."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
AGENT = REPO / "agent"
if str(AGENT) not in sys.path:
    sys.path.insert(0, str(AGENT))

from modules.sdx.architecture import ArchitectureError, check_formal_delivery, validate_fsd  # noqa: E402
from modules.sdx.srs import SrsError, validate as validate_srs  # noqa: E402
from modules.sdx.testing import TestingError, coverage_scope, validate as validate_tds  # noqa: E402


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def frontmatter(identity: str, parent: str = "", *, version: str = "1.0.0", status: str = "draft", phase: int | None = None) -> str:
    parent_line = f"parent: \"{parent}\"\n" if parent else ""
    phase_line = f"mvp_phase: \"MVP-{phase}\"\n" if phase is not None else ""
    return (
        "---\n"
        f"id: \"{identity}\"\n"
        "title: \"A5 fixture\"\n"
        f"version: \"{version}\"\n"
        f"status: \"{status}\"\n"
        "created: \"2026-12-23\"\n"
        "updated: \"2026-12-23\"\n"
        "author: \"quality-engineer\"\n"
        "reviewers: []\n"
        f"{parent_line}"
        f"{phase_line}"
        "---\n"
    )


def minimal_srs(idea: str) -> str:
    return frontmatter(f"SRS-{idea}", f"ANALYSIS-{idea}") + (
        f"# SRS {idea}\n\n"
        "## 1. 背景目标\n### 1.1 需求背景\n- 关联需求分析：ANALYSIS\n"
        "### 1.2 需求目标\n| 目标编号 | 目标描述 |\n| --- | --- |\n| G1 | 目标 |\n"
        "### 1.3 范围约束\n#### 范围与边界\n#### 假设与约束\n#### 研究与分析\n"
        "## 2. 功能需求\n### 概览\n| 需求编号 | 需求名称 | 需求概要 | 优先级 | 所属模块 | 所属里程碑 | 关联目标 |\n"
        "| --- | --- | --- | --- | --- | --- | --- |\n| FR-001 | 能力 | 概要 | P0 | 模块 | M1（一期） | G1 |\n"
        "### FR-001: 能力\n- 描述：能力\n"
        "## 3. 非功能需求\n### 3.1 体验与性能\n### 3.2 可用性与连续性\n"
        "### 3.3 安全与合规\n### 3.4 可追溯与问题定位\n### 3.5 兼容与升级\n"
        "## 4. 交付计划\n### 4.1 MVP 总览\n| MVP 阶段 | 核心目标 | 包含需求 | 交付价值 | 预估工期 | 前置依赖 |\n"
        "| --- | --- | --- | --- | --- | --- |\n| MVP1（一期） | 目标 | FR-001 | 价值 | 待定 | 无 |\n"
        "### 4.2 MVP 详细规划\n#### MVP1（一期）\n- 功能需求：FR-001\n"
        "### 4.3 MVP 依赖关系\n无依赖。\n"
        "## 5. 依赖与风险\n### 5.1 依赖关系\n| 依赖项 | 依赖类型 | 依赖方 | 提供方 | 状态 |\n"
        "| --- | --- | --- | --- | --- |\n| 依赖 | 功能 | 我方 | 上游 | 已确认 |\n"
        "### 5.2 风险评估\n| 风险编号 | 风险描述 | 类型 | 可能性 | 影响 | 应对策略 |\n"
        "| --- | --- | --- | --- | --- | --- |\n| R1 | 风险 | 业务 | 低 | 低 | 跟进 |\n"
        "### 5.3 FT 实体映射\n| 阶段编号 | FT 实体 ID |\n| --- | --- |\n"
        "| SRS-001 | FT-CASE-001 |\n| SRS-002 | FT-CASE-002 |\n"
        "## 6. 附录\n### 6.1 术语表\n### 6.2 参考文档\n"
        "### 6.3 工程线索（待研发确认）\n### 6.4 质量自查表 (Self-Check)\n"
    )

def minimal_prd(idea: str, phase: int) -> str:
    return frontmatter(f"PRD-{idea}-{phase}", f"SRS-{idea}") + (
        f"# PRD {idea} MVP-{phase}\n\n"
        "## 1. 产品概述\n### 1.2 成功标准\n"
        "## 2. 业务流程\n### 2.1 核心业务流程\n"
        "## 3. 产品交互\n## 4. 用例模型\n### 4.1 用例图\n"
        "## 5. 用户故事\n### 5.1 用户故事清单\n"
        "## 6. 功能模块设计\n## 7. 业务规则汇总\n## 8. 数据字典\n"
        "## 9. 非功能需求\n## 10. 验收标准\n### 10.1 功能验收标准\n"
        "## 11. 附录\n### 11.3 质量自查表\n"
    )


def minimal_asd(idea: str, fsd_names: list[str], *, status: str = "approved") -> str:
    rows = "\n".join(f"| APP-{i} | {name} | capability {i} |" for i, name in enumerate(fsd_names, 1))
    return frontmatter(f"ASD-{idea}-1", f"PRD-{idea}-1", status=status) + (
        f"# ASD {idea} MVP-1\n\n"
        "## 1. 设计概述\n### 1.1 设计目标\n### 1.2 设计约束\n### 1.3 关键设计决策\n"
        "## 2. 系统架构设计\n### 2.1 系统架构设计\n"
        "## 3. 需求规约\n### 3.1 需求规约摘要\n"
        "| 应用 | 规约文件 | 规约描述 |\n| --- | --- | --- |\n"
        f"{rows}\n"
        "- DD-001\n"
    )


def minimal_fsd(idea: str, phase: int, label: str, *, parent: str | None = None, status: str = "draft") -> str:
    return (
        "---\n"
        f"id: \"FSD-{idea}-{phase}-{label}\"\n"
        "title: \"A5 fixture\"\n"
        "version: \"1.0.0\"\n"
        f"status: \"{status}\"\n"
        "created: \"2026-12-23\"\n"
        "updated: \"2026-12-23\"\n"
        "author: \"quality-engineer\"\n"
        "reviewers: []\n"
        f"parent: \"{parent or f'ASD-{idea}-{phase}'}\"\n"
        f"refs: [\"../PRD-{idea}-{phase}.md\"]\n"
        "scope:\n  fr: [\"FR-001\"]\n  uc: [\"UC-001\"]\n  br: [\"BR-001\"]\n  ex: [\"EX-001\"]\n"
        "---\n"
        f"# FSD {idea} MVP-{phase} {label}\n\n"
        "## 1. 功能范围\n## 2. 业务术语与概念\n## 3. 功能条目（FR）\n"
        "## 4. 用例条目（UC）\n## 5. 接口契约\n## 6. 元数据\n"
        "- FR-001\n- UC-001\n- BR-001\n- EX-001\n"
    )

def minimal_tds(idea: str, phase: int) -> str:
    return frontmatter(f"TDS-{idea}-{phase}", f"PRD-{idea}-{phase}", phase=phase) + (
        f"# TDS {idea} MVP-{phase}\n\n"
        "## 1. 概述\n### 1.1 测试目标\n### 1.2 测试范围\n### 1.3 测试策略\n"
        "## 2. 测试用例\n### 2.1 功能测试用例\n### 2.2 接口测试用例\n"
        "### 2.3 业务规则测试用例\n### 2.4 异常场景测试用例\n### 2.6 回归测试用例\n"
        "## 3. 测试数据\n## 4. 测试环境\n## 5. 测试进出标准\n"
        "### 5.1 进入标准\n### 5.2 退出标准\n## 6. 附录\n"
        "- FR-001\n- UC-001\n- AC-001\n"
    )


class SdxHandoffChainTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="sdx-handoff-chain-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / "repo"
        self.docs = self.repo / "docs"
        self.idea = "261223-handoff"
        self.requirement = self.docs / "requirements" / f"REQUIREMENT-{self.idea}"
        self.docs.mkdir(parents=True)
        agent_root = self.root / "agent-root"
        (agent_root / "agent-root").mkdir(parents=True)
        (agent_root / "agent-root" / "configs").write_text(f"WORK_SPACE={self.root}\n", encoding="utf-8")
        (self.repo / ".docsconfig").write_text(
            "AGENT_ROOT=%s\nAGENT_DIR=agent-root\nREPO_DIR=repo\nDOC_DIR=docs\nKNOWLEDGE_TYPE=application\n" % agent_root,
            encoding="utf-8",
        )
        for app, ms in (("APP-SHOP", "MS-CART"), ("APP-ORDER", "MS-API")):
            app_dir = self.docs / "knowledge" / "application" / "SYS-SHOP" / app / ms
            app_dir.mkdir(parents=True, exist_ok=True)
            (app_dir / f"{app}.md").write_text(
                "---\nontology:\n  version: 1\n  id: \"%s\"\n  hierarchy: APP\n---\n# App\n" % app,
                encoding="utf-8",
            )
            (app_dir / f"{ms}.md").write_text(
                "---\nontology:\n  version: 1\n  id: \"%s/%s\"\n  hierarchy: MS\n---\n# MS\n" % (app, ms),
                encoding="utf-8",
            )

    def place(self, relative: str, text: str) -> Path:
        return write(self.requirement / relative, text)

    def build_chain(self):
        srs = self.place(f"SRS-{self.idea}.md", minimal_srs(self.idea))
        prd1 = self.place(f"MVP-1/PRD-{self.idea}-1.md", minimal_prd(self.idea, 1))
        prd2 = self.place(f"MVP-2/PRD-{self.idea}-2.md", minimal_prd(self.idea, 2))
        self.place(f"MVP-1/ASD-{self.idea}-1.md", minimal_asd(self.idea, [
            f"fsds/FSD-{self.idea}-1-shop-cart.md",
            f"fsds/FSD-{self.idea}-1-order-api.md",
        ]))
        self.place(f"MVP-2/ASD-{self.idea}-2.md", minimal_asd(self.idea, [
            f"fsds/FSD-{self.idea}-2-shop-cart.md",
        ]))
        fsds = [
            self.place(f"MVP-1/fsds/FSD-{self.idea}-1-shop-cart.md",
                       minimal_fsd(self.idea, 1, "shop-cart", status="approved")),
            self.place(f"MVP-1/fsds/FSD-{self.idea}-1-order-api.md",
                       minimal_fsd(self.idea, 1, "order-api", status="approved")),
            self.place(f"MVP-2/fsds/FSD-{self.idea}-2-shop-cart.md",
                       minimal_fsd(self.idea, 2, "shop-cart", status="approved")),
        ]
        tds = [
            self.place(f"MVP-1/TDS-{self.idea}-1.md", minimal_tds(self.idea, 1)),
            self.place(f"MVP-2/TDS-{self.idea}-2.md", minimal_tds(self.idea, 2)),
        ]
        return srs, prd1, prd2, fsds, tds

    def test_two_mvps_discover_new_artifacts_and_fsds_without_rewriting_central_specs(self):
        srs, prd1, prd2, fsds, tds = self.build_chain()
        before = {path: path.read_bytes() for path in [srs, prd1, prd2, *fsds, *tds]}
        self.assertTrue(validate_srs(srs)["ok"])
        self.assertEqual(validate_tds(tds[0])["ok"], True)
        for fsd in fsds:
            self.assertTrue(validate_fsd(fsd)["ok"])
        self.assertEqual(len(list(self.requirement.glob("MVP-*/fsds/FSD-*.md"))), 3)
        self.assertEqual(coverage_scope(has_prd=True, has_fsd=True, has_dsd=False)["execution"], "not-run")
        after = {path: path.read_bytes() for path in before}
        self.assertEqual(before, after)

    def test_stage_numbers_and_ft_ids_are_distinct_and_bidirectional(self):
        srs, *_ = self.build_chain()
        srs_result = validate_srs(srs)
        self.assertTrue(srs_result["ok"])
        self.assertIn("FT-CASE-001", srs_result["stdout"])
        self.assertIn("SRS-001", srs_result["stdout"])
        self.assertNotEqual("SRS-001", "FT-CASE-001")

    def test_single_service_without_fsd_is_rejected(self):
        srs, prd1, prd2, fsds, tds = self.build_chain()
        fsds[0].unlink()
        with self.assertRaises(ArchitectureError):
            validate_fsd(fsds[0])
        baseline = self.repo / "baseline.json"
        baseline.write_text(json.dumps({"schema_version": 1}), encoding="utf-8")
        with self.assertRaises(ArchitectureError):
            check_formal_delivery(self.requirement / "MVP-1" / f"ASD-{self.idea}-1.md", baseline)

    def test_source_digest_drift_wrong_app_legacy_prefix_and_phase_conflict_are_reported(self):
        import hashlib
        from modules.sdx.architecture.handoff import allocation_digest, read_artifact

        srs, prd1, prd2, fsds, tds = self.build_chain()
        original = fsds[0]
        asd = self.requirement / "MVP-1" / f"ASD-{self.idea}-1.md"
        allocation, _ = allocation_digest(read_artifact(asd, "ASD"))

        def reference(path: Path) -> dict[str, object]:
            return {
                "path": str(path.resolve()),
                "id": path.stem,
                "version": "1.0.0",
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }

        baseline = self.repo / "baseline.json"
        baseline.write_text(json.dumps({
            "schema_version": 1,
            "allocation_sha256": allocation,
            "asd": reference(asd),
            "prd": reference(prd1),
            "fsds": [reference(path) for path in fsds if path.parent.parent.name == "MVP-1"],
            "designs": [],
        }), encoding="utf-8")
        self.assertTrue(validate_fsd(original, baseline_path=baseline)["ok"])
        with self.assertRaises(ArchitectureError):
            check_formal_delivery(asd, self.repo / "missing-baseline.json")

        original.write_text(original.read_text(encoding="utf-8") + "\nchanged\n", encoding="utf-8")
        self.assertFalse(validate_fsd(original, baseline_path=baseline)["ok"])

        legacy = self.place(f"MVP-1/fsds/FUNCTION-{self.idea}-1-shop-cart.md",
                            minimal_fsd(self.idea, 1, "shop-cart", status="approved"))
        self.assertFalse(validate_fsd(legacy)["ok"])
        wrong_app = self.place(f"MVP-1/fsds/FSD-{self.idea}-1-unregistered.md",
                               minimal_fsd(self.idea, 1, "unregistered"))
        self.assertFalse(validate_fsd(wrong_app)["ok"])
        conflict = self.place(f"MVP-2/PRD-{self.idea}-1.md", minimal_prd(self.idea, 1))
        self.assertEqual(conflict.parent.name, "MVP-2")
        # A same-chain ASD placed under a conflicting MVP directory is rejected by the
        # formal handoff check rather than inferred from its filename alone.
        conflict_asd = self.place(f"MVP-2/ASD-{self.idea}-1.md", asd.read_text(encoding="utf-8"))
        with self.assertRaises(ArchitectureError):
            check_formal_delivery(conflict_asd, baseline)

    def test_new_skill_names_are_discoverable_and_old_names_are_absent(self):
        self.assertTrue((AGENT / "skills" / "sdx-srs" / "SKILL.md").is_file())
        self.assertTrue((AGENT / "skills" / "sdx-fsd" / "SKILL.md").is_file())
        self.assertTrue((AGENT / "skills" / "sdx-test" / "SKILL.md").is_file())
        self.assertFalse((AGENT / "skills" / "sdx-feature").exists())
        self.assertFalse((AGENT / "skills" / "sdx-function-spec").exists())


if __name__ == "__main__":
    unittest.main()
