-- Optional, private operator diagnostics. No message body, address or secret.
CREATE TABLE IF NOT EXISTS contact_delivery_diagnostics (
  receipt_id TEXT NOT NULL REFERENCES contact_receipts(id),
  kind TEXT NOT NULL CHECK(kind IN ('admin','reply')),
  recorded_at TEXT NOT NULL,
  phase TEXT NOT NULL CHECK(phase IN ('response','invalid_json','transport','timeout')),
  http_status INTEGER CHECK(http_status BETWEEN 100 AND 599),
  error_code TEXT,
  request_id TEXT,
  field_name TEXT,
  PRIMARY KEY (receipt_id, kind)
);
-- Dedicated QA entry writes only this boolean check, not the secret itself.
CREATE TABLE IF NOT EXISTS contact_qa_key_format (
  singleton INTEGER PRIMARY KEY CHECK(singleton=1),
  documented_format INTEGER NOT NULL CHECK(documented_format IN (0,1)),
  recorded_at TEXT NOT NULL
);
