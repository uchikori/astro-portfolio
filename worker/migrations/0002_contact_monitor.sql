-- Monitoring metadata only; never modify the receipt or its delivery state.
CREATE TABLE IF NOT EXISTS contact_monitor_state (
  singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
  last_attempt_at INTEGER,
  last_success_at INTEGER,
  last_success_fingerprint TEXT
);
INSERT OR IGNORE INTO contact_monitor_state (singleton) VALUES (1);
