import assert from "node:assert/strict";
import { test } from "node:test";
import { DatabaseSync } from "node:sqlite";
import { readFileSync } from "node:fs";
import { handleContact, buildMails } from "../worker/contact.mjs";

const hostname="candidate.example.invalid", origin="https://"+hostname;
const base={"your-name":"テスト太郎","your-kana":"テストタロウ","your-company":"","your-mail":"test@example.invalid","your-menu":"お仕事依頼のご相談","your-message":"テスト本文\n2行目","your-accept[]":"プライバシーポリシーに同意する"};
function fixture(options={}) {
  const sqlite=new DatabaseSync(":memory:");
  sqlite.exec(readFileSync(new URL("../worker/migrations/0001_contact.sql",import.meta.url),"utf8"));
  sqlite.exec(readFileSync(new URL("../worker/migrations/0004_contact_diagnostics.sql",import.meta.url),"utf8"));
  const db={prepare(sql){return {bind(...args){return {
    async first(){return sqlite.prepare(sql).get(...args)??null;},
    async run(){return {meta:{changes:Number(sqlite.prepare(sql).run(...args).changes)}};}
  };}};}};
  const env={CONTACT_DB:db,CONTACT_ENABLED:"1",TURNSTILE_SECRET:"fake-secret",TURNSTILE_SITEKEY:"fake-sitekey",SMTP2GO_API_KEY:"fake-api",CONTACT_FROM:"sender@example.invalid",CONTACT_TO:"admin@example.invalid",CONTACT_REPLY_TO:"reply@example.invalid",CONTACT_HOSTNAME:hostname,...options.env};
  const mails=[], checks=[];
  async function mockFetch(url,init){
    const body=JSON.parse(init.body);
    if(url.includes("siteverify")){
      checks.push(body);
      return Response.json({success:true,hostname:env.CONTACT_HOSTNAME,action:"contact",...options.verify});
    }
    assert.equal(url,"https://api.smtp2go.com/v3/email/send");
    assert.equal(init.headers["X-Smtp2go-Api-Key"],"fake-api");
    mails.push(body);
    if(options.providerResponse) return options.providerResponse(mails.length);
    if(options.timeoutAt===mails.length) throw new Error("network");
    if(options.failAt===mails.length) return Response.json({data:{succeeded:0,failed:1}});
    return Response.json({data:{succeeded:1,failed:0,email_id:"fake-"+mails.length}});
  }
  const call=(input,override={})=>handleContact(new Request("https://"+env.CONTACT_HOSTNAME+"/api/contact",{method:"POST",headers:{"Content-Type":"application/json",Origin:"https://"+env.CONTACT_HOSTNAME,...override.headers},body:JSON.stringify(input)}),env,mockFetch);
  const payload=(extra={})=>({...base,id:crypto.randomUUID(),token:"fake-token",...extra});
  return {sqlite,env,mails,checks,call,payload,mockFetch};
}
test("normal submit, mail templates, D1 persistence and duplicate prevention",async()=>{
  const f=fixture(), data=f.payload();
  const res=await f.call(data);
  assert.equal(res.status,200);assert.equal((await res.json()).status,"mail_sent");
  assert.equal(f.mails.length,2);
  assert.equal(f.mails[0].subject,"フォームからお問い合わせがありました。");
  assert.equal(f.mails[1].subject,"お問い合わせありがとうございます");
  assert.deepEqual(f.mails[0].to,["admin@example.invalid"]);
  assert.deepEqual(f.mails[1].to,[base["your-mail"]]);
  assert.equal(f.mails[0].custom_headers[0].value,base["your-mail"]);
  assert.equal(f.mails[1].custom_headers[0].value,"reply@example.invalid");
  assert.ok(f.mails.every(m=>m.text_body.includes(base["your-message"])));
  const row=f.sqlite.prepare("SELECT * FROM contact_receipts").get();
  assert.equal(row.admin_state,"submitted");assert.equal(row.reply_state,"submitted");
  assert.equal(JSON.parse(row.payload)["your-name"],base["your-name"]);
  assert.equal((await f.call({...data,token:"new-token"})).status,200);
  assert.equal(f.mails.length,2);assert.equal(f.checks.length,1);
  assert.equal((await f.call({...data,"your-message":"different"})).status,409);
});
test("concurrent duplicate: only one pair sent",async()=>{
  const f=fixture(), data=f.payload();
  const responses=await Promise.all([f.call(data),f.call(data),f.call(data)]);
  assert.ok(responses.every(x=>[200,202].includes(x.status)));
  assert.equal(f.mails.length,2);
});
test("required, kana, enum, email injection, consent and message limit",async()=>{
  const f=fixture();
  for(const bad of [{"your-name":""},{"your-kana":"ひらがな"},{"your-menu":"unknown"},{"your-mail":"x@example.invalid\r\nBcc:y@example.invalid"},{"your-accept[]":""},{"your-message":"x".repeat(10001)}]){
    assert.equal((await f.call(f.payload(bad))).status,400);
  }
  assert.equal(f.mails.length,0);assert.equal(f.checks.length,0);
});
test("origin, token, hostname, action and disabled config fail closed",async()=>{
  const f=fixture();
  assert.equal((await f.call(f.payload(),{headers:{Origin:"https://evil.invalid"}})).status,403);
  assert.equal((await f.call(f.payload({token:""}))).status,400);
  for(const verify of [{success:false},{hostname:"evil.invalid"},{action:"other"}]){
    const g=fixture({verify});
    assert.equal((await g.call(g.payload())).status,400);
    assert.equal(g.mails.length,0);
  }
  const g=fixture({env:{CONTACT_ENABLED:"0"}});
  assert.equal((await g.call(g.payload())).status,503);
  const config=await handleContact(new Request(origin+"/api/contact/config"),f.env,f.mockFetch);
  assert.deepEqual(await config.json(),{sitekey:"fake-sitekey"});
});
test("daily and recipient limits",async()=>{
  const f=fixture({env:{CONTACT_DAILY_LIMIT:"3"}});
  for(let i=0;i<2;i++) assert.equal((await f.call(f.payload())).status,200);
  assert.equal((await f.call(f.payload())).status,429);
  assert.equal((await f.call(f.payload({"your-mail":"other@example.invalid"}))).status,200);
  assert.equal((await f.call(f.payload({"your-mail":"third@example.invalid"}))).status,429);
  assert.equal(f.mails.length,6);
});
test("dedicated QA allows ten same-recipient receipts, no more and no duplicate delivery",async()=>{
  const recipient="uchiwa.cs@gmail.com";
  const settings={CONTACT_MAIL_QA:"1",CONTACT_TEST_ONLY:"1",CONTACT_TEST_EMAIL:recipient,CONTACT_DAILY_LIMIT:"10",CONTACT_HOSTNAME:"uchiwa-production-mail-qa.uchiwa-design.workers.dev"};
  const f=fixture({env:settings});
  const payloads=Array.from({length:10},()=>f.payload({"your-mail":recipient}));
  const results=await Promise.all(payloads.map(p=>f.call(p)));
  assert.ok(results.every(r=>r.status===200));
  assert.equal((await f.call(f.payload({"your-mail":recipient}))).status,429);
  assert.equal((await f.call(f.payload({"your-mail":"other@example.invalid"}))).status,400);
  assert.equal((await f.call(payloads[0])).status,200);
  assert.equal(f.mails.length,20);
  for(const overrides of [{CONTACT_HOSTNAME:hostname},{CONTACT_TEST_ONLY:"0"},{CONTACT_MAIL_QA:"0"},{CONTACT_TEST_EMAIL:base["your-mail"]}]){
    const g=fixture({env:{...settings,...overrides}});
    for(let i=0;i<2;i++)assert.equal((await g.call(g.payload({"your-mail":g.env.CONTACT_TEST_EMAIL}))).status,200);
    assert.equal((await g.call(g.payload({"your-mail":g.env.CONTACT_TEST_EMAIL}))).status,429);
    assert.equal(g.mails.length,4);
  }
});
test("provider rejection and ambiguous delivery persisted without retry",async()=>{
  for(const options of [{failAt:1},{timeoutAt:2}]){
    const f=fixture(options), data=f.payload();
    const res=await f.call(data);
    assert.equal(res.status,202);assert.equal((await res.json()).status,"accepted");
    const row=f.sqlite.prepare("SELECT * FROM contact_receipts").get();
    assert.equal(options.failAt?row.admin_state:row.reply_state,options.failAt?"failed":"uncertain");
    assert.equal((await f.call(data)).status,202);
    assert.equal(f.mails.length,2);
  }
});
test("malformed JSON, oversized body and storage unavailable",async()=>{
  const f=fixture();
  for(const body of ["not-json",JSON.stringify({x:"x".repeat(66000)})]){
    const res=await handleContact(new Request(origin+"/api/contact",{method:"POST",headers:{"Content-Type":"application/json",Origin:origin},body}),f.env,f.mockFetch);
    assert.equal(res.status,400);
  }
  f.sqlite.close();
  assert.equal((await f.call(f.payload())).status,503);
  assert.equal(f.mails.length,0);
});
test("candidate rejects all but configured test recipient, missing allowlist fails closed",async()=>{
  const f=fixture({env:{CONTACT_TEST_ONLY:"1",CONTACT_TEST_EMAIL:base["your-mail"]}});
  assert.equal((await f.call(f.payload({"your-mail":"other@example.invalid"}))).status,400);
  assert.equal(f.mails.length,0); assert.equal(f.checks.length,0);
  assert.equal((await f.call(f.payload())).status,200);
  assert.equal(f.mails.length,2);
  const g=fixture({env:{CONTACT_TEST_ONLY:"1"}});
  assert.equal((await g.call(g.payload())).status,503);
  assert.equal(g.mails.length,0);
});
test("private diagnostics distinguish HTTP rejection from non-JSON and retain no payload",async()=>{
  const requestId="22e5acba-43bf-11e6-ae42-408d5cce2644";
  const f=fixture({env:{CONTACT_DIAGNOSTICS_ENABLED:"1"},providerResponse:i=>i===1
    ? Response.json({request_id:requestId,data:{error_code:"E_ApiResponseCodes.ENDPOINT_PERMISSION_DENIED",error:"private@example.invalid",field_validation_errors:{fieldname:"sender",message:"SECRET"}}},{status:400})
    : new Response("private response",{status:502})});
  const data=f.payload();
  const res=await f.call(data);
  assert.equal(res.status,202);
  assert.equal((await res.json()).status,"accepted");
  const rows=f.sqlite.prepare("SELECT kind,phase,http_status,error_code,request_id,field_name FROM contact_delivery_diagnostics ORDER BY kind").all().map(r=>({...r}));
  assert.deepEqual(rows,[
    {kind:"admin",phase:"response",http_status:400,error_code:"ENDPOINT_PERMISSION_DENIED",request_id:requestId,field_name:"sender"},
    {kind:"reply",phase:"invalid_json",http_status:502,error_code:null,request_id:null,field_name:null}
  ]);
  assert.equal((await f.call(data)).status,202);
  assert.equal(f.mails.length,2);
  assert.equal(f.sqlite.prepare("SELECT COUNT(*) AS n FROM contact_delivery_diagnostics").get().n,2);
});
test("unknown fields and error codes cannot leak private values; diagnostics opt-in",async()=>{
  const response=()=>Response.json({request_id:"SECRET",error_code:"SECRET",field_validation_errors:{fieldname:"private@example.invalid"}},{status:401});
  const f=fixture({env:{CONTACT_DIAGNOSTICS_ENABLED:"1"},providerResponse:response});
  assert.equal((await f.call(f.payload())).status,202);
  const rows=f.sqlite.prepare("SELECT error_code,request_id,field_name,http_status FROM contact_delivery_diagnostics").all();
  assert.equal(rows.length,2);
  assert.ok(rows.every(r=>r.error_code==="OTHER"&&r.request_id===null&&r.field_name===null&&r.http_status===401));
  const g=fixture({providerResponse:response});
  assert.equal((await g.call(g.payload())).status,202);
  assert.equal(g.sqlite.prepare("SELECT COUNT(*) AS n FROM contact_delivery_diagnostics").get().n,0);
});
test("diagnostics storage failure preserves receipt and no duplicate sends",async()=>{
  const f=fixture({env:{CONTACT_DIAGNOSTICS_ENABLED:"1"}});
  f.sqlite.exec("DROP TABLE contact_delivery_diagnostics");
  const data=f.payload();
  assert.equal((await f.call(data)).status,200);
  assert.equal((await f.call(data)).status,200);
  assert.equal(f.mails.length,2);
});
