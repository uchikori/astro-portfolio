-- Business completion is distinct from mail delivery. Existing receipts stay open.
CREATE TABLE contact_completion (
  receipt_id TEXT PRIMARY KEY REFERENCES contact_receipts(id),
  completed_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

-- Both mail legs must be settled; never purge an in-flight delivery.
CREATE VIEW contact_retention_eligible AS
SELECT r.id FROM contact_receipts r JOIN contact_completion c ON c.receipt_id=r.id
WHERE julianday(c.completed_at)>=julianday(r.created_at)
  AND julianday(c.completed_at,'+1 year')<=julianday('now')
  AND r.admin_state NOT IN ('pending','sending')
  AND r.reply_state NOT IN ('pending','sending')
  AND ((r.admin_state='submitted' AND trim(coalesce(r.admin_provider,''),char(9)||char(10)||char(13)||' ')<>'')
    OR EXISTS(SELECT 1 FROM contact_resolution_effective e WHERE e.receipt_id=r.id AND e.kind='admin'))
  AND ((r.reply_state='submitted' AND trim(coalesce(r.reply_provider,''),char(9)||char(10)||char(13)||' ')<>'')
    OR EXISTS(SELECT 1 FROM contact_resolution_effective e WHERE e.receipt_id=r.id AND e.kind='reply'));

-- One successful atomic sweep per JST calendar day. No identifiers in the audit.
CREATE TABLE contact_retention_runs (
  day TEXT PRIMARY KEY CHECK(day=date(day)),
  ran_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  deleted_count INTEGER CHECK(deleted_count>=0)
);
-- The queue exists only inside the atomic sweep statement; empty at commit.
CREATE TABLE contact_retention_queue (
  receipt_id TEXT PRIMARY KEY
);
CREATE TRIGGER contact_retention_queue_guard
BEFORE INSERT ON contact_retention_queue
BEGIN
  SELECT RAISE(ABORT,'Not an eligible retention sweep')
    WHERE NOT EXISTS(SELECT 1 FROM contact_retention_runs WHERE deleted_count IS NULL AND day=date('now','+9 hours'))
       OR NOT EXISTS(SELECT 1 FROM contact_retention_eligible WHERE id=NEW.receipt_id);
END;

-- Replace only the no-delete trigger; updates and operator attestations stay guarded.
DROP TRIGGER contact_resolution_no_delete;
CREATE TRIGGER contact_resolution_no_delete
BEFORE DELETE ON contact_resolution_events
BEGIN
  SELECT RAISE(ABORT,'Resolution events are append-only outside retention')
    WHERE NOT EXISTS(SELECT 1 FROM contact_retention_queue WHERE receipt_id=OLD.receipt_id)
       OR NOT EXISTS(SELECT 1 FROM contact_retention_runs WHERE deleted_count IS NULL AND day=date('now','+9 hours'));
END;
CREATE TRIGGER contact_receipt_retention_delete
BEFORE DELETE ON contact_receipts
BEGIN
  SELECT RAISE(ABORT,'Receipt deletion requires retention sweep')
    WHERE NOT EXISTS(SELECT 1 FROM contact_retention_queue WHERE receipt_id=OLD.id)
       OR NOT EXISTS(SELECT 1 FROM contact_retention_runs WHERE deleted_count IS NULL AND day=date('now','+9 hours'));
END;

CREATE TRIGGER contact_retention_sweep
AFTER INSERT ON contact_retention_runs
BEGIN
  SELECT RAISE(ABORT,'Invalid retention run')
    WHERE NEW.day<>date('now','+9 hours') OR NEW.deleted_count IS NOT NULL
      OR EXISTS(SELECT 1 FROM contact_retention_queue);
  INSERT INTO contact_retention_queue(receipt_id) SELECT id FROM contact_retention_eligible;
  DELETE FROM contact_delivery_diagnostics WHERE receipt_id IN (SELECT receipt_id FROM contact_retention_queue);
  DELETE FROM contact_resolution_events WHERE receipt_id IN (SELECT receipt_id FROM contact_retention_queue);
  DELETE FROM contact_completion WHERE receipt_id IN (SELECT receipt_id FROM contact_retention_queue);
  DELETE FROM contact_receipts WHERE id IN (SELECT receipt_id FROM contact_retention_queue);
  UPDATE contact_retention_runs SET deleted_count=changes() WHERE day=NEW.day;
  DELETE FROM contact_retention_queue;
END;
