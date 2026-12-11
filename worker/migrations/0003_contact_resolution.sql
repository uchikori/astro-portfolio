-- Operator attestations only; the provider/API states remain unchanged.
-- One independent event stream per receipt and mail kind.
CREATE TABLE IF NOT EXISTS contact_resolution_events (
  seq INTEGER PRIMARY KEY AUTOINCREMENT,
  event_id TEXT NOT NULL UNIQUE CHECK(length(event_id)=36),
  receipt_id TEXT NOT NULL REFERENCES contact_receipts(id),
  kind TEXT NOT NULL CHECK(kind IN ('admin','reply')),
  outcome TEXT NOT NULL CHECK(outcome IN ('delivered','handled','reopen')),
  observed_state TEXT NOT NULL CHECK(observed_state IN ('pending','sending','submitted','failed','uncertain')),
  observed_missing INTEGER NOT NULL CHECK(observed_missing IN (0,1)),
  observed_seq INTEGER NOT NULL CHECK(observed_seq>=0),
  evidence TEXT NOT NULL CHECK(evidence IN ('provider_delivery','recipient_confirmation','manual_handled','correction')),
  recorded_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  CHECK((outcome='delivered' AND evidence IN ('provider_delivery','recipient_confirmation'))
     OR (outcome='handled' AND evidence='manual_handled')
     OR (outcome='reopen' AND evidence='correction'))
);
CREATE INDEX IF NOT EXISTS contact_resolution_receipt_kind ON contact_resolution_events(receipt_id,kind,seq DESC);

-- Latest event only; corrections reopen a leg, and changed API state invalidates
-- an earlier attestation. No receipt content or provider identifier is copied.
CREATE VIEW IF NOT EXISTS contact_resolution_effective AS
SELECT e.receipt_id,e.kind,e.outcome,e.recorded_at
FROM contact_resolution_events e JOIN contact_receipts r ON r.id=e.receipt_id
WHERE e.seq=(SELECT MAX(x.seq) FROM contact_resolution_events x WHERE x.receipt_id=e.receipt_id AND x.kind=e.kind)
  AND e.outcome IN ('delivered','handled')
  AND e.observed_state=CASE e.kind WHEN 'admin' THEN r.admin_state ELSE r.reply_state END
  AND e.observed_missing=(trim(coalesce(CASE e.kind WHEN 'admin' THEN r.admin_provider ELSE r.reply_provider END,''),char(9)||char(10)||char(13)||' ')='');

CREATE TRIGGER IF NOT EXISTS contact_resolution_no_update
BEFORE UPDATE ON contact_resolution_events
BEGIN SELECT RAISE(ABORT,'Resolution events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS contact_resolution_no_delete
BEFORE DELETE ON contact_resolution_events
BEGIN SELECT RAISE(ABORT,'Resolution events are append-only'); END;

CREATE TRIGGER IF NOT EXISTS contact_resolution_validate
BEFORE INSERT ON contact_resolution_events
BEGIN
  -- Protect against explicit duplicate IDs, including INSERT OR REPLACE.
  SELECT RAISE(ABORT,'Duplicate resolution event')
    WHERE EXISTS(SELECT 1 FROM contact_resolution_events WHERE event_id=NEW.event_id OR seq=NEW.seq);
  SELECT RAISE(ABORT,'Resolution history changed since review')
    WHERE NEW.observed_seq<>coalesce((SELECT MAX(seq) FROM contact_resolution_events
      WHERE receipt_id=NEW.receipt_id AND kind=NEW.kind),0);
  -- Reject stale operator snapshots and healthy or actively processing mail.
  SELECT RAISE(ABORT,'Receipt issue changed or is not eligible')
    WHERE NOT EXISTS(
      SELECT 1 FROM contact_receipts r WHERE r.id=NEW.receipt_id
      AND NEW.observed_state=CASE NEW.kind WHEN 'admin' THEN r.admin_state ELSE r.reply_state END
      AND NEW.observed_missing=(trim(coalesce(CASE NEW.kind WHEN 'admin' THEN r.admin_provider ELSE r.reply_provider END,''),char(9)||char(10)||char(13)||' ')='')
      AND (NEW.observed_state IN ('failed','uncertain')
        OR (NEW.observed_state='submitted' AND NEW.observed_missing=1)
        OR (NEW.observed_state IN ('pending','sending') AND julianday(r.created_at)<=julianday('now','-15 minutes')))
    );
  SELECT RAISE(ABORT,'Issue already resolved; reopen before correction')
    WHERE NEW.outcome<>'reopen' AND EXISTS(SELECT 1 FROM contact_resolution_effective r WHERE r.receipt_id=NEW.receipt_id AND r.kind=NEW.kind);
  SELECT RAISE(ABORT,'No effective resolution to reopen')
    WHERE NEW.outcome='reopen' AND NOT EXISTS(SELECT 1 FROM contact_resolution_effective r WHERE r.receipt_id=NEW.receipt_id AND r.kind=NEW.kind);
END;
