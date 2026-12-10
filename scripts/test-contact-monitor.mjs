import assert from "node:assert/strict";
import { test } from "node:test";
import { DatabaseSync } from "node:sqlite";
import { readFileSync } from "node:fs";
import { monitorContacts } from "../worker/contact-monitor.mjs";

const NOW = Date.parse("2026-12-10T05:00:00.000Z");
const MIN = 60_000;
const HOUR = 60 * MIN;
const DAY = 24 * HOUR;
const privateData = "PRIVATE-visitor-data@example.invalid";

function fixture(options = {}) {
  const sqlite = new DatabaseSync(":memory:");
  for (const name of ["0001_contact.sql", "0002_contact_monitor.sql", "0003_contact_resolution.sql"]) {
    sqlite.exec(readFileSync(new URL("../worker/migrations/" + name, import.meta.url), "utf8"));
  }
  const runSql = (statement, sql, args, method) =>
    sql.includes("?1") ? statement[method]({"?1":args[0]}) : statement[method](...args);
  const db = {
    prepare(sql) {
      const statement = sqlite.prepare(sql);
      function bind(...args) {
        return {
          async all() { return {success:true, results:runSql(statement,sql,args,"all")}; },
          async first() { return runSql(statement,sql,args,"get") ?? null; },
          async run() {
            if (options.failBookkeeping && sql.includes("SET last_success_at")) throw new Error(privateData);
            return {success:true, meta:{changes:Number(runSql(statement,sql,args,"run").changes)}};
          }
        };
      }
      return {...bind(), bind};
    }
  };
  const alerts = [];
  const env = {
    CONTACT_MONITOR_ENABLED:"1", CONTACT_MONITOR_FROM:"alerts@example.invalid",
    CONTACT_MONITOR_TO:"operator@example.invalid", CONTACT_DB:db,
    CONTACT_MONITOR_EMAIL:{
      async send(mail) {
        alerts.push(mail);
        if (options.failSend) throw new Error(privateData);
        return options.missingAlertId ? {} : {messageId:"mock-alert"};
      }
    }, ...options.env
  };
  let n = 0;
  function add(admin, reply, minutesAgo, adminProvider = "mock-admin", replyProvider = "mock-reply") {
    const id = "private-receipt-" + (++n);
    const stamp = new Date(NOW-minutesAgo*MIN).toISOString();
    sqlite.prepare(`INSERT INTO contact_receipts
      (id,payload_hash,payload,created_at,day,email_hash,admin_state,reply_state,admin_provider,reply_provider)
      VALUES (?,?,?,?,?,?,?,?,?,?)`)
      .run(id,"private-payload-hash",privateData,stamp,stamp.slice(0,10),"private-email-hash",admin,reply,adminProvider,replyProvider);
    return id;
  }
  return {
    sqlite, env, alerts, add,
    run:(now=NOW)=>monitorContacts(env,{now}),
    state:()=>sqlite.prepare("SELECT * FROM contact_monitor_state").get(),
    receipts:()=>sqlite.prepare("SELECT * FROM contact_receipts ORDER BY id").all()
  };
}

test("disabled is a no-op; enabled with invalid config fails closed", async () => {
  assert.deepEqual(await monitorContacts({}),{status:"disabled"});
  const f=fixture({env:{CONTACT_MONITOR_TO:"a@example.invalid\r\nBcc:bad@example.invalid"}});
  f.add("failed","failed",0);
  await assert.rejects(f.run(),/configuration invalid/);
  assert.equal(f.alerts.length,0);
  assert.equal(f.state().last_attempt_at,null);
});

test("healthy receipts and recent in-progress sends are ignored", async () => {
  const f=fixture();
  f.add("submitted","submitted",120);
  f.add("pending","sending",14);
  assert.deepEqual(await f.run(),{status:"healthy",total:0});
  assert.equal(f.alerts.length,0);
  assert.equal(f.state().last_attempt_at,null);
});

test("counts all issue categories separately and sends no visitor data", async () => {
  const f=fixture();
  f.add("pending","sending",15);
  f.add("sending","pending",16);
  f.add("failed","uncertain",0);
  f.add("uncertain","failed",0);
  f.add("submitted","submitted",1,null," \t\n");
  f.add("submitted","pending",1,"mock-provider","");
  const before=f.receipts();
  assert.deepEqual(await f.run(),{status:"sent",total:5});
  assert.equal(f.alerts.length,1);
  const mail=f.alerts[0];
  assert.equal(mail.from,f.env.CONTACT_MONITOR_FROM);
  assert.equal(mail.to,f.env.CONTACT_MONITOR_TO);
  for (const label of ["長時間未処理","長時間送信中","送信失敗","送信結果不明","送信識別子欠落"]) {
    assert.ok(mail.text.includes(label+": 1 / 1"),label);
  }
  assert.ok(mail.text.includes("要確認受付: 5 件"));
  const serialized=JSON.stringify(mail);
  for (const value of [privateData,"private-receipt","private-payload-hash","private-email-hash","mock-provider","mock-admin","mock-reply"]) assert.ok(!serialized.includes(value),value);
  assert.deepEqual(f.receipts(),before);
  assert.match(f.state().last_success_fingerprint,/^[a-f0-9]{64}$/);
});

