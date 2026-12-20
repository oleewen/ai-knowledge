import tempfile
import unittest
from pathlib import Path

from modules.core.writing import check_title, merge_profile


class WritingTests(unittest.TestCase):
    def test_title_categories(self):
        self.assertEqual(check_title(b"# Guide\n```\n# Example\n```\n", "A"), ())
        self.assertEqual(check_title(b"---\ntitle: Record\n---\nBody\n", "B"), ())
        self.assertEqual(check_title(b"---\ntitle: Index\n---\n# Index\n", "C"), ())
        self.assertIn("MISSING_H1", check_title(b"Body", "A"))
        self.assertIn("MISSING_TITLE", check_title(b"# Record", "B"))

    def test_template_profile(self):
        template = b"---\ntitle: Record\n---\n# Record\n"
        profile, sources = merge_profile(
            {"require_h1": True, "tone": "standard"},
            {"tone": "evidence"}, {"tone": "concise"}, {"tone": "direct"},
            protected=("require_h1",))
        self.assertEqual(sources["tone"], "request")
        self.assertEqual(profile["tone"], "direct")
        self.assertEqual(check_title(template, "B", require_h1=profile["require_h1"]), ())
        with self.assertRaisesRegex(ValueError, "PROTECTED_FIELD"):
            merge_profile({"require_h1": True}, {}, {}, {"require_h1": False},
                          protected=("require_h1",))

    def test_locate_published_index_and_missing_handoff(self):
        from modules.core.writing import locate_published_index, preview_entry_maintenance

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            missing = locate_published_index(root)
            self.assertFalse(missing["found"])
            self.assertEqual(missing["handoff"], "kn-index")
            plan = preview_entry_maintenance(root, output="readme")
            self.assertEqual(plan["handoff"], "kn-index")
            self.assertFalse(plan["writes"])
            (root / "INDEX-GUIDE.md").write_text("# Guide\n", encoding="utf-8")
            found = locate_published_index(root)
            self.assertTrue(found["found"])
            self.assertEqual(found["path"], "INDEX-GUIDE.md")
            preview = preview_entry_maintenance(root, output="both")
            self.assertTrue(preview["index_found"])
            self.assertEqual(preview["files"], ["README.md", "AGENTS.md"])
            self.assertFalse(preview["writes"])

    def test_validate_entry_files_reports_missing_index(self):
        from modules.core.writing import validate_entry_files

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text("# App\n", encoding="utf-8")
            report = validate_entry_files(root, output="readme")
            self.assertGreater(report["errors"], 0)
            self.assertTrue(any("INDEX-GUIDE" in item for item in report["messages"]))

    def test_simplify_keeps_facts_exceptions_and_numbering(self):
        from modules.core.writing import WritingError, apply_simplify, preview_simplify

        original = (
            "# Guide\n\n"
            "## 1. Scope\n\n"
            "支付必须先授权。例外：内部对账可跳过。\n\n"
            "套话套话套话。\n"
        )
        proposed = (
            "# Guide\n\n"
            "## 1. Scope\n\n"
            "支付必须先授权。例外：内部对账可跳过。\n"
        )
        preview = preview_simplify(original, proposed)
        self.assertFalse(preview["writes"])
        self.assertTrue(preview["ok"])
        self.assertTrue(any("对账" in item or "例外" in item or "跳过" in item for item in preview["protected"]))
        with self.assertRaises(WritingError):
            apply_simplify(original, proposed, authorized=False)
        result = apply_simplify(original, proposed, authorized=True)
        self.assertEqual(result, proposed)
        dropped = "# Guide\n\n## 1. Scope\n\n支付必须先授权。\n"
        blocked = preview_simplify(original, dropped)
        self.assertFalse(blocked["ok"])
        with self.assertRaises(WritingError):
            apply_simplify(original, dropped, authorized=True)
        renumbered = proposed.replace("## 1. Scope", "## Scope")
        self.assertFalse(preview_simplify(original, renumbered)["ok"])

    def test_simplify_dedup_requires_confirmed_citation_source(self):
        from modules.core.writing import WritingError, require_citation_source

        with self.assertRaises(WritingError):
            require_citation_source(confirmed=False)
        require_citation_source(confirmed=True)

    def test_review_expression_is_read_only(self):
        from modules.core.writing import review_expression

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "guide.md"
            original = "Body without heading.\n\nSee [missing](no-such.md).\n"
            target.write_text(original, encoding="utf-8")
            report = review_expression(original, path=str(target), category="A")
            self.assertFalse(report["writes"])
            for key in ("scope", "issues", "evidence", "severity", "impact", "suggestions", "unverified"):
                self.assertIn(key, report)
            self.assertTrue(report["issues"])
            self.assertEqual(target.read_text(encoding="utf-8"), original)
            self.assertIn("machine", report)
            self.assertIn("semantic", report)

    def test_simplify_keeps_unmarked_facts_and_allows_rewording(self):
        from modules.core.writing import WritingError, apply_simplify, preview_simplify

        original = (
            "# Guide\n\n"
            "超时时间为 30 秒。\n\n"
            "支付必须先授权。例外：内部对账可跳过。\n\n"
            "```\nkeep-command --flag\n```\n"
        )
        dropped_fact = (
            "# Guide\n\n"
            "支付必须先授权。例外：内部对账可跳过。\n\n"
            "```\nkeep-command --flag\n```\n"
        )
        self.assertFalse(preview_simplify(original, dropped_fact)["ok"])
        with self.assertRaises(WritingError):
            apply_simplify(original, dropped_fact, authorized=True)
        reworded = (
            "# Guide\n\n"
            "超时时间为 30 秒。\n\n"
            "须先授权后才能支付。例外：内部对账可跳过。\n\n"
            "```\nkeep-command --flag\n```\n"
        )
        self.assertTrue(preview_simplify(original, reworded)["ok"])
        dropped_code = (
            "# Guide\n\n"
            "超时时间为 30 秒。\n\n"
            "支付必须先授权。例外：内部对账可跳过。\n"
        )
        self.assertFalse(preview_simplify(original, dropped_code)["ok"])
        self.assertFalse(
            preview_simplify(original, dropped_fact, semantic_authorized=True)["ok"]
        )

    def test_simplify_rejects_dropped_units_despite_substring_overlap(self):
        from modules.core.writing import preview_simplify

        numbered = (
            "# Guide\n\n"
            "## 1. Scope\n\n"
            "超时时间为 10 秒。\n"
        )
        dropped_heading = "# Guide\n\n## Scope\n\n超时时间为 10 秒。\n"
        self.assertFalse(preview_simplify(numbered, dropped_heading)["ok"])
        duplicated = (
            "# Guide\n\n"
            "超时时间为 30 秒。\n\n"
            "超时后等待 30 秒再试，时间为准。\n"
        )
        dropped_first = "# Guide\n\n超时后等待 30 秒再试，时间为准。\n"
        self.assertFalse(preview_simplify(duplicated, dropped_first)["ok"])
        fenced = "# Guide\n\n```\nkeep-command --flag\n```\n"
        unfenced = "# Guide\n\nkeep-command --flag\n"
        self.assertFalse(preview_simplify(fenced, unfenced)["ok"])

    def test_simplify_rejects_dropped_unnumbered_headings(self):
        from modules.core.writing import preview_simplify

        original = "# Guide\n\n## Payment\n\nBody stays.\n"
        dropped_section = "# Guide\n\nBody stays.\n"
        dropped_h1 = "## Payment\n\nBody stays.\n"
        self.assertFalse(preview_simplify(original, dropped_section)["ok"])
        self.assertFalse(preview_simplify(original, dropped_h1)["ok"])
        heading_as_body = "# Guide\n\nPayment\n\nBody stays.\n"
        self.assertFalse(preview_simplify(original, heading_as_body)["ok"])
        self.assertTrue(preview_simplify(original, original)["ok"])

    def test_simplify_rejects_dropped_constraint_despite_shared_anchors(self):
        from modules.core.writing import preview_simplify

        original = (
            "# Guide\n\n"
            "支付必须先授权。\n\n"
            "支付失败时通知授权人。\n"
        )
        dropped_constraint = "# Guide\n\n支付失败时通知授权人。\n"
        self.assertFalse(preview_simplify(original, dropped_constraint)["ok"])
        reworded = (
            "# Guide\n\n"
            "须先授权后才能支付。\n\n"
            "支付失败时通知授权人。\n"
        )
        self.assertTrue(preview_simplify(original, reworded)["ok"])

    def test_simplify_rejects_dropped_or_inverted_must_and_exception(self):
        from modules.core.writing import preview_simplify

        original = (
            "# Guide\n\n"
            "支付必须先授权。\n\n"
            "支付失败时通知授权人。\n"
        )
        fragment = "# Guide\n\n先授权。\n\n支付失败时通知授权人。\n"
        inverted_must = "# Guide\n\n先授权即可跳过。\n\n支付失败时通知授权人。\n"
        replaced_must = "# Guide\n\n支付先完成对账。\n\n支付失败时通知授权人。\n"
        self.assertFalse(preview_simplify(original, fragment)["ok"])
        self.assertFalse(preview_simplify(original, inverted_must)["ok"])
        self.assertFalse(preview_simplify(original, replaced_must)["ok"])
        exception_original = (
            "# Guide\n\n"
            "例外：内部对账可跳过。\n\n"
            "内部对账需要记录。\n"
        )
        inverted_exception = "# Guide\n\n内部对账可延后。\n\n内部对账需要记录。\n"
        self.assertFalse(preview_simplify(exception_original, inverted_exception)["ok"])
        reworded = (
            "# Guide\n\n"
            "须先授权后才能支付。\n\n"
            "支付失败时通知授权人。\n"
        )
        self.assertTrue(preview_simplify(original, reworded)["ok"])
        self.assertTrue(preview_simplify(original, original)["ok"])
        self.assertTrue(preview_simplify(exception_original, exception_original)["ok"])

    def test_simplify_rejects_substring_modality_inversions(self):
        from modules.core.writing import WritingError, apply_simplify, preview_simplify

        original = (
            "# Guide\n\n"
            "支付必须先授权。\n\n"
            "支付失败时通知授权人。\n"
        )
        must_inversions = (
            "# Guide\n\n支付先授权不是必须的。\n\n支付失败时通知授权人。\n",
            "# Guide\n\n并非必须。\n\n支付失败时通知授权人。\n",
            "# Guide\n\n非必须。\n\n支付失败时通知授权人。\n",
            "# Guide\n\n支付先授权并非必须。\n\n支付失败时通知授权人。\n",
            "# Guide\n\n支付先授权非必须。\n\n支付失败时通知授权人。\n",
            "# Guide\n\n支付先授权须知。\n\n支付失败时通知授权人。\n",
        )
        for proposed in must_inversions:
            with self.subTest(proposed=proposed):
                preview = preview_simplify(original, proposed)
                self.assertFalse(preview["ok"])
                self.assertFalse(
                    preview_simplify(original, proposed, semantic_authorized=True)["ok"]
                )
                with self.assertRaises(WritingError):
                    apply_simplify(original, proposed, authorized=True)
        reworded = (
            "# Guide\n\n"
            "须先授权后才能支付。\n\n"
            "支付失败时通知授权人。\n"
        )
        self.assertTrue(preview_simplify(original, reworded)["ok"])
        self.assertEqual(
            apply_simplify(original, reworded, authorized=True),
            reworded,
        )

        exception_original = (
            "# Guide\n\n"
            "例外：内部对账可跳过。\n\n"
            "内部对账需要记录。\n"
        )
        exception_inversions = (
            "# Guide\n\n例外：内部对账不可跳过。\n\n内部对账需要记录。\n",
            "# Guide\n\n例外：内部对账不得跳过。\n\n内部对账需要记录。\n",
            "# Guide\n\n例外：内部对账禁止跳过。\n\n内部对账需要记录。\n",
        )
        for proposed in exception_inversions:
            with self.subTest(proposed=proposed):
                self.assertFalse(preview_simplify(exception_original, proposed)["ok"])
                self.assertFalse(
                    preview_simplify(
                        exception_original, proposed, semantic_authorized=True
                    )["ok"]
                )

        forbid_original = "# Guide\n\n禁止跳过审批。\n"
        forbid_inverted = "# Guide\n\n跳过审批不是禁止的。\n"
        self.assertFalse(preview_simplify(forbid_original, forbid_inverted)["ok"])
        self.assertFalse(
            preview_simplify(
                forbid_original, forbid_inverted, semantic_authorized=True
            )["ok"]
        )
        self.assertTrue(preview_simplify(forbid_original, forbid_original)["ok"])

        must_not_original = "# Guide\n\n不得跳过授权。\n"
        must_not_inverted = "# Guide\n\n跳过授权不是不得的。\n"
        self.assertFalse(preview_simplify(must_not_original, must_not_inverted)["ok"])
        self.assertFalse(
            preview_simplify(
                must_not_original, must_not_inverted, semantic_authorized=True
            )["ok"]
        )
        self.assertTrue(preview_simplify(must_not_original, must_not_original)["ok"])
        self.assertTrue(preview_simplify(exception_original, exception_original)["ok"])

    def test_simplify_rejects_uncatalogued_modality_inversions(self):
        from modules.core.writing import WritingError, apply_simplify, preview_simplify

        original = (
            "# Guide\n\n"
            "支付必须先授权。\n\n"
            "支付失败时通知授权人。\n"
        )
        must_inversions = (
            "# Guide\n\n支付先授权未必须。\n\n支付失败时通知授权人。\n",
            "# Guide\n\n支付先授权没有必须。\n\n支付失败时通知授权人。\n",
            "# Guide\n\n支付先授权并非是必须的。\n\n支付失败时通知授权人。\n",
            "# Guide\n\n支付何须先授权。\n\n支付失败时通知授权人。\n",
            "# Guide\n\n支付先授权不是必须的。\n\n支付失败时通知授权人。\n",
        )
        for proposed in must_inversions:
            with self.subTest(proposed=proposed):
                preview = preview_simplify(original, proposed)
                self.assertFalse(preview["ok"])
                self.assertFalse(
                    preview_simplify(original, proposed, semantic_authorized=True)["ok"]
                )
                with self.assertRaises(WritingError):
                    apply_simplify(original, proposed, authorized=True)
        reworded = (
            "# Guide\n\n"
            "须先授权后才能支付。\n\n"
            "支付失败时通知授权人。\n"
        )
        self.assertTrue(preview_simplify(original, reworded)["ok"])
        self.assertEqual(
            apply_simplify(original, reworded, authorized=True),
            reworded,
        )

        exception_original = (
            "# Guide\n\n"
            "例外：内部对账可跳过。\n\n"
            "内部对账需要记录。\n"
        )
        exception_inversions = (
            "# Guide\n\n内部对账可跳过，不例外。\n\n内部对账需要记录。\n",
            "# Guide\n\n内部对账可跳过，无例外。\n\n内部对账需要记录。\n",
            "# Guide\n\n内部对账可跳过，没有例外。\n\n内部对账需要记录。\n",
        )
        for proposed in exception_inversions:
            with self.subTest(proposed=proposed):
                self.assertFalse(preview_simplify(exception_original, proposed)["ok"])
                self.assertFalse(
                    preview_simplify(
                        exception_original, proposed, semantic_authorized=True
                    )["ok"]
                )
                with self.assertRaises(WritingError):
                    apply_simplify(exception_original, proposed, authorized=True)
        self.assertTrue(preview_simplify(exception_original, exception_original)["ok"])

        forbid_original = "# Guide\n\n禁止跳过审批。\n"
        forbid_inversions = (
            "# Guide\n\n跳过审批未被禁止。\n",
            "# Guide\n\n跳过审批未禁止。\n",
            "# Guide\n\n跳过审批没有禁止。\n",
        )
        for proposed in forbid_inversions:
            with self.subTest(proposed=proposed):
                self.assertFalse(preview_simplify(forbid_original, proposed)["ok"])
                self.assertFalse(
                    preview_simplify(
                        forbid_original, proposed, semantic_authorized=True
                    )["ok"]
                )
                with self.assertRaises(WritingError):
                    apply_simplify(forbid_original, proposed, authorized=True)
        self.assertTrue(preview_simplify(forbid_original, forbid_original)["ok"])

        must_not_original = "# Guide\n\n不得跳过授权。\n"
        must_not_inverted = "# Guide\n\n跳过授权未不得。\n"
        self.assertFalse(preview_simplify(must_not_original, must_not_inverted)["ok"])
        self.assertFalse(
            preview_simplify(
                must_not_original, must_not_inverted, semantic_authorized=True
            )["ok"]
        )
        with self.assertRaises(WritingError):
            apply_simplify(must_not_original, must_not_inverted, authorized=True)
        self.assertTrue(preview_simplify(must_not_original, must_not_original)["ok"])

    def test_review_marks_unchecked_dimensions_unverified(self):
        from modules.core.writing import review_expression

        report = review_expression("# Guide\n\nBody.\n", path="guide.md", category="A")
        self.assertFalse(report["writes"])
        unverified = " ".join(str(item) for item in report["unverified"])
        for item in ("audience", "consistency", "contracts"):
            self.assertIn(item, unverified)
        audience = str((report.get("semantic") or {}).get("audience") or "")
        self.assertNotIn("未见可判定表达违例", audience)
        self.assertTrue(audience)
