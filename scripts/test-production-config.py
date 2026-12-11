"""Local-only unit tests for the production template safety gate."""
import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

SPEC = importlib.util.spec_from_file_location("production_guard", Path(__file__).with_name("check-production-config.py"))
guard = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(guard)


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.config = copy.deepcopy(guard.EXPECTED)

    def test_real_template(self):
        self.assertEqual(guard.validate_config(guard.load_json(guard.CONFIG))["contact"], "disabled")

    def test_forbidden_top_level(self):
        for key, value in {
            "routes": [{"pattern": "www.uchiwa-design.net", "custom_domain": True}],
            "d1_databases": [{"binding": "CONTACT_DB", "database_name": "uchiwa-contact-candidate"}],
            "r2_buckets": [],
            "env": {"test": {}},
            "limits": {"cpu_ms": 100},
        }.items():
            with self.subTest(key=key):
                cfg = copy.deepcopy(self.config)
                cfg[key] = value
                with self.assertRaises(RuntimeError):
                    guard.validate_config(cfg)

    def test_unsafe_replacements(self):
        for key, value in [("name", "uchiwa-contact-candidate"), ("main", "candidate.mjs"),
                           ("workers_dev", True), ("workers_dev", 0), ("preview_urls", True)]:
            with self.subTest(key=key, value=value):
                cfg = copy.deepcopy(self.config)
                cfg[key] = value
                with self.assertRaises(RuntimeError):
                    guard.validate_config(cfg)

    def test_contact_vars(self):
        for key, value in [("CONTACT_ENABLED", "1"), ("CONTACT_TEST_ONLY", "1"),
                           ("CONTACT_TEST_EMAIL", "example@example.com"), ("SMTP2GO_API_KEY", "test"),
                           ("CONTACT_HOSTNAME", "candidate.workers.dev"), ("CONTACT_DAILY_LIMIT", "100")]:
            with self.subTest(key=key):
                cfg = copy.deepcopy(self.config)
                cfg["vars"][key] = value
                with self.assertRaises(RuntimeError):
                    guard.validate_config(cfg)

    def test_asset_routing(self):
        for key, value in [("directory", "../dist"), ("run_worker_first", True),
                           ("run_worker_first", ["/*"]), ("not_found_handling", "single-page-application")]:
            with self.subTest(key=key):
                cfg = copy.deepcopy(self.config)
                cfg["assets"][key] = value
                with self.assertRaises(RuntimeError):
                    guard.validate_config(cfg)

    def test_duplicate_keys(self):
        with self.assertRaises(RuntimeError):
            json.loads('{"name":"a","name":"b"}', object_pairs_hook=guard.unique_object)


class ArtifactTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.dist = self.root / "dist-production"
        self.dist.mkdir()
        marker = '<meta name="uchiwa-environment" content="production">'
        (self.dist / "index.html").write_text(marker + "home", encoding="utf-8")
        (self.dist / "404.html").write_text("404", encoding="utf-8")
        (self.dist / "web-tips/1582").mkdir(parents=True)
        (self.dist / "web-tips/1582/index.html").write_text(marker + "destination", encoding="utf-8")
        (self.dist / "_redirects").write_text("/web-tips/1970/ /web-tips/1582/ 308\n", encoding="utf-8")
        self.manifest = self.root / "manifest.json"
        self.manifest.write_text("{}", encoding="utf-8")

    def check(self):
        return guard.check_artifacts(self.dist, self.manifest)

    def test_valid(self):
        self.assertEqual(self.check()["artifacts"], "PASS")

    def test_missing_redirect(self):
        (self.dist / "_redirects").unlink()
        with self.assertRaises(RuntimeError):
            self.check()

    def test_extra_redirect(self):
        (self.dist / "_redirects").write_text("/web-tips/1970/ /web-tips/1582/ 308\n/* / 302", encoding="utf-8")
        with self.assertRaises(RuntimeError):
            self.check()

    def test_candidate_marker(self):
        (self.dist / "index.html").write_text('<meta name="uchiwa-environment" content="candidate">', encoding="utf-8")
        with self.assertRaises(RuntimeError):
            self.check()

    def test_missing_production_marker(self):
        (self.dist / "web-tips/1582/index.html").write_text("destination", encoding="utf-8")
        with self.assertRaises(RuntimeError):
            self.check()

    def test_preview_leak(self):
        (self.dist / "preview").mkdir()
        (self.dist / "preview/index.html").write_text("private", encoding="utf-8")
        with self.assertRaises(RuntimeError):
            self.check()

    def test_zip_budget(self):
        self.manifest.write_text(json.dumps({"/cms-media/2025/a.zip": {"parts": [{}] * 51}}))
        with self.assertRaises(RuntimeError):
            self.check()

    def test_large_asset(self):
        with (self.dist / "too-big.bin").open("wb") as file:
            file.truncate(guard.FREE["static_file_bytes"] + 1)
        with self.assertRaises(RuntimeError):
            self.check()


if __name__ == "__main__":
    unittest.main()
