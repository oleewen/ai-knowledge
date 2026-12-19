from unittest import TestCase
from modules.core.foundation.common.markdown import parse_markdown, body_regions


class MarkdownTests(TestCase):
    def test_byte_offsets(self):
        raw = "\ufeff---\r\nx: y\r\n---\r\n# 中文\r\n~~~\r\n# hidden\r\n~~~\r\n## child\r\n# next\r\n".encode()
        result = parse_markdown(raw)
        a,b,c = result["sections"]
        self.assertEqual(a["start_byte"], raw.index(b"# "))
        self.assertEqual(a["end_byte"], c["start_byte"])
        self.assertEqual(b["end_byte"], a["end_byte"])
        self.assertEqual([x["kind"] for x in result["excluded"]], ["frontmatter", "fence"])
        self.assertEqual(body_regions(raw), (result["body_regions"], True))

    def test_unclosed_and_nested(self):
        for data in [b"---\nx", b"# h\n~~~\n# bad"]:
            result = parse_markdown(data)
            self.assertFalse(result["safe_eof_append"])
            self.assertTrue(result["diagnostics"])
        raw = b"> - ~~~\n>   # example\n>   ~~~\n# real\n"
        self.assertEqual(len(parse_markdown(raw)["sections"]), 1)
