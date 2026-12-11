// Isolated actual Workers runtime/D1. No external mail, production data or cloud writes.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { toolingUrl } from "./ops-paths.mjs";
const { Miniflare, convertV4MiniflareOptions } = await import(toolingUrl("wrangler-tooling", "node_modules/miniflare/dist/src/index.js"));
const root = new URL("../", import.meta.url);
const parser = [
  "import sqlite3,json,pathlib",
  "stmts=[];buf=''",
  "for p in sorted(pathlib.Path('worker/migrations').glob('*.sql')):",
  " for line in p.read_text(encoding='utf-8').splitlines(True):",
  "  buf+=line",
  "  if sqlite3.complete_statement(buf):",
  "   stmts.append(buf.strip());buf=''",
  "assert not buf.strip()",
  "print(json.dumps(stmts))"
].join("\n");
const statements = JSON.parse(execFileSync("python", ["-B", "-c", parser], {cwd:fileURLToPath(root),encoding:"utf8"}));
const mf = new Miniflare(convertV4MiniflareOptions({
  modules: [
    {type:"ESModule",path:"main.mjs",contents:`import {retainContacts} from './contact-retention.mjs';
      export default {async fetch(_request,env){return Response.json(await retainContacts(env));}}`},
    {type:"ESModule",path:"contact-retention.mjs",contents:readFileSync(new URL("worker/contact-retention.mjs",root),"utf8")}
  ],
  compatibilityDate:"2026-12-01",d1Databases:{CONTACT_DB:"retention-isolated"},d1Persist:false
}));
try {
  const db = await mf.getD1Database("CONTACT_DB");
  await db.batch(statements.map(s => db.prepare(s)));
  const id = n => "a0000000-0000-4000-8000-" + String(n).padStart(12,"0");
  const old = "2000-01-01T00:00:00Z";
  const recent = new Date().toISOString();
  const insert = async (n, a="submitted", r="submitted", done=null, provider="test") => {
    await db.prepare("INSERT INTO contact_receipts VALUES (?,?,?,?,?,?,?,?,?,?)")
      .bind(id(n),"synthetic-hash","synthetic-body",old,old.slice(0,10),"synthetic-email",a,r,
        a==="submitted"?provider:null,r==="submitted"?"test":null).run();
    if (done) await db.prepare("INSERT INTO contact_completion VALUES (?,?)").bind(id(n),done).run();
  };
  await insert(1,"submitted","submitted",old);
  await insert(2); // never completed
  await insert(3,"submitted","submitted",recent); // not yet a year
  await insert(4,"failed","submitted",old); // unresolved
  await insert(5,"sending","submitted",old); // in flight
  await insert(6,"submitted","submitted",old,""); // missing provider ID
  await insert(7,"failed","uncertain",old); // manually settled
  await insert(8,"submitted","submitted",old); // reopened
  await db.prepare("DELETE FROM contact_completion WHERE receipt_id=?").bind(id(8)).run();
  await insert(9,"submitted","submitted","1999-01-01T00:00:00Z"); // invalid completion
  await insert(10,"submitted","submitted",old); // child records
  await db.prepare("INSERT INTO contact_delivery_diagnostics(receipt_id,kind,recorded_at,phase) VALUES (?,'admin',?,'response')")
    .bind(id(10),old).run();
  for (const [n,kind,state] of [[1,"admin","failed"],[2,"reply","uncertain"]]) {
    await db.prepare("INSERT INTO contact_resolution_events(event_id,receipt_id,kind,outcome,observed_state,observed_missing,observed_seq,evidence) VALUES (?,?,?,?,?,1,0,'manual_handled')")
      .bind("b0000000-0000-4000-8000-"+String(n).padStart(12,"0"),id(7),kind,"handled",state).run();
  }
  await assert.rejects(db.prepare("DELETE FROM contact_receipts WHERE id=?").bind(id(2)).run());
  await assert.rejects(db.prepare("DELETE FROM contact_resolution_events WHERE receipt_id=?").bind(id(7)).run());
  const run = async () => {
    const response = await mf.dispatchFetch("http://local.invalid/");
    assert.equal(response.status,200);
    return response.json();
  };
  // Any failure in the cascade must roll back the entire sweep, including audit.
  await db.prepare("CREATE TRIGGER test_abort_purge BEFORE DELETE ON contact_receipts BEGIN SELECT RAISE(ABORT,'fixture abort'); END;").run();
  const failed = await mf.dispatchFetch("http://local.invalid/");
  assert.equal(failed.status,500);
  for (const [table,count] of [["contact_receipts",10],["contact_retention_runs",0],["contact_retention_queue",0],["contact_resolution_events",2],["contact_delivery_diagnostics",1]]) {
    assert.equal((await db.prepare("SELECT COUNT(*) AS n FROM "+table).first()).n,count);
  }
  await db.prepare("DROP TRIGGER test_abort_purge").run();
  assert.deepEqual(await run(),{deleted_count:3});
  const rows = await db.prepare("SELECT id FROM contact_receipts ORDER BY id").all();
  assert.deepEqual(rows.results.map(x=>x.id),[2,3,4,5,6,8,9].map(id));
  for (const table of ["contact_retention_queue","contact_resolution_events","contact_delivery_diagnostics"]) {
    assert.equal((await db.prepare("SELECT COUNT(*) AS n FROM "+table).first()).n,0);
  }
  await insert(11,"submitted","submitted",old);
  assert.deepEqual(await run(),{deleted_count:3}); // same day cannot repeat
  assert.equal((await db.prepare("SELECT COUNT(*) AS n FROM contact_receipts WHERE id=?").bind(id(11)).first()).n,1);
  const audit=await db.prepare("SELECT * FROM contact_retention_runs").all();
  assert.equal(audit.results.length,1);
  assert.deepEqual(Object.keys(audit.results[0]).sort(),["day","deleted_count","ran_at"]);
  console.log("Actual isolated D1: expiration, unresolved/in-flight, reopen, child cleanup, append-only, atomic failure rollback, daily idempotency PASS");
} finally { await mf.dispose(); }
