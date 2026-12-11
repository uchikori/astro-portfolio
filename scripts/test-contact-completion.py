"""Synthetic SQLite tests for the private completion CLI. Never contact cloud."""
import importlib.util
from pathlib import Path
import sqlite3
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("completion", ROOT / "scripts/contact-completion.py")
completion = importlib.util.module_from_spec(spec)
spec.loader.exec_module(completion)
ID = "a0000000-0000-4000-8000-000000000001"


class CompletionTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        for path in sorted((ROOT / "worker/migrations").glob("*.sql")):
            self.db.executescript(path.read_text(encoding="utf-8"))
        self.db.execute("INSERT INTO contact_receipts VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (ID,"hash","{}", "2000-01-01T00:00:00Z","2000-01-01","hash","submitted","submitted","a","b"))

    def tearDown(self):
        self.db.close()

    def run_sql(self, action, id_=None):
        return self.db.execute(completion.sql_for(action,id_))

    def test_existing_open(self):
        result = dict(self.run_sql("summary").fetchone())
        self.assertEqual((result["total"], result["open"], result["completed"], result["due"]), (1,1,0,0))

    def test_complete_and_reopen(self):
        self.run_sql("complete",ID)
        first = self.run_sql("inspect",ID).fetchone()["completed_at"]
        self.assertIsNotNone(first)
        self.run_sql("complete",ID)
        self.assertEqual(self.run_sql("inspect",ID).fetchone()["completed_at"],first)
        self.run_sql("reopen",ID)
        self.assertIsNone(self.run_sql("inspect",ID).fetchone()["completed_at"])
        self.assertEqual(self.run_sql("summary").fetchone()["open"],1)

    def test_unknown_does_not_create(self):
        self.run_sql("complete","a0000000-0000-4000-8000-000000000002")
        self.assertEqual(self.run_sql("summary").fetchone()["completed"],0)

    def test_injection_rejected(self):
        with self.assertRaises(ValueError):
            completion.sql_for("complete","x'; DELETE FROM contact_receipts; --")

    def test_list_excludes_sensitive_payload(self):
        row = dict(self.run_sql("list").fetchone())
        self.assertEqual(set(row),{"id","created_at","completed_at","admin_state","reply_state"})


if __name__ == "__main__":
    unittest.main()
