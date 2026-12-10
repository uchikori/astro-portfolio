// Independent operator alerting, not a delivery or retry mechanism.
const STALE_MS = 15 * 60 * 1000;
const COOLDOWN_MS = 60 * 60 * 1000;
const REMINDER_MS = 24 * 60 * 60 * 1000;
const SNAPSHOT_LIMIT = 200;
const ADDRESS = /^[A-Za-z0-9.!#$%&'*+/=?^_\x60{|}~-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}$/;
const validAddress = value => typeof value === "string" && value.length <= 254 && ADDRESS.test(value) && !value.includes("..");
const issues = ["pending", "sending", "failed", "uncertain", "missing_id"];
const classify = kind => `CASE
  WHEN EXISTS(SELECT 1 FROM contact_resolution_effective e WHERE e.receipt_id=contact_receipts.id AND e.kind='${kind}') THEN NULL
  WHEN ${kind}_state IN ('pending','sending') AND created_at <= ?1 THEN ${kind}_state
  WHEN ${kind}_state IN ('failed','uncertain') THEN ${kind}_state
  WHEN ${kind}_state = 'submitted' AND trim(coalesce(${kind}_provider,''), char(9)||char(10)||char(13)||' ') = '' THEN 'missing_id'
  ELSE NULL END`;
// SQL returns issue categories only, never payload, email hashes or provider IDs.
const SCAN = `WITH classified AS (
  SELECT id, created_at, ${classify("admin")} AS admin_issue, ${classify("reply")} AS reply_issue
  FROM contact_receipts
), problem AS (
  SELECT * FROM classified WHERE admin_issue IS NOT NULL OR reply_issue IS NOT NULL
)
SELECT id, admin_issue, reply_issue,
  COUNT(*) OVER () AS total,
  ${["admin","reply"].flatMap(kind => issues.map(issue =>
    `SUM(CASE WHEN ${kind}_issue='${issue}' THEN 1 ELSE 0 END) OVER () AS ${kind}_${issue}`)).join(",\n  ")}
FROM problem ORDER BY created_at DESC, id ASC LIMIT ${SNAPSHOT_LIMIT}`;

async function fingerprint(rows, counts) {
  const data = JSON.stringify([counts, rows.map(r => [r.id, r.admin_issue, r.reply_issue])]);
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(data));
  return Array.from(new Uint8Array(hash), b => b.toString(16).padStart(2, "0")).join("");
}

function message(counts, now) {
  const labels = {
    pending: "長時間未処理", sending: "長時間送信中",
    failed: "送信失敗", uncertain: "送信結果不明", missing_id: "送信識別子欠落"
  };
  const lines = [
    "お問い合わせメールの配送状態に要確認の受付があります。",
    "監視日時 (UTC): " + new Date(now).toISOString(),
    "要確認受付: " + counts.total + " 件",
    "",
    "管理者通知 / 自動返信 (通数)"
  ];
  for (const issue of issues) lines.push(labels[issue] + ": " + counts["admin_" + issue] + " / " + counts["reply_" + issue]);
  lines.push("", "管理者専用のD1履歴確認ツールおよびSMTP2GO Activityで照合してください。",
    "送信結果が不明なメールの自動再送は実施していません。");
  return lines.join("\n");
}

/**
 * Called from a scheduled handler. Errors are deliberately generic for Cron logs.
 * now is injectable for tests; use actual execution time in production.
 */
export async function monitorContacts(env, {now = Date.now()} = {}) {
  if (env.CONTACT_MONITOR_ENABLED !== "1") return {status:"disabled"};
  const db = env.CONTACT_DB;
  if (!db || typeof env.CONTACT_MONITOR_EMAIL?.send !== "function" ||
      !validAddress(env.CONTACT_MONITOR_FROM) || !validAddress(env.CONTACT_MONITOR_TO) ||
      !Number.isSafeInteger(now) || now < STALE_MS) {
    throw new Error("Contact monitor configuration invalid");
  }
  let rows, counts, signature, claim;
  try {
    const scan = await db.prepare(SCAN).bind(new Date(now - STALE_MS).toISOString()).all();
    if (scan.success !== true || !Array.isArray(scan.results)) throw new Error("scan");
    rows = scan.results;
    if (!rows.length) return {status:"healthy", total:0};
    counts = {total:rows[0].total};
    for (const kind of ["admin","reply"]) for (const issue of issues) {
      const key = kind + "_" + issue;
      counts[key] = rows[0][key];
    }
    if (!Number.isSafeInteger(counts.total) || counts.total < rows.length ||
        Object.values(counts).some(n => !Number.isSafeInteger(n) || n < 0)) throw new Error("counts");
    signature = await fingerprint(rows, counts);
    // Atomic pre-send claim. All cron invocations share a one-hour attempt cooldown.
    // A failed or ambiguous alert is not marked successful. Unchanged issues get
    // at most one reminder per day, including older issues beyond the snapshot limit.
    claim = await db.prepare(`UPDATE contact_monitor_state SET last_attempt_at=?
      WHERE singleton=1 AND (last_attempt_at IS NULL OR last_attempt_at<=?)
      AND (last_success_fingerprint IS NULL OR last_success_fingerprint<>?
        OR last_success_at IS NULL OR last_success_at<=?)`)
      .bind(now, now-COOLDOWN_MS, signature, now-REMINDER_MS).run();
    if (claim.success !== true || ![0,1].includes(claim.meta?.changes)) throw new Error("claim");
    if (claim.meta.changes === 0) {
      // A missing singleton is a broken migration, not a healthy suppression.
      const state = await db.prepare("SELECT singleton FROM contact_monitor_state WHERE singleton=1").first();
      if (!state) throw new Error("missing state");
      return {status:"suppressed", total:counts.total};
    }
  } catch {
    throw new Error("Contact monitor database check or claim failed");
  }

  try {
    // Cloudflare Email Service structured send binding; only fixed configuration
    // addresses, no visitor-controlled data, and no SMTP2GO dependency.
    const result = await env.CONTACT_MONITOR_EMAIL.send({
      from:env.CONTACT_MONITOR_FROM, to:env.CONTACT_MONITOR_TO,
      subject:"[Contact monitor] Delivery review required",
      text:message(counts, now)
    });
    if (typeof result?.messageId !== "string" || !result.messageId.trim()) throw new Error("missing alert ID");
  } catch {
    throw new Error("Contact monitor alert delivery failed or uncertain");
  }
  try {
    const saved = await db.prepare(`UPDATE contact_monitor_state
      SET last_success_at=?, last_success_fingerprint=?
      WHERE singleton=1 AND last_attempt_at=?`).bind(now,signature,now).run();
    if (saved.success !== true || saved.meta?.changes !== 1) throw new Error("save");
  } catch {
    throw new Error("Contact monitor alert accepted but bookkeeping failed");
  }
  return {status:"sent", total:counts.total};
}
