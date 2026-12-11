import importlib.util
import pathlib
import sqlite3
import unittest
import uuid

root = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("contact_ops", root / "scripts/contact-ops.py")
ops = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ops)

class ContactOpsTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.executescript((root / "worker/migrations/0001_contact.sql").read_text(encoding="utf-8"))
        self.ids = [str(uuid.uuid4()) for _ in range(3)]
        for id_, a, b, ap, bp in [(self.ids[0], "submitted", "submitted", "a", "b"), (self.ids[1], "failed", "uncertain", None, None), (self.ids[2], "sending", "pending", None, None)]:
            self.db.execute("INSERT INTO contact_receipts VALUES (?,?,?,?,?,?,?,?,?,?)", (id_, "hash", '{"private":"fixture"}', "2026-12-10T00:00:00Z", "2026-12-10", "emailhash", a, b, ap, bp))

    def test_summary(self):
        row = dict(self.db.execute(ops.query("summary")).fetchone())
        self.assertEqual(row, dict(total=3, api_submitted=1, needs_review=2, uncertain=1, failed=1, pending_or_sending=1, missing_provider_id=0))
        self.db.execute("UPDATE contact_receipts SET admin_provider=NULL WHERE id=?", (self.ids[0],))
        self.assertEqual(self.db.execute(ops.query("summary")).fetchone()["missing_provider_id"], 1)

    def test_privacy_and_paging(self):
        rows = list(self.db.execute(ops.query("issues")))
        self.assertEqual(len(rows), 2)
        self.assertEqual(set(rows[0].keys()), {"id", "created_at", "admin_state", "reply_state"})
        self.assertEqual(len(list(self.db.execute(ops.query("history", 1, 1)))), 1)
        self.assertIn("fixture", self.db.execute(ops.query("detail", receipt_id=self.ids[0])).fetchone()["payload"])

    def test_input_guards(self):
        for id_ in ["'; DROP TABLE contact_receipts;--", str(uuid.uuid1())]:
            with self.assertRaises(ValueError):
                ops.query("detail", receipt_id=id_)
        with self.assertRaises(ValueError):
            ops.query("history", 101)
        with self.assertRaises(ValueError):
            ops.config_check({"name":"production"})

if __name__ == "__main__":
    unittest.main()
