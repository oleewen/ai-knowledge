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

    def test_container_bytes_and_fence(self):
        from modules.core.foundation.common.markdown import markdown_spans
        raw = "> - > 中\r\n>   > ~~~py opt\r\n>   > [x](fake)\r\n>   > ~~~\r\n".encode()
        parsed = parse_markdown(raw)
        end = len(raw)
        self.assertEqual(parsed, dict(body_regions=[(0, 11), (end, end)], sections=[],
                                      excluded=[dict(kind="fence", start_byte=11, end_byte=end)],
                                      safe_eof_append=True, diagnostics=[]))
        spans = markdown_spans(raw, parsed)
        self.assertEqual(spans["body"], [dict(span=(0, 11), containers=(0, 2, 0))])
        self.assertEqual(spans["fences"], [dict(span=(11, end), containers=(0, 2, 0),
                                                marker="~~~", language="py", closed=True)])
        changed = b"> ~~~\nplain\n~~~"
        result = markdown_spans(changed, parsed)
        self.assertEqual([d["span"] for d in result["diagnostics"]], [(0, 6), (12, 15)])

    def test_code_and_inline_targets(self):
        from modules.core.foundation.common.markdown import markdown_spans
        raw = ("# 中文\r\n## 子\r\n\\` [真](路径(a)) ``[假](x)`a``\r\n"
               "\r\n    [假](y)\r\n~~~\r\n[假](z)\r\n~~~\r\n`[假](q)").encode()
        result = markdown_spans(raw, parse_markdown(raw))
        self.assertEqual([raw[s:e] for s, e in result["inline_code"]], ["``[假](x)`a``".encode()])
        self.assertEqual([raw[s:e] for s, e in result["targets"]], ["路径(a)".encode()])
        self.assertEqual(result["diagnostics"][0]["code"], "unclosed_inline_code")

    def test_reference_definitions_in_containers(self):
        from modules.core.foundation.common.markdown import markdown_spans
        raw = ("> - > [文][A]\r\n>   > [a]:\r\n>   >   <中文 文件> \"标题\"\r\n"
               "\r\n[id]: one\r\n[ID]: two\r\n[bad]:\r\n\r\n[真](ok)").encode()
        result = markdown_spans(raw, parse_markdown(raw))
        self.assertEqual([raw[s:e] for s, e in result["targets"]],
                         ["中文 文件".encode(), b"one", b"two", b"ok"])
        self.assertEqual([d["code"] for d in result["diagnostics"]],
                         ["ambiguous_reference", "missing_reference_target"])

    def test_multiline_example_and_literal_destination(self):
        from modules.core.foundation.common.markdown import markdown_spans
        raw = b"> `code\r\n> [x](fake)` [a](<real path>)\r\n> [b]: next\r\n"
        result = markdown_spans(raw, parse_markdown(raw))
        self.assertEqual([raw[s:e] for s, e in result["targets"]], [b"real path", b"next"])
        self.assertEqual(result["diagnostics"], [])

    def test_unclosed_code_stops_at_next_item(self):
        from modules.core.foundation.common.markdown import markdown_spans
        raw = b"- `[x](fake)\n- [x](ok)\n- [a]:\n- other\n"
        result = markdown_spans(raw, parse_markdown(raw))
        self.assertEqual([raw[s:e] for s, e in result["targets"]], [b"ok"])
        self.assertEqual([d["code"] for d in result["diagnostics"]],
                         ["unclosed_inline_code", "missing_reference_target"])

    def test_unmatched_brackets_scale_near_linearly(self):
        from time import process_time
        from timeit import repeat
        from modules.core.foundation.common.markdown import markdown_spans

        def elapsed(size):
            raw = b"[" * size + b"\n[x](ok)"
            parsed = parse_markdown(raw)
            result = markdown_spans(raw, parsed)
            self.assertEqual(result["targets"], [(size + 5, size + 7)])
            return min(repeat(lambda: markdown_spans(raw, parsed),
                              timer=process_time, number=1, repeat=3))

        small = elapsed(512)
        self.assertLess(elapsed(4096), 24 * small)

    def test_escaped_first_backtick_leaves_code_opener(self):
        from modules.core.foundation.common.markdown import markdown_spans
        raw = rb"\``[x](fake)`"
        result = markdown_spans(raw, parse_markdown(raw))
        self.assertEqual(result["targets"], [])
        self.assertEqual(result["diagnostics"], [])
        self.assertEqual(result["inline_code"], [(2, len(raw))])

    def test_titles_hide_link_syntax_only_inside_the_link(self):
        from modules.core.foundation.common.markdown import markdown_spans
        raw = (b'[x](url "[fake](bad)")[y](ok)\r\n'
               b"[id]: <one path> '[fake](bad)'\r\n"
               b'> [next]:\r\n>   two\r\n>   "[fake](bad)"\r\n'
               b'> [real](end)')
        result = markdown_spans(raw, parse_markdown(raw))
        self.assertEqual([raw[s:e] for s, e in result["targets"]],
                         [b"url", b"ok", b"one path", b"two", b"end"])
        self.assertEqual(result["diagnostics"], [])

    def test_unclosed_destinations_scale_and_recover_after_whitespace(self):
        from time import process_time
        from timeit import repeat
        from modules.core.foundation.common.markdown import markdown_spans

        def elapsed(size):
            raw = b"[](" * size + b" [real](ok)"
            parsed = parse_markdown(raw)
            result = markdown_spans(raw, parsed)
            self.assertEqual(result["targets"], [(len(raw) - 3, len(raw) - 1)])
            self.assertEqual(result["diagnostics"][0], dict(code="unclosed_link", span=(0, 3)))
            return min(repeat(lambda: markdown_spans(raw, parsed),
                              timer=process_time, number=1, repeat=3))

        small = elapsed(128)
        self.assertLess(elapsed(1024), 24 * small)

    def test_reference_title_does_not_swallow_trailing_inline_link(self):
        from modules.core.foundation.common.markdown import markdown_spans
        raw = rb'[id]: url "a \" [fake](bad)" [real](ok)'
        result = markdown_spans(raw, parse_markdown(raw))
        self.assertEqual([raw[s:e] for s, e in result["targets"]], [b"url", b"ok"])

    def test_multiline_inline_title_and_destination(self):
        from modules.core.foundation.common.markdown import markdown_spans
        for raw, expected in [
            (b'[x](ok "a\n[y](fake)")', [b"ok"]),
            ("> [x](\r\n> <中文 路径>\r\n> 'a\r\n> [y](fake)'\r\n> )[z](end)".encode(),
             ["中文 路径".encode(), b"end"]),
            (b"[x](\n  bare(a)\n)[z](end)", [b"bare(a)", b"end"]),
        ]:
            with self.subTest(raw=raw):
                result = markdown_spans(raw, parse_markdown(raw))
                self.assertEqual([raw[s:e] for s, e in result["targets"]], expected)
                self.assertEqual(result["diagnostics"], [])

    def test_reference_title_continuations_and_unclosed_inline_title(self):
        from modules.core.foundation.common.markdown import markdown_spans
        raw = (b'[id]: url "a\n[y](fake)"\n'
               b"[next]:\n  dest\n  'a\n[y](fake)'\n"
               b'[x](bad "unfinished\n[real](end)\n\n[after](ok)')
        result = markdown_spans(raw, parse_markdown(raw))
        self.assertEqual([raw[s:e] for s, e in result["targets"]],
                         [b"url", b"dest", b"end", b"ok"])
        self.assertEqual([d["code"] for d in result["diagnostics"]], ["unclosed_link"])

    def test_title_backticks_do_not_open_code(self):
        from modules.core.foundation.common.markdown import markdown_spans
        for raw, targets, code in [
            (b'[x](url "a`b")[y](ok)', [b"url", b"ok"], []),
            (b'[a](ok "`") `[f](bad)`', [b"ok"], [b"`[f](bad)`"]),
            (b'[id]: url\n  "`"\n`[f](bad)`', [b"url"], [b"`[f](bad)`"]),
            (b'`[a](bad "`") [y](ok)', [b"ok"], [b'`[a](bad "`']),
            (b'[`[f](bad)`](ok "`")', [b"ok"], [b"`[f](bad)`"]),
        ]:
            with self.subTest(raw=raw):
                result = markdown_spans(raw, parse_markdown(raw))
                self.assertEqual([raw[s:e] for s, e in result["targets"]], targets)
                self.assertEqual([raw[s:e] for s, e in result["inline_code"]], code)
                self.assertEqual(result["diagnostics"], [])

    def test_multiline_labels_keep_targets_and_isolate_title_backticks(self):
        from modules.core.foundation.common.markdown import markdown_spans
        for raw, code in [
            (b'[`a\nb`](url "`") [y](ok)', [b"`a\nb`"]),
            (b'[a\nb](url "`") [y](ok)', []),
            ('> [甲`a\r\n> [f](bad)`乙](url "`") [y](ok)'.encode(), [b"`a\r\n> [f](bad)`"]),
        ]:
            with self.subTest(raw=raw):
                result = markdown_spans(raw, parse_markdown(raw))
                self.assertEqual([raw[s:e] for s, e in result["targets"]], [b"url", b"ok"])
                self.assertEqual([raw[s:e] for s, e in result["inline_code"]], code)
                self.assertEqual(result["diagnostics"], [])

    def test_inline_labels_stop_at_block_and_definition_boundaries(self):
        from modules.core.foundation.common.markdown import markdown_spans
        for raw, expected in [
            (b"[a\n\nb](bad) [y](ok)", [b"ok"]),
            (b"- [a\n- b](bad) [y](ok)", [b"ok"]),
            (b"[a\n[id]: ref\nb](bad) [y](ok)", [b"ref", b"ok"]),
        ]:
            with self.subTest(raw=raw):
                result = markdown_spans(raw, parse_markdown(raw))
                self.assertEqual([raw[s:e] for s, e in result["targets"]], expected)

    def test_inline_bracket_escape_parity(self):
        from modules.core.foundation.common.markdown import markdown_spans
        for raw, expected in [
            (rb"[a\](fake)b](real)", [b"real"]),
            (rb"[a\\](real)b](fake)", [b"real"]),
            (rb"[a\\\](fake)b](real)", [b"real"]),
            (rb"\[x](fake) \\[y](real) \\\[z](fake)", [b"real"]),
            (rb"[a\[b\](fake)c](real)", [b"real"]),
            (rb"[a\](fake)", []),
            (rb"[a\]`](fake)`b](real)", [b"real"]),
            (rb"\\`[x](fake)` \`[y](real)", [b"real"]),
        ]:
            with self.subTest(raw=raw):
                result = markdown_spans(raw, parse_markdown(raw))
                self.assertEqual([raw[s:e] for s, e in result["targets"]], expected)
                self.assertEqual(result["diagnostics"], [])

    def test_reference_delimiters_respect_label_boundaries(self):
        from modules.core.foundation.common.markdown import markdown_spans
        for raw, expected in [
            (rb"[a\]: fake", []),
            (rb"[a\\]: real", [b"real"]),
            (rb"[a\[b\]c]: real", [b"real"]),
            (rb"[a`]: fake`b](real)", [b"real"]),
        ]:
            with self.subTest(raw=raw):
                result = markdown_spans(raw, parse_markdown(raw))
                self.assertEqual([raw[s:e] for s, e in result["targets"]], expected)

    def test_balanced_labels_keep_titles_out_of_body(self):
        from modules.core.foundation.common.markdown import markdown_spans
        for raw in [
            rb'[a\\[b]c](real "[x](fake)")',
            rb'[a`b`]: real "[x](fake)"',
            rb'[a[b`]`]c](real "[x](fake)")',
        ]:
            with self.subTest(raw=raw):
                result = markdown_spans(raw, parse_markdown(raw))
                self.assertEqual([raw[s:e] for s, e in result["targets"]], [b"real"])
                self.assertEqual(result["diagnostics"], [])

    def test_nested_link_diagnoses_outer_candidate_and_skips_title(self):
        from modules.core.foundation.common.markdown import markdown_spans
        raw = b'[a[b](inner)c](outer "[x](fake)") [y](real)'
        result = markdown_spans(raw, parse_markdown(raw))
        self.assertEqual([raw[s:e] for s, e in result["targets"]], [b"inner", b"real"])
        self.assertEqual(result["diagnostics"], [dict(code="ambiguous_link", span=(0, 33))])
