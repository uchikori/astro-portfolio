"""Local-only SQLite and operator guard tests; no Wrangler calls."""
import copy
import importlib.util
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import uuid

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("resolution", ROOT / "scripts/contact-resolution.py")
r = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(r)


def target_config(target, db_id):
    worker, main, db_name, hostname = r.TARGETS[target]
    return {
        "name": worker, "main": main, "preview_urls": False,
        "workers_dev": target == "candidate",
        "vars": {"CONTACT_HOSTNAME": hostname},
        "d1_databases": [{"binding": "CONTACT_DB", "database_name": db_name, "database_id": db_id}]
    }


class GuardTests(unittest.TestCase):
    def test_candidate_and_production_pins(self):
        candidate = target_config("candidate", r.CANDIDATE_ID)
        prod_id = str(uuid.uuid4())
        production = target_config("production", prod_id)
        self.assertEqual(r.config_check("candidate", candidate), r.CANDIDATE_ID)
        self.assertEqual(r.config_check("production", production, prod_id), prod_id)
        for target, config, pin in [
            ("production", production, None),
            ("production", production, r.CANDIDATE_ID),
            ("production", candidate, prod_id),
            ("candidate", production, None),
            ("candidate", candidate, prod_id),
            ("production", production, str(uuid.uuid4())),
        ]:
            with self.subTest(target=target), self.assertRaises(ValueError):
                r.config_check(target, config, pin)

    def test_environment_overrides_and_identity(self):
        cfg = target_config("candidate", r.CANDIDATE_ID)
        for key, value in [("env", {"production": {}}), ("routes", ["*"]), ("preview_urls", True),
                           ("workers_dev", False), ("name", "another-worker"), ("main", "production.mjs")]:
            altered = dict(cfg, **{key: value})
            with self.subTest(key=key), self.assertRaises(ValueError):
                r.config_check("candidate", altered)
        for key, value in [("binding", "OTHER"), ("database_name", "other"),
                           ("database_id", str(uuid.uuid4())), ("preview_database_id", r.CANDIDATE_ID)]:
            altered = copy.deepcopy(cfg)
            altered["d1_databases"][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                r.config_check("candidate", altered)
        prod_id = str(uuid.uuid4())
        prod = target_config("production", prod_id)
        prod["vars"]["CONTACT_TEST_ONLY"] = "1"
        with self.assertRaises(ValueError):
            r.config_check("production", prod, prod_id)

    def test_fixed_read_templates(self):
        for command in ["DELETE", "INSERT", "UPDATE", "prepare", "detail"]:
            with self.assertRaises(ValueError):
                r.query(command)
        for value in ["'; DROP TABLE contact_receipts;--", str(uuid.uuid1()), str(uuid.uuid4()).upper()]:
            with self.assertRaises(ValueError):
                r.query("inspect", value)
        with self.assertRaises(ValueError):
            json.loads('{"name":"a","name":"b"}', object_pairs_hook=r.unique_object)
        for command in ("summary", "inspect"):
            sql = r.query(command, str(uuid.uuid4()))
            self.assertTrue(sql.startswith("SELECT "))
            self.assertNotIn("payload", sql)
            self.assertNotIn("email_hash", sql)

    def test_local_draft_exclusive(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(r, "ROOT", Path(tmp) / "worktree"):
                event = str(uuid.uuid4())
                path = r.write_draft("candidate", r.CANDIDATE_ID, event, "draft")
                self.assertEqual(path.read_text(encoding="utf-8"), "draft")
                with self.assertRaises(FileExistsError):
                    r.write_draft("candidate", r.CANDIDATE_ID, event, "overwrite")
                self.assertEqual(path.read_text(encoding="utf-8"), "draft")


class ResolutionTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        for name in ("0001_contact.sql", "0002_contact_monitor.sql", "0003_contact_resolution.sql"):
            self.db.executescript((ROOT / "worker/migrations" / name).read_text(encoding="utf-8"))

    def receipt(self, admin="failed", reply="uncertain", stamp="2020-01-01T00:00:00.000Z",
                admin_provider=None, reply_provider=None):
        id_ = str(uuid.uuid4())
        self.db.execute("INSERT INTO contact_receipts VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (id_, "hash", "SECRET_VISITOR_PAYLOAD", stamp, stamp[:10], "emailhash",
                         admin, reply, admin_provider, reply_provider))
        return id_

    def inspect(self, id_):
        return dict(self.db.execute(r.query("inspect", id_)).fetchone())

    def draft(self, id_, kind="admin", outcome="handled", evidence="manual_handled", row=None, event=None):
        return r.draft_sql("candidate", r.CANDIDATE_ID, id_, kind, outcome, evidence,
                           self.inspect(id_) if row is None else row, event or str(uuid.uuid4()))

    def effective(self):
        return [tuple(row) for row in self.db.execute("SELECT receipt_id,kind,outcome FROM contact_resolution_effective")]

    def test_independent_leg_and_immutable_api_states(self):
        id_ = self.receipt()
        original = tuple(self.db.execute("SELECT * FROM contact_receipts").fetchone())
        sql = self.draft(id_, outcome="delivered", evidence="recipient_confirmation")
        self.assertNotIn("SECRET_VISITOR_PAYLOAD", sql)
        self.db.executescript(sql)
        self.assertEqual(self.effective(), [(id_, "admin", "delivered")])
        self.assertEqual(dict(self.db.execute(r.query("summary")).fetchone()),
                         dict(receipts=1, admin_open=0, admin_resolved=1, reply_open=1, reply_resolved=0))
        self.assertEqual(tuple(self.db.execute("SELECT * FROM contact_receipts").fetchone()), original)
        self.db.executescript(self.draft(id_, kind="reply"))
        self.assertEqual(len(self.effective()), 2)

    def test_reopen_is_append_only(self):
        id_ = self.receipt()
        self.db.executescript(self.draft(id_))
        with self.assertRaises(ValueError):
            self.draft(id_)
        self.db.executescript(self.draft(id_, outcome="reopen", evidence="correction"))
        self.assertEqual(self.effective(), [])
        with self.assertRaises(ValueError):
            self.draft(id_, outcome="reopen", evidence="correction")
        self.db.executescript(self.draft(id_, outcome="delivered", evidence="provider_delivery"))
        self.assertEqual(self.effective(), [(id_, "admin", "delivered")])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM contact_resolution_events").fetchone()[0], 3)
        for sql in ["DELETE FROM contact_resolution_events", "UPDATE contact_resolution_events SET outcome='reopen'"]:
            with self.assertRaises(sqlite3.IntegrityError):
                self.db.execute(sql)

    def test_stale_snapshot_and_changed_api_state(self):
        id_ = self.receipt(admin="sending")
        draft = self.draft(id_)
        self.db.execute("UPDATE contact_receipts SET admin_state='uncertain' WHERE id=?", (id_,))
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.executescript(draft)
        self.db.executescript(self.draft(id_))
        self.assertEqual(len(self.effective()), 1)
        self.db.execute("UPDATE contact_receipts SET admin_state='submitted',admin_provider='api-id' WHERE id=?", (id_,))
        self.assertEqual(self.effective(), [])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM contact_resolution_events").fetchone()[0], 1)

    def test_old_draft_cannot_reopen_a_newer_resolution(self):
        id_ = self.receipt()
        old_resolve = self.draft(id_)
        self.db.executescript(self.draft(id_))
        old_reopen = self.draft(id_, outcome="reopen", evidence="correction")
        self.db.executescript(self.draft(id_, outcome="reopen", evidence="correction"))
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.executescript(old_resolve)
        self.db.executescript(self.draft(id_, outcome="delivered", evidence="provider_delivery"))
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.executescript(old_reopen)
        self.assertEqual(self.effective(), [(id_, "admin", "delivered")])

    def test_recent_sending_and_healthy_submitted_ineligible(self):
        id_ = self.receipt(admin="sending", reply="submitted", stamp="2999-01-01T00:00:00.000Z", reply_provider="api-id")
        for kind in ("admin", "reply"):
            with self.assertRaises(ValueError):
                self.draft(id_, kind=kind)
        snapshot = self.inspect(id_)
        snapshot["admin_eligible"] = 1  # spoofed draft still fails server-side
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.executescript(self.draft(id_, row=snapshot))

    def test_missing_id_and_duplicate_draft(self):
        id_ = self.receipt(admin="submitted", admin_provider=" \t\n")
        draft = self.draft(id_)
        self.db.executescript(draft)
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.executescript(draft)
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.executescript(draft.replace("INSERT INTO", "INSERT OR REPLACE INTO"))
        self.db.execute("UPDATE contact_receipts SET admin_provider='real-id' WHERE id=?", (id_,))
        self.assertEqual(self.effective(), [])

    def test_evidence_and_wrong_environment(self):
        id_ = self.receipt()
        with self.assertRaises(ValueError):
            self.draft(id_, outcome="delivered", evidence="manual_handled")
        with self.assertRaises(ValueError):
            r.draft_sql("production", r.CANDIDATE_ID, id_, "admin", "handled", "manual_handled",
                        self.inspect(id_), str(uuid.uuid4()))


if __name__ == "__main__":
    unittest.main()
