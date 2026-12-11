// Isolated actual Workers runtime and D1, never a real mail provider or cloud DB.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { toolingUrl } from "./ops-paths.mjs";
const { Miniflare, convertV4MiniflareOptions } = await import(toolingUrl("wrangler-tooling", "node_modules/miniflare/dist/src/index.js"));
const root=new URL('../',import.meta.url);
const monitor=readFileSync(new URL('worker/contact-monitor.mjs',root),'utf8');
const sqlParser = [
  "import sqlite3,json,pathlib",
  "stmts=[]",
  "buf=''",
  "for p in sorted(pathlib.Path('worker/migrations').glob('*.sql')):",
  " for line in p.read_text(encoding='utf-8').splitlines(True):",
  "  buf+=line",
  "  if sqlite3.complete_statement(buf):",
  "   stmts.append(buf.strip()); buf=''",
  "assert not buf.strip()",
  "print(json.dumps(stmts))"
].join("\n");
const statements=JSON.parse(execFileSync('python',['-B','-c',sqlParser],{cwd:fileURLToPath(root),encoding:'utf8'}));
const script = [
  "import {monitorContacts} from './contact-monitor.mjs';",
  "export default {async fetch(request,env){",
  "const now=Number(new URL(request.url).searchParams.get('now'));",
  "let count=0;",
  "const r=await monitorContacts({...env,CONTACT_MONITOR_ENABLED:'1',CONTACT_MONITOR_FROM:'alerts@example.invalid',CONTACT_MONITOR_TO:'operator@example.invalid',CONTACT_MONITOR_EMAIL:{async send(mail){if(mail.to!=='operator@example.invalid'||mail.text.includes('fixture-private'))throw Error('unsafe mock');count++;return {messageId:'local-qa'};}}},{now});",
  "return Response.json({...r,mailCount:count});}}"
].join("\n");
const mf=new Miniflare(convertV4MiniflareOptions({
  modules:[{type:'ESModule',path:'main.mjs',contents:script},{type:'ESModule',path:'contact-monitor.mjs',contents:monitor}],
  compatibilityDate:'2026-12-01',d1Databases:{CONTACT_DB:'monitor-qa-isolated'},d1Persist:false
}));
try {
 const db=await mf.getD1Database('CONTACT_DB');
 await db.batch(statements.map(s=>db.prepare(s)));
 const now=Date.now(),hour=3600000;
 const run=async n=>{const r=await mf.dispatchFetch('http://local.invalid/?now='+n);assert.equal(r.status,200);return r.json()};
 assert.deepEqual(await run(now),{status:'healthy',total:0,mailCount:0});
 const id='a0000000-0000-4000-8000-000000000001',stamp=new Date(now-hour).toISOString();
 await db.prepare("INSERT INTO contact_receipts VALUES (?,?,?,?,?,?,?,?,?,?)").bind(id,'fixture-hash','fixture-private',stamp,stamp.slice(0,10),'fixture-email','failed','uncertain',null,null).run();
 assert.deepEqual(await run(now),{status:'sent',total:1,mailCount:1});
 assert.deepEqual(await run(now+hour),{status:'suppressed',total:1,mailCount:0});
 const record=async (n,kind,outcome,state,seq,evidence)=>db.prepare("INSERT INTO contact_resolution_events (event_id,receipt_id,kind,outcome,observed_state,observed_missing,observed_seq,evidence) VALUES (?,?,?,?,?,1,?,?)").bind('b0000000-0000-4000-8000-'+String(n).padStart(12,'0'),id,kind,outcome,state,seq,evidence).run();
 await record(1,'admin','handled','failed',0,'manual_handled');
 assert.deepEqual(await run(now+hour),{status:'sent',total:1,mailCount:1});
 await record(2,'reply','delivered','uncertain',0,'recipient_confirmation');
 assert.deepEqual(await run(now+2*hour),{status:'healthy',total:0,mailCount:0});
 const seq=(await db.prepare("SELECT MAX(seq) AS n FROM contact_resolution_events WHERE receipt_id=? AND kind='admin'").bind(id).first()).n;
 await record(3,'admin','reopen','failed',seq,'correction');
 assert.deepEqual(await run(now+2*hour),{status:'sent',total:1,mailCount:1});
 const row=await db.prepare("SELECT admin_state,reply_state FROM contact_receipts").first();
 assert.equal(row.admin_state,'failed');assert.equal(row.reply_state,'uncertain');
 console.log('Actual local Workers runtime + D1: 6 monitor transitions PASS, receipt unchanged; simulated mail only');
} finally {await mf.dispose();}