test("staleness is measured from receipt creation at the exact threshold", async () => {
  const f=fixture();
  f.add("pending","sending",14);
  assert.equal((await f.run()).status,"healthy");
  assert.equal((await f.run(NOW+MIN)).status,"sent");
});

test("concurrent cron, hourly cooldown and unchanged daily reminder", async () => {
  const f=fixture();
  f.add("failed","submitted",1);
  const results=await Promise.all([f.run(),f.run(),f.run()]);
  assert.equal(results.filter(r=>r.status==="sent").length,1);
  assert.equal(f.alerts.length,1);
  assert.equal((await f.run(NOW+HOUR)).status,"suppressed");
  f.add("uncertain","submitted",1);
  assert.equal((await f.run(NOW+HOUR)).status,"sent");
  assert.equal((await f.run(NOW+HOUR+DAY-1)).status,"suppressed");
  assert.equal((await f.run(NOW+HOUR+DAY)).status,"sent");
  assert.equal(f.alerts.length,3);
});

test("a new issue inside the global cooldown waits until the next eligible cron", async () => {
  const f=fixture();
  f.add("failed","submitted",1);
  await f.run();
  f.add("failed","submitted",0);
  assert.equal((await f.run(NOW+HOUR-1)).status,"suppressed");
  assert.equal((await f.run(NOW+HOUR)).status,"sent");
  assert.equal(f.alerts.length,2);
});

test("send failure or missing alert ID never records success; retry alert only after cooldown", async () => {
  for (const options of [{failSend:true},{missingAlertId:true}]) {
    const f=fixture(options);
    f.add("failed","uncertain",0);
    const before=f.receipts();
    await assert.rejects(f.run(),{message:"Contact monitor alert delivery failed or uncertain"});
    assert.equal(f.state().last_attempt_at,NOW);
    assert.equal(f.state().last_success_at,null);
    assert.equal(f.state().last_success_fingerprint,null);
    assert.equal((await f.run(NOW+HOUR-1)).status,"suppressed");
    options.failSend=false; options.missingAlertId=false;
    assert.equal((await f.run(NOW+HOUR)).status,"sent");
    assert.equal(f.alerts.length,2);
    assert.deepEqual(f.receipts(),before);
  }
});

test("D1 failure or missing monitor migration stops sending", async () => {
  for (const broken of ["DROP TABLE contact_receipts","DROP TABLE contact_monitor_state","DELETE FROM contact_monitor_state"]) {
    const f=fixture();
    f.add("failed","submitted",1);
    f.sqlite.exec(broken);
    await assert.rejects(f.run(),{message:"Contact monitor database check or claim failed"});
    assert.equal(f.alerts.length,0);
  }
});

test("success bookkeeping failure is sanitized and still observes attempt cooldown", async () => {
  const options={failBookkeeping:true};
  const f=fixture(options);
  f.add("failed","submitted",1);
  await assert.rejects(f.run(),{message:"Contact monitor alert accepted but bookkeeping failed"});
  assert.equal(f.alerts.length,1);
  assert.equal(f.state().last_success_at,null);
  assert.equal((await f.run(NOW+HOUR-1)).status,"suppressed");
});

test("full counts are retained beyond the bounded fingerprint snapshot", async () => {
  const f=fixture();
  for (let i=0;i<205;i++) f.add("failed","submitted",i);
  assert.deepEqual(await f.run(),{status:"sent",total:205});
  assert.ok(f.alerts[0].text.includes("送信失敗: 205 / 0"));
});

test("manual attestation closes only one leg without changing receipt; reopening restores the alert", async () => {
  const f=fixture();
  const id=f.add("failed","uncertain",60,null,null);
  const before=f.receipts();
  const record=(kind,outcome,state,seq,evidence)=>f.sqlite.prepare(`INSERT INTO contact_resolution_events
    (event_id,receipt_id,kind,outcome,observed_state,observed_missing,observed_seq,evidence)
    VALUES (?,?,?,?,?,1,?,?)`).run(crypto.randomUUID(),id,kind,outcome,state,seq,evidence);
  record("admin","handled","failed",0,"manual_handled");
  assert.deepEqual(await f.run(),{status:"sent",total:1});
  assert.ok(f.alerts[0].text.includes("送信失敗: 0 / 0"));
  assert.ok(f.alerts[0].text.includes("送信結果不明: 0 / 1"));
  record("reply","delivered","uncertain",0,"recipient_confirmation");
  assert.deepEqual(await f.run(NOW+HOUR),{status:"healthy",total:0});
  const seq=f.sqlite.prepare("SELECT MAX(seq) AS n FROM contact_resolution_events WHERE receipt_id=? AND kind='admin'").get(id).n;
  record("admin","reopen","failed",seq,"correction");
  assert.deepEqual(await f.run(NOW+HOUR),{status:"sent",total:1});
  assert.ok(f.alerts[1].text.includes("送信失敗: 1 / 0"));
  assert.deepEqual(f.receipts(),before);
});

test("missing resolution schema fails closed", async () => {
  const f=fixture();
  f.add("failed","submitted",1);
  f.sqlite.exec("DROP VIEW contact_resolution_effective");
  await assert.rejects(f.run(),{message:"Contact monitor database check or claim failed"});
  assert.equal(f.alerts.length,0);
});
