import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[2] / "scripts/sdd.py"


sys.path.insert(0, str(CLI.parents[1]))


class Tickets(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.feature = self.root / "spec-demo"
        self.issues = self.feature / "issues"
        self.issues.mkdir(parents=True)
        (self.feature / "spec.md").write_text("# Parent")

    def ticket(self, number, deps=(), status="pending", kind="task", extra="", slug="demo"):
        path = self.issues / f"{number}-{slug}.md"
        path.write_text(f"""---
format_version: 1
id: "{number}"
type: {kind}
status: {status}
blocked_by: {json.dumps(deps)}
labels: [resolved]
{extra}
---
# Example

## Outcome
Ship

## Acceptance Criteria
- [ ] Works
""")
        return path

    def record(self, number, deps=()):
        from scripts.api import requirements_digest
        path = self.ticket(number, deps, status="resolved")
        published = getattr(self, "context", {}).get("published_issues", [])
        self.context = dict(version="abc", dirty="clean", environment="mac", commands="pytest")
        record = dict(**self.context, requirements=requirements_digest(self.feature, number),
                      inputs="PD-SALE", results=["rename rejected"], limitations="none",
                      verdict="pass", scope="migration", standards="pass", behavior="pass",
                      baseline={}, failures={}, exceptions={}, references={})
        self.context["published_issues"] = sorted(set(published) | {number})
        self.write(path, record)
        return path, record

    def write(self, path, record):
        body = path.read_text().split("## Evidence")[0] if path.exists() else ""
        path.write_text(body.replace("[ ] Works", "[x] Works") + "## Evidence\n```yaml\n"
                        + json.dumps(record) + "\n```\n")

    def snapshot(self):
        return {p: (p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).digest())
                for p in self.root.rglob("*") if p.is_file()}

    def command(self, name="status", code=0):
        before = self.snapshot()
        ref = self.feature if name == "status" else self.feature.name
        result = subprocess.run([sys.executable, "-B", CLI, name, ref, "--root", self.root],
                                capture_output=True, text=True)
        self.assertEqual(before, self.snapshot())
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        data = json.loads(result.stdout)
        self.assertEqual(data["ok"], code == 0)
        return data

    def test_format_version_is_required_and_strict(self):
        path = self.ticket("01")
        source = path.read_text()
        for version in ("", "format_version: 999", "format_version: true",
                        "format_version: 1.0", "format_version: '1'"):
            with self.subTest(version=version):
                path.write_text(source.replace("format_version: 1\n", "").replace(
                    "---\n", f"---\n{version}\n", 1))
                error = self.command("check", 1)["errors"][0]
                self.assertIn("format_version", error["message"])

    def test_real_sections_ignore_examples(self):
        path = self.ticket("01")
        example = "中文\n~~~~md\n## Acceptance Criteria\n## Evidence\n~~~~\n"
        text = path.read_text().replace("Ship", example) + "## Evidence\nlog\n"
        path.write_bytes(text.replace("\n", "\r\n").encode())
        self.assertEqual(self.command("check")["ready"], ["01"])
        for name in ("Outcome", "Evidence", "Acceptance Criteria", "Decisions"):
            with self.subTest(name=name):
                path.write_text(text + (f"## {name}\n- [ ] duplicate\n" * 2))
                self.assertIn("重复", self.command(code=1)["errors"][0]["message"])

    sample = "claim: {run: r, worker: w, workspace: /tmp, started_at: '2026-12-26T00:00:00Z', base: abc, signature: " + "a"*64 + ", requirements_digest: " + "b"*64 + "}"

    def test_bad_claim_state(self):
        for state in ("pending", "claimed", "implemented"):
            self.ticket("01", status=state, extra=self.sample if state == "pending" else "")
            self.command("status", 1)

    def test_insert_predecessor(self):
        self.ticket("02", ["spec-demo#05"])
        self.ticket("03", ["02"])
        self.ticket("05")
        self.command("check")
        self.assertEqual(self.command()["ready"], ["05"])
        self.ticket("05", status="implemented", extra=self.sample)
        self.assertEqual(self.command()["ready"], [])
        self.record("05")
        self.assertEqual(self.command()["ready"], ["02"])

    def test_graph_errors(self):
        self.ticket("01", ["02"])
        self.ticket("02", ["01"])
        self.ticket("03", ["99"])
        self.ticket("04")
        self.ticket("04", slug="other")
        for name in ("check", "status"):
            result = self.command(name, 1)
            self.assertEqual(result["ready"], [])
            errors = {e["code"]: e for e in result["errors"]}
            self.assertEqual(errors["duplicate"]["paths"], ["04-demo.md", "04-other.md"])
            self.assertEqual(errors["missing"]["ref"], "99")
            self.assertEqual(errors["cycle"]["cycle"], ["01", "02", "01"])

    def test_each_nonblank_criterion_requires_its_own_checkbox(self):
        path = self.ticket("01")
        source = path.read_text()
        for suffix in ["\n  continuation", "\r续行", "\u2028续行", "\n- [ ]   ",
                       "\n- [x]missing space", "\n- [X] \t", "\n  - [ ] nested"]:
            with self.subTest(suffix=suffix):
                path.write_text(source.rstrip() + suffix)
                error = self.command("check", 1)["errors"][0]
                self.assertIn("单行复选框", error["message"])
        path.write_text(source + "\n \t\n- [x] Done\n- [X] Verified\n")
        self.command("check")

    def test_check_requires_standard_line_breaks_between_checkboxes(self):
        path = self.ticket("01")
        source = path.read_text().rstrip()
        for separator in "\u2028\u2029\x85\v\f\x1c\x1d\x1e\r":
            with self.subTest(separator=separator):
                path.write_text(source + separator + "- [ ] Second\n")
                self.assertIn("单行复选框", self.command("check", 1)["errors"][0]["message"])
        source = source.replace("Ship", "Ship\u2028example")
        source += "\n- [x] Second\n\n## Evidence\nNotes\u2028example"
        path.write_bytes(source.replace("\n", "\r\n").encode())
        self.command("check")
        path.write_text(source.replace("\n## Outcome", "\r## Outcome"))
        self.command("check")

    def test_invalid_ticket(self):
        path = self.ticket("01")
        source = path.read_text()
        for old, new in [('id: "01"', 'id: 01'), ('"01"', '"02"'), ("task", "spec"),
                         ("pending", "ready"), ("[]", "[1]"), ("[]", "null"),
                         ("# Example", ""), ("Ship", ""), ("## Acceptance Criteria", ""),
                         ("---", "***"), ("task", "[")]:
            with self.subTest(old=old, new=new):
                path.write_text(source.replace(old, new))
                self.assertEqual(self.command("check", 1)["errors"][0]["path"], path.name)

    def test_fork_join_and_blockers(self):
        self.record("01")
        self.ticket("02", ["01"])
        self.ticket("03", ["01"], "claimed", extra=self.sample)
        self.ticket("04", ["02", "03"], kind="verification")
        self.ticket("05", status="blocked")
        self.command("check", 1)
        self.ticket("05", status="blocked", extra="reason: offline\nunblock_when: online")
        data = self.command()
        self.assertEqual(data["ready"], ["02"])
        self.assertEqual(data["blocked"]["05"]["reason"], "offline")
        self.assertEqual(data["waiting"], {"04": ["02", "03"]})
        for key in ("02", "03"):
            self.record(key, ["01"])
        self.assertEqual(self.command()["ready"], ["04"])

    def test_ambiguous_status(self):
        self.ticket("01", status="resolved", extra="status: pending")
        self.command("check", 1)

    def test_individual_graph_errors(self):
        self.ticket("01", ["02"])
        self.assertEqual(self.command("check", 1)["errors"][0]["code"], "missing")
        self.ticket("02", ["01"])
        self.assertEqual(self.command("check", 1)["errors"][0]["code"], "cycle")
        self.ticket("02")
        self.ticket("02", slug="another")
        self.assertEqual(self.command("check", 1)["errors"][0]["code"], "duplicate")

    def test_template(self):
        template = CLI.parents[1] / "assets/ticket-template.md"
        (self.issues / "01-example.md").write_bytes(template.read_bytes())
        self.assertEqual(self.command()["ready"], ["01"])
