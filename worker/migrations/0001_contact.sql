CREATE TABLE IF NOT EXISTS contact_receipts (
  id TEXT PRIMARY KEY,
  payload_hash TEXT NOT NULL,
  payload TEXT NOT NULL,
  created_at TEXT NOT NULL,
  day TEXT NOT NULL,
  email_hash TEXT NOT NULL,
  admin_state TEXT NOT NULL CHECK(admin_state IN ('pending','sending','submitted','failed','uncertain')),
  reply_state TEXT NOT NULL CHECK(reply_state IN ('pending','sending','submitted','failed','uncertain')),
  admin_provider TEXT,
  reply_provider TEXT
);
CREATE INDEX IF NOT EXISTS contact_receipts_day ON contact_receipts(day);
CREATE INDEX IF NOT EXISTS contact_receipts_email_day ON contact_receipts(day,email_hash);
