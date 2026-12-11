// Daily deletion is an atomic, database-clock-based sweep. No visitor data logged.
export async function retainContacts(env) {
  const db = env.CONTACT_DB;
  if (!db) throw new Error("Contact retention database unavailable");
  try {
    const result = await db.prepare(`INSERT INTO contact_retention_runs(day)
      VALUES(date('now','+9 hours')) ON CONFLICT(day) DO NOTHING`).run();
    if (result.success !== true) throw new Error("sweep");
    const row = await db.prepare(`SELECT deleted_count FROM contact_retention_runs
      WHERE day=date('now','+9 hours')`).first();
    if (!Number.isSafeInteger(row?.deleted_count) || row.deleted_count < 0) throw new Error("audit");
    return {deleted_count: row.deleted_count};
  } catch {
    throw new Error("Contact retention sweep failed");
  }
}
