import assert from "node:assert/strict";
import { test } from "node:test";
import { DatabaseSync } from "node:sqlite";
import { readFileSync } from "node:fs";
import entry, {PROBE} from "../worker/mail-monitor-qa.mjs";
import { HOST, RECIPIENT } from "../worker/mail-qa.mjs";

test("isolated QA monitor is authenticated, disabled for all other routes, and sends once",async()=>{
  const db=new DatabaseSync(":memory:");
  try {
    for(const m of ["0001_contact.sql","0002_contact_monitor.sql","0003_contact_resolution.sql","0004_contact_diagnostics.sql"])
      db.exec(readFileSync(new URL("../worker/migrations/"+m,import.meta.url),"utf8"));
    const auth="Basic "+Buffer.from("fake:fake").toString("base64");
    const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(auth));
    const now=new Date().toISOString();
    const stmt=db.prepare("INSERT INTO contact_receipts VALUES (?,?,?,?,?,?,?,?,?,?)");
    for(let i=0;i<4;i++)stmt.run(crypto.randomUUID(),"fake"+i,"fixture-private",now,now.slice(0,10),"fake",i<2?"uncertain":"submitted",i<2?"uncertain":"submitted",i<2?null:"fake-id",i<2?null:"fake-id");
    const wrapper={prepare(sql){return {first:async()=>db.prepare(sql).get()??null,bind(...args){return {
      all:async()=>({success:true,results:db.prepare(sql).all(...args)}),
      run:async()=>({success:true,meta:{changes:Number(db.prepare(sql).run(...args).changes)}})
    }}}}};
    let sends=0;
    const env={CANDIDATE_AUTH_HASH:Buffer.from(digest).toString("hex"),
      MAIL_QA_EXPIRES:new Date(Date.now()+3600000).toISOString(),CONTACT_HOSTNAME:HOST,
      CONTACT_FROM:"info@uchiwa-design.net",CONTACT_TO:"info@uchiwa-design.net",CONTACT_REPLY_TO:"info@uchiwa-design.net",
      CONTACT_TEST_EMAIL:RECIPIENT,CONTACT_DAILY_LIMIT:"10",CONTACT_ENABLED:"0",CONTACT_MONITOR_ENABLED:"0",
      MONITOR_QA_ONCE:"1",CONTACT_DB:wrapper,CONTACT_MONITOR_FROM:"sender@example.invalid",CONTACT_MONITOR_TO:"operator@example.invalid",
      CONTACT_MONITOR_EMAIL:{async send(mail){sends++;assert.equal(mail.to,"operator@example.invalid");assert.ok(!mail.text.includes("fixture-private"));return {messageId:"fake"}}}};
    const call=(method="POST",path="/api/monitor-qa",headers={},changes={},body={probe:PROBE})=>entry.fetch(new Request("https://"+HOST+path,{method,headers:{Authorization:auth,Origin:"https://"+HOST,"Content-Type":"application/json",...headers},...(method==="POST"?{body:JSON.stringify(body)}:{})}),{...env,...changes});
    assert.equal((await call("POST","/api/monitor-qa",{Authorization:""})).status,401);
    assert.deepEqual(await (await call("GET")).json(),{status:"ready",probe:PROBE,total:2,emailBinding:true});
    assert.equal((await call("POST","/api/monitor-qa",{},{},{probe:"old"})).status,400);
    assert.equal((await call("POST","/api/contact")).status,404);
    assert.equal((await call("POST","/api/monitor-qa",{Origin:"https://example.invalid"})).status,404);
    assert.equal((await call("POST","/api/monitor-qa",{},{CONTACT_ENABLED:"1"})).status,503);
    assert.equal(sends,0);
    assert.equal(db.prepare("SELECT last_attempt_at FROM contact_monitor_state").get().last_attempt_at,null);
    assert.deepEqual(await (await call()).json(),{status:"sent",total:2});
    assert.equal((await call()).status,409);
    assert.equal(sends,1);
    assert.equal(db.prepare("SELECT COUNT(*) AS n FROM contact_receipts").get().n,4);
  }finally{db.close()}
});
