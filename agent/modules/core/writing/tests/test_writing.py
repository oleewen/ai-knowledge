import unittest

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
