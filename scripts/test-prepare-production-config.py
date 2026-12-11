"""Offline tests using synthetic metadata; never read actual private metadata."""
import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("prepare_production", Path(__file__).with_name("prepare-production-config.py"))
prepare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prepare)


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.template = copy.deepcopy(prepare.guard.EXPECTED)
        self.db = {"name": prepare.DB_NAME, "uuid": "11111111-1111-4111-8111-111111111111"}
        self.turnstile = {"sitekey": "0xProductionExampleKey"}
        self.monitor = {"from": "monitor@uchiwa-design.net", "to": "operator@example.com"}
        self.candidate = ("22222222-2222-4222-8222-222222222222", "0xCandidateExampleKey")

    def config(self):
        return prepare.prepare(self.template, self.db, self.turnstile, self.monitor, self.candidate)

    def test_generated_config_disabled_and_scoped(self):
        cfg = self.config()
        self.assertEqual(cfg["vars"]["CONTACT_ENABLED"], "0")
        self.assertEqual(cfg["vars"]["CONTACT_MONITOR_ENABLED"], "0")
        self.assertIs(cfg["workers_dev"], False)
        self.assertIs(cfg["preview_urls"], False)
        self.assertFalse({"routes", "triggers", "env"} & cfg.keys())
        self.assertFalse({"TURNSTILE_SECRET", "SMTP2GO_API_KEY", "CONTACT_TEST_ONLY", "CONTACT_TEST_EMAIL"} & cfg["vars"].keys())
        self.assertEqual(cfg["d1_databases"][0]["database_id"], self.db["uuid"])
        self.assertEqual(cfg["vars"]["TURNSTILE_SITEKEY"], self.turnstile["sitekey"])
        self.assertEqual(cfg["send_email"], [{"name": "CONTACT_MONITOR_EMAIL",
            "destination_address": self.monitor["to"], "allowed_sender_addresses": [self.monitor["from"]]}])
        self.assertEqual(self.template, prepare.guard.EXPECTED)

    def test_candidate_db_rejected(self):
        self.db["uuid"] = self.candidate[0]
        with self.assertRaises(RuntimeError):
            self.config()

    def test_live_config_exact_scope_and_no_mutation(self):
        disabled = self.config()
        before = copy.deepcopy(disabled)
        live = prepare.live_config(disabled)
        self.assertEqual(disabled, before)
        self.assertEqual(live["routes"], [{"pattern": "www.uchiwa-design.net", "custom_domain": True}])
        self.assertEqual(live["triggers"], {"crons": ["*/15 * * * *"]})
        self.assertEqual(live["vars"]["CONTACT_ENABLED"], "1")
        self.assertEqual(live["vars"]["CONTACT_MONITOR_ENABLED"], "1")
        self.assertIs(live["workers_dev"], False)
        self.assertIs(live["preview_urls"], False)
        self.assertEqual(live["d1_databases"], before["d1_databases"])
        self.assertEqual(live["send_email"], before["send_email"])
        self.assertFalse({"SMTP2GO_API_KEY", "TURNSTILE_SECRET"} & live["vars"].keys())

    def test_candidate_sitekey_rejected(self):
        self.turnstile["sitekey"] = self.candidate[1]
        with self.assertRaises(RuntimeError):
            self.config()

    def test_invalid_db_name(self):
        self.db["name"] = "uchiwa-contact-candidate"
        with self.assertRaises(RuntimeError):
            self.config()

    def test_invalid_uuid(self):
        self.db["uuid"] = "invalid"
        with self.assertRaises(RuntimeError):
            self.config()

    def test_invalid_sitekey(self):
        self.turnstile["sitekey"] = "1x00000000000000000000AA"
        with self.assertRaises(RuntimeError):
            self.config()

    def test_invalid_monitor_address(self):
        for value in ("bad", "test@example.com", "a@uchiwa-design.net\n"):
            with self.subTest(value=value):
                self.monitor["from"] = value
                with self.assertRaises(RuntimeError):
                    self.config()

    def test_template_activation_rejected(self):
        self.template["vars"]["CONTACT_ENABLED"] = "1"
        with self.assertRaises(RuntimeError):
            self.config()

    def test_template_candidate_assets_rejected(self):
        self.template["assets"]["directory"] = "../dist"
        with self.assertRaises(RuntimeError):
            self.config()

    def test_write_idempotent_never_overwrites(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "production.jsonc"
            config = self.config()
            self.assertEqual(prepare.write_config(output, config), "created")
            self.assertEqual(prepare.write_config(output, config), "unchanged")
            original = output.read_bytes()
            config["vars"]["CONTACT_ENABLED"] = "1"
            with self.assertRaises(RuntimeError):
                prepare.write_config(output, config)
            self.assertEqual(output.read_bytes(), original)


class MetadataTests(unittest.TestCase):
    def test_missing_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(RuntimeError, "Missing private metadata"):
                prepare.metadata(Path(tmp) / "missing.json", {"sitekey"})

    def test_metadata_rejects_extras_duplicates_and_types(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "production-turnstile.json"
            for data in ('{"sitekey":"a","secret":"b"}', '{"sitekey":"a","sitekey":"b"}', '{"sitekey":1}', '[]'):
                with self.subTest(data=data):
                    path.write_text(data, encoding="utf-8")
                    with self.assertRaises(RuntimeError):
                        prepare.metadata(path, {"sitekey"})

    def test_candidate_identifiers(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "candidate.jsonc"
            db = "22222222-2222-4222-8222-222222222222"
            key = "0xCandidateExampleKey"
            path.write_text(json.dumps({"d1_databases": [{"binding": "CONTACT_DB", "database_id": db}],
                                        "vars": {"TURNSTILE_SITEKEY": key}}), encoding="utf-8")
            self.assertEqual(prepare.candidate_identifiers(path), (db, key))
            path.unlink()
            with self.assertRaises(RuntimeError):
                prepare.candidate_identifiers(path)


if __name__ == "__main__":
    unittest.main()
