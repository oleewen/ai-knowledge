import json

from support.stage_support import StageCase


IMPACT = dict(stage="impact", version="abc", dependencies={"code": "1"})
DELIVERY = dict(stage="delivery", version="abc", dependencies={"target": "main"})


class StageValidity(StageCase):
    def setUp(self):
        super().setUp()
        self.task = None

    def call(self, *args, data="", expected=0):
        return json.loads(self.run_cli(*args, data=data, expected=expected))

    def append(self, inputs, result):
        target = ("--task", self.task) if self.task else ("--new", "demo")
        data = dict(inputs, result=result, basis=["check"], body="报告")
        self.task = self.call("evidence-append", "--workspace", self.root, *target,
                              data=json.dumps(data))["task"]

    def read(self, inputs):
        return self.call("evidence-read", "--workspace", self.root, "--task", self.task,
                         "--current", data=json.dumps(inputs))

    def test_stage_inputs_invalidate_only_related_checks(self):
        self.append(IMPACT, "passed")
        self.append(DELIVERY, "passed")
        (self.root / "notes").write_text("无关材料")
        for inputs, changed in [(IMPACT, {"code": "2"}), (DELIVERY, {"target": "dev"})]:
            self.assertIsNone(self.read(dict(inputs, dependencies=changed))["latest"])
            self.assertIsNone(self.read(dict(inputs, version="def"))["latest"])
            self.assertEqual(self.read(inputs)["latest"]["result"], "passed")

    def test_latest_applicable_result_preserves_both_orders(self):
        self.append(IMPACT, "failed")
        self.append(IMPACT, "passed")
        self.assertEqual(self.read(IMPACT)["latest"]["result"], "passed")
        self.append(IMPACT, "failed")
        self.append(dict(IMPACT, version="other"), "passed")
        history = self.read(IMPACT)
        self.assertEqual(history["latest"]["sequence"], 3)
        self.assertEqual([r["result"] for r in history["records"]],
                         ["failed", "passed", "failed", "passed"])

    def test_duplicate_fields_rejected_in_inputs_and_history(self):
        self.append(IMPACT, "passed")
        duplicate = json.dumps(IMPACT).replace('"code":', '"code":"2","code":')
        args = ("--workspace", self.root, "--task", self.task)
        with self.subTest("query"):
            self.call("evidence-read", *args, "--current", data=duplicate, expected=1)
        with self.subTest("append"):
            data = duplicate[:-1] + ',"result":"passed","basis":["ok"],"body":"ok"}'
            self.call("evidence-append", *args, data=data, expected=1)
        path = self.root / ".sdd/evidence" / self.task / "00000001.md"
        original = path.read_text()
        for key in ("stage:", "  code:"):
            with self.subTest(key=key):
                path.write_text(original.replace(key, key + " other\n" + key))
                self.call("evidence-read", *args, expected=1)

    def test_archived_namesake_is_complete_and_never_resumed(self):
        root = self.root / ".sdd"
        active = root / "spec-demo"
        archived = root / "archive" / active.name
        archived.mkdir(parents=True)
        status = self.call("status", archived, "--root", root)
        self.assertEqual(status["state"], "archived")
        self.assertEqual(status["ready"], [])
        self.call("status", active.name, "--root", root, expected=1)
        (active / "issues").mkdir(parents=True)
        self.assertEqual(self.call("status", active.name, "--root", root)["state"], "draft")
