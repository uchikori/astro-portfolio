"""Offline tests: never upload, deploy, or send mail."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location("update_site", Path(__file__).with_name("update-site.py"))
update = importlib.util.module_from_spec(spec)
spec.loader.exec_module(update)
OLD = "11111111-1111-4111-8111-111111111111"
NEW = "22222222-2222-4222-8222-222222222222"


def deployment(date, version, percent=100):
    return {"created_on": date, "versions": [{"version_id": version, "percentage": percent}]}


def fixture():
    config = {"vars": {"CONTACT_ENABLED": "1"}, "d1_databases": [{"database_id": "db"}],
              "send_email": [{"destination_address": "test@example.invalid", "allowed_sender_addresses": ["from@example.invalid"]}],
              "compatibility_date": "2026-01-01", "assets": {"not_found_handling": "404-page", "run_worker_first": ["/api/*"]}}
    bindings = [{"name": "CONTACT_ENABLED", "type": "plain_text", "text": "1"},
                {"name": "ASSETS", "type": "assets"},
                {"name": "CONTACT_DB", "type": "d1", "database_id": "db"},
                {"name": "CONTACT_MONITOR_EMAIL", "type": "send_email", **config["send_email"][0]}]
    bindings += [{"name": name, "type": "secret_text"} for name in update.SECRET_NAMES]
    return config, {"resources": {"bindings": bindings, "script_runtime": {"compatibility_date": "2026-01-01",
                    "assets": {"not_found_handling": "404-page", "raw_run_worker_first": ["/api/*"]}}}}


class UpdateTests(unittest.TestCase):
    def test_newest_deployment_not_first(self):
        a = deployment("2026-12-10T08:00:00Z", OLD)
        b = deployment("2026-12-10T13:00:00Z", NEW)
        self.assertEqual(update.active_version([a, b]), NEW)
        self.assertEqual(update.active_version([b, a]), NEW)

    def test_split_refused(self):
        with self.assertRaisesRegex(RuntimeError, "split traffic"):
            update.active_version([deployment("2026-12-10T13:00:00Z", NEW, 50)])

    def test_cloudflare_variable_fractional_seconds(self):
        for fraction in ("4", "49", "490", "4908", "49084", "490840", "4908400"):
            with self.subTest(fraction=fraction):
                value = "2026-12-11T08:02:50." + fraction + "Z"
                self.assertEqual(update.deployment_timestamp(value).microsecond,
                                 int(fraction.ljust(6, "0")[:6]))
        earlier = deployment("2026-12-11T08:02:50.490839Z", OLD)
        later = deployment("2026-12-11T08:02:50.49084Z", NEW)
        self.assertEqual(update.active_version([later, earlier]), NEW)

    def test_invalid_deployment_timestamp(self):
        with self.assertRaisesRegex(RuntimeError, "Invalid Cloudflare deployment timestamp"):
            update.deployment_timestamp("invalid")
        with self.assertRaisesRegex(RuntimeError, "timezone"):
            update.deployment_timestamp("2026-12-11T08:02:50")

    def test_config_exact(self):
        config, version = fixture()
        update.check_bindings(version, config)
        version["resources"]["bindings"][0]["text"] = "0"
        with self.assertRaisesRegex(RuntimeError, "CONTACT_ENABLED"):
            update.check_bindings(version, config)

    def test_missing_secret_refused(self):
        config, version = fixture()
        version["resources"]["bindings"].pop()
        with self.assertRaisesRegex(RuntimeError, "binding names"):
            update.check_bindings(version, config)

    def test_wrong_db_refused(self):
        config, version = fixture()
        version["resources"]["bindings"][2]["database_id"] = "candidate"
        with self.assertRaisesRegex(RuntimeError, "database differs"):
            update.check_bindings(version, config)

    def test_asset_routing_drift_refused(self):
        config, version = fixture()
        version["resources"]["script_runtime"]["assets"]["raw_run_worker_first"] = True
        with self.assertRaisesRegex(RuntimeError, "asset routing"):
            update.check_bindings(version, config)

    def test_existing_publish_rejected(self):
        with patch.object(update.sys, "argv", ["update-site.py", "--verify-existing", "--publish"]), \
             patch.object(update, "run") as run:
            with self.assertRaisesRegex(RuntimeError, "Existing artifacts"):
                update.main()
            run.assert_not_called()

    def test_noninteractive_publish_rejected(self):
        with patch.object(update.sys, "argv", ["update-site.py", "--publish"]), \
             patch.object(update.sys.stdin, "isatty", return_value=False), patch.object(update, "run") as run:
            with self.assertRaisesRegex(RuntimeError, "interactive"):
                update.main()
            run.assert_not_called()

    def test_changed_artifacts_rejected(self):
        report = {"source_commit": "abc", "fresh_build": True, "remote_deployment": False,
                  "contact": "enabled", "monitor": "enabled", "artifacts": {"sha256": "old"},
                  "manifest_sha256": "same"}
        with patch.object(update, "source", return_value="abc"), patch.object(update, "sha", return_value="same"):
            with self.assertRaisesRegex(RuntimeError, "artifacts changed"):
                update.verify_report(report, "abc", "same", True, Mock(digest_tree=Mock(return_value={"sha256": "new"})))

    def test_sitemap_host_rejected(self):
        data = b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://example.invalid/a/</loc></url></urlset>'
        with self.assertRaisesRegex(RuntimeError, "Unexpected sitemap"):
            update.paths_from_xml(data)

    def test_same_git_different_build_not_equal(self):
        a = {"build_id": OLD, "built_at": "2026-12-11T08:00:00Z"}
        b = {"build_id": NEW, "built_at": "2026-12-11T08:00:00Z"}
        self.assertTrue(update.stamp_matches(a, a.copy()))
        self.assertFalse(update.stamp_matches(a, b))
        self.assertFalse(update.stamp_matches(a, None))

    def test_public_stamp_legacy(self):
        with patch.object(update, "get", return_value=Mock(status_code=404)):
            self.assertIsNone(update.public_stamp())

    def test_public_page_mismatch_rejected(self):
        info = {"build_id": NEW, "built_at": "2026-12-11T08:00:00Z"}
        config = {"vars": {"TURNSTILE_SITEKEY": "test"}}
        xml = b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://www.uchiwa-design.net/</loc></url></urlset>'
        def get(path, fresh=False):
            if path == "/sitemap-0.xml":
                return Mock(status_code=200, content=xml)
            if path == "/api/contact/config":
                return Mock(status_code=200, json=Mock(return_value={"sitekey": "test"}))
            html = '<meta name="uchiwa-environment" content="production">' + update.meta_bytes({"build_id": OLD, "built_at": info["built_at"]}).decode()
            return Mock(status_code=200, headers={"server": "cloudflare"}, text=html, content=html.encode())
        with patch.object(update, "get", side_effect=get), patch.object(update, "public_stamp", return_value=info):
            with self.assertRaisesRegex(RuntimeError, "Published page build ID differs"):
                update.smoke(config, {"/"}, info)

    def test_public_marker_mismatch_rejected(self):
        info = {"build_id": NEW, "built_at": "2026-12-11T08:00:00Z"}
        xml = b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://www.uchiwa-design.net/</loc></url></urlset>'
        with patch.object(update, "get", return_value=Mock(status_code=200, content=xml)), patch.object(update, "public_stamp", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "Public build ID"):
                update.smoke({}, {"/"}, info)


if __name__ == "__main__":
    unittest.main()
