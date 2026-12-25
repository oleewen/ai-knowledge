"""任务 4：模型与实例。夹具断言摘要、限定身份和冻结的 v1 规则。"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

AGENT = Path(__file__).resolve().parents[2]
MODEL_SRC = AGENT / "modules" / "knowledge" / "ontology" / "model" / "src"
INSTANCE_SRC = AGENT / "modules" / "knowledge" / "instance" / "src"
RULES_LOADER = AGENT / "modules/knowledge/instance/cli/scripts/knowledge_validation" / "rules_loader.py"
V1_SCHEMA = AGENT / "dev" / "migrations" / "ontology-v1" / "fixtures" / "schema.json"
V2_SCHEMA = AGENT / "modules" / "knowledge" / "ontology" / "model" / "schemas" / "schema.json"
V1_SHA256 = "23292be01c41ca8d97aea8f5202b1ae5b312f2f204cb018b8fd40914d0c44268"
V2_SHA256 = "3b202d0cde347b19413cab156f159d4ca2cc2baa9ba1c224ec00b4555ba115e4"
V1_RULES_SHA256 = "321e7d3fc1a576304c498b3f6f4c3931dca09e18eb7cf53cf86681b0f5995499"

sys.path.insert(0, str(MODEL_SRC))
sys.path.insert(0, str(INSTANCE_SRC))

from identity import IdentityError, identity  # noqa: E402
from loader import ModelIntegrityError, load_model  # noqa: E402


def _rules_digest(module) -> str:
    payload = {
        "inverse": module.load_inverse(),
        "required": module.load_required(),
        "forward": {key: [list(edge) for edge in value] for key, value in module.load_forward().items()},
        "allowed": {key: sorted(list(map(list, value))) for key, value in module.load_allowed().items()},
        "one_to_one": sorted(list(map(list, module.load_one_to_one()))),
        "backwrite": sorted(list(map(list, module.load_cross_layer_backwrite()))),
        "oneside": sorted(list(map(list, module.load_cross_layer_oneside()))),
        "bsd": module.load_bsd_hierarchy_kinds(),
        "scope": module.load_scope_to_bsd_kind(),
    }
    blob = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()
    return hashlib.sha256(blob).hexdigest()


def _load_rules():
    spec = importlib.util.spec_from_file_location("rules_loader_cutover_04", RULES_LOADER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Cutover04Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="cutover-04-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_line_ending_only_change_rejects_digest(self):
        lf = b'{"version": "1.0.0"}\n'
        path = self.root / "model.json"
        path.write_bytes(lf)
        digest = hashlib.sha256(lf).hexdigest()
        loaded = load_model(path, digest)
        self.assertEqual(loaded["version"], "1.0.0")
        self.assertEqual(path.read_bytes(), lf)

        path.write_bytes(lf.replace(b"\n", b"\r\n"))
        with self.assertRaises(ModelIntegrityError) as caught:
            load_model(path, digest)
        self.assertIn(digest, str(caught.exception))
        self.assertEqual(path.read_bytes(), lf.replace(b"\n", b"\r\n"))

    def test_v1_bytes_are_not_upgraded(self):
        raw = b'{"version": "1.0.0", "identity": {"scoped_hosts": {"MS": "APP"}}}\n'
        path = self.root / "legacy.json"
        path.write_bytes(raw)
        loaded = load_model(path, hashlib.sha256(raw).hexdigest())
        self.assertEqual(loaded["version"], "1.0.0")
        self.assertNotIn("ontology_id", loaded)
        self.assertEqual(path.read_bytes(), raw)

    def test_same_ms_under_different_apps_differs(self):
        billing = identity("MS-order", "APP-billing")
        wallet = identity("MS-order", "APP-wallet")
        self.assertEqual(billing, "APP-billing/MS-order")
        self.assertEqual(wallet, "APP-wallet/MS-order")
        self.assertNotEqual(billing, wallet)

        billing_api = identity("API-list", "APP-billing/MS-order")
        wallet_api = identity("API-list", "APP-wallet/MS-order")
        self.assertEqual(billing_api, "APP-billing/MS-order/API-list")
        self.assertEqual(wallet_api, "APP-wallet/MS-order/API-list")
        self.assertNotEqual(billing_api, wallet_api)

    def test_missing_host_rejects_ambiguous_scope(self):
        for entity, host in (
            ("MS-order", None),
            ("MS-order", ""),
            ("API-list", None),
            ("API-list", ""),
            ("API-list", "MS-order"),
        ):
            with self.assertRaises(IdentityError):
                identity(entity, host)

    def test_rules_loader_keeps_explicit_v1_history_and_defaults_v2(self):
        before_v2 = V2_SCHEMA.read_bytes()
        self.assertEqual(hashlib.sha256(before_v2).hexdigest(), V2_SHA256)
        module = _load_rules()
        self.assertEqual(module.SCHEMA_PATH, V2_SCHEMA)
        self.assertEqual(module._schema()["version"], "2.0.0")
        module.load_historical_v1(V1_SCHEMA)
        raw = module.SCHEMA_PATH.read_bytes()
        self.assertEqual(module.SCHEMA_PATH, V1_SCHEMA)
        self.assertEqual(hashlib.sha256(raw).hexdigest(), V1_SHA256)
        self.assertEqual(module.EXPECTED_SCHEMA_SHA256, V1_SHA256)
        self.assertEqual(module._schema()["version"], "1.0.0")
        self.assertEqual(_rules_digest(module), V1_RULES_SHA256)
        self.assertEqual(V2_SCHEMA.read_bytes(), before_v2)
        self.assertEqual(V1_SCHEMA.read_bytes(), raw)


if __name__ == "__main__":
    unittest.main()
