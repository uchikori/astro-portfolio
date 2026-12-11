import { deliveryDiagnostic } from "./contact-diagnostics.mjs";
const MENU = new Set(["公開中の実績について（削除依頼等）","非公開の実績について","お仕事依頼のご相談","その他ご質問等"]);
const CONSENT = "プライバシーポリシーに同意する";
const MAX_BODY = 65536;
const EMAIL = /^[A-Za-z0-9.!#$%&'*+/=?^_\x60{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?\.[A-Za-z]{2,63}$/;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
const fail = "メッセージの送信に失敗しました。後でまたお試しください。";
const json = (obj, status=200) => Response.json(obj, {status, headers: {"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"}});
const error = (status=503) => json({status:"mail_failed", message:fail}, status);
function validEmail(v) { return typeof v === "string" && v.length <= 254 && EMAIL.test(v) && !v.includes(".."); }
function configOK(env) {
  return !!(env.CONTACT_DB && env.TURNSTILE_SECRET && env.TURNSTILE_SITEKEY && env.SMTP2GO_API_KEY &&
    validEmail(env.CONTACT_FROM) && validEmail(env.CONTACT_TO) && validEmail(env.CONTACT_REPLY_TO) &&
    env.CONTACT_HOSTNAME && env.CONTACT_ENABLED === "1" &&
    (env.CONTACT_TEST_ONLY !== "1" || validEmail(env.CONTACT_TEST_EMAIL)));
}
export function validateContact(input) {
  const data = {}, invalid = [];
  const fields = [["your-name",120],["your-kana",120],["your-company",200],["your-mail",254],["your-menu",100],["your-message",10000]];
  for (const [key,max] of fields) {
    const raw = input[key];
    if (typeof raw !== "string") { invalid.push({field:key,message:"入力内容を確認してください。"}); continue; }
    const value = raw.trim();
    if ((!value && key !== "your-company") || value.length > max || /[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/.test(value) || (key !== "your-message" && /[\r\n]/.test(value))) {
      invalid.push({field:key,message:"入力内容を確認してください。"});
    } else if (key === "your-mail" && !validEmail(value)) {
      invalid.push({field:key,message:"メールアドレスの形式が正しくありません。"});
    } else if (key === "your-kana" && !/^[ァ-ヾ]+$/u.test(value)) {
      invalid.push({field:key,message:"全角カタカナで入力してください。"});
    } else if (key === "your-menu" && !MENU.has(value)) {
      invalid.push({field:key,message:"お問い合わせ種別を選択してください。"});
    }
    data[key] = value;
  }
  if (input["your-accept[]"] !== CONSENT) invalid.push({field:"your-accept",message:"プライバシーポリシーに同意してください。"});
  return {data, invalid};
}
export function buildMails(data, env, id) {
  const fields = ["■お名前: "+data["your-name"],"■フリガナ: "+data["your-kana"],"■会社名:"+data["your-company"],"■メールアドレス:"+data["your-mail"],"■問合せ種別:"+data["your-menu"],"■問い合わせ内容題名: ",data["your-message"]].join("\n");
  const common = "============================\n";
  const admin = "お問い合わせ担当各位\n\n"+data["your-name"]+"様よりお問い合わせを頂きました。\nご対応をよろしくお願い致します。\n"+common+"お問い合わせ内容\n"+common+fields+"\n\n----------------------------\n以上";
  const reply = "この度はお問い合わせありがとうございます。\nお問い合わせ内容により、返信にお時間を頂く場合もありますがご了承下さい。\n\n"+common+"以下の内容でメールを受け付けました。\n"+common+fields+"\n\n-----------------------------\nUCHIWA Creative Studio.\n山内友暉\n【受付時間】\n9:00～18:00(土・日・祝日を除く)\n-----------------------------";
  const make = (to,subject,text_body,replyTo,kind) => ({sender:"UCHIWA Creative Studio. <"+env.CONTACT_FROM+">",to:[to],subject,text_body,custom_headers:[{header:"Reply-To",value:replyTo},{header:"X-Contact-Reference",value:id+"-"+kind}]});
  return [make(env.CONTACT_TO,"フォームからお問い合わせがありました。",admin,data["your-mail"],"admin"),make(data["your-mail"],"お問い合わせありがとうございます",reply,env.CONTACT_REPLY_TO,"reply")];
}
async function boundedJSON(request) {
  if (!/^application\/json(?:;|$)/i.test(request.headers.get("Content-Type")||"")) throw new Error("type");
  if (Number(request.headers.get("Content-Length")) > MAX_BODY || !request.body) throw new Error("size");
  const reader = request.body.getReader();
  const decoder = new TextDecoder("utf-8",{fatal:true});
  let text = "", bytes = 0;
  try {
    while (true) {
      const {done,value} = await reader.read();
      if (done) break;
      bytes += value.byteLength;
      if (bytes > MAX_BODY) { await reader.cancel(); throw new Error("size"); }
      text += decoder.decode(value,{stream:true});
    }
    text += decoder.decode();
    const obj = JSON.parse(text);
    if (!obj || typeof obj !== "object" || Array.isArray(obj)) throw new Error("json");
    return obj;
  } finally { reader.releaseLock(); }
}
const digest = async value => Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(value))),x=>x.toString(16).padStart(2,"0")).join("");
function receipt(row,id) {
  const complete = row.admin_state === "submitted" && row.reply_state === "submitted";
  return json({status:complete?"mail_sent":"accepted",message:complete?"ありがとうございます。メッセージは送信されました。":"お問い合わせを受け付けました。メール配送の確認中です。再送せず、担当者からの連絡をお待ちください。",reference:id},complete?200:202);
}
async function verify(input, env, fetcher) {
  const response = await fetcher("https://challenges.cloudflare.com/turnstile/v0/siteverify",{
    method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({secret:env.TURNSTILE_SECRET,response:input.token,idempotency_key:crypto.randomUUID()}),
    signal:AbortSignal.timeout(8000)
  });
  if (!response.ok) return false;
  const result = await response.json();
  return result.success === true && result.action === "contact" && result.hostname === env.CONTACT_HOSTNAME;
}
async function deliver(mail, env, fetcher) {
  let response;
  try {
    response = await fetcher("https://api.smtp2go.com/v3/email/send",{
      method:"POST",headers:{"Content-Type":"application/json","X-Smtp2go-Api-Key":env.SMTP2GO_API_KEY},
      body:JSON.stringify(mail),signal:AbortSignal.timeout(10000)
    });
    let result;
    try { result = await response.json(); }
    catch { return ["uncertain","",deliveryDiagnostic(response,null,"invalid_json")]; }
    const diagnostic = deliveryDiagnostic(response,result,"response");
    if (response.ok && result?.data?.succeeded === 1 && result.data?.failed === 0) {
      const provider = result.data.email_id || result.data.schedule_id || result.request_id || "";
      return ["submitted",String(provider).slice(0,200),diagnostic];
    }
    if (result?.data?.succeeded === 0 && result.data?.failed === 1) return ["failed","",diagnostic];
    return ["uncertain","",diagnostic];
  } catch (error) {
    return ["uncertain","",deliveryDiagnostic(response,null,error?.name === "TimeoutError" || error?.name === "AbortError" ? "timeout" : "transport")];
  }
}
export async function handleContact(request, env, fetcher=fetch) {
  const url = new URL(request.url);
  if (url.pathname === "/api/contact/config") {
    if (request.method !== "GET") return error(405);
    return configOK(env) ? json({sitekey:env.TURNSTILE_SITEKEY}) : error();
  }
  if (request.method !== "POST") return error(405);
  if (!configOK(env)) return error();
  if (url.hostname !== env.CONTACT_HOSTNAME || request.headers.get("Origin") !== url.origin) return error(403);
  let input;
  try { input=await boundedJSON(request); } catch { return error(400); }
  const {data,invalid}=validateContact(input);
  if (invalid.length) return json({status:"validation_failed",message:"入力内容に問題があります。確認して再度お試しください。",invalid_fields:invalid},400);
  if (env.CONTACT_TEST_ONLY === "1" && data["your-mail"].toLowerCase() !== env.CONTACT_TEST_EMAIL.toLowerCase()) {
    return json({status:"validation_failed",message:"検証環境では指定のテスト用メールアドレスのみ利用できます。",invalid_fields:[{field:"your-mail",message:"指定のテスト用メールアドレスを入力してください。"}]},400);
  }
  if (typeof input.id !== "string" || !UUID.test(input.id) || typeof input.token !== "string" || input.token.length < 1 || input.token.length > 2048) return error(400);
  const id=input.id.toLowerCase(), payload=JSON.stringify(data), hash=await digest(payload);
  const db=env.CONTACT_DB;
  try {
    // A high-entropy client receipt plus an identical payload is required to query an existing receipt.
    // Return no personal information; no duplicate mail is triggered by a retry.
    const old=await db.prepare("SELECT payload_hash, admin_state, reply_state FROM contact_receipts WHERE id=?").bind(id).first();
    if (old) return old.payload_hash===hash ? receipt(old,id) : error(409);
    if (!await verify(input,env,fetcher)) return json({status:"spam",message:"認証に失敗しました。もう一度お試しください。"},400);
    // Bound daily email consumption and atomically reserve a receipt before any external mail.
    const limit=Number(env.CONTACT_DAILY_LIMIT || 10);
    if (!Number.isInteger(limit) || limit<1 || limit>50) return error();
    // Only the dedicated, authenticated mail QA entry may relax the per-address
    // limit. Candidate and production retain the existing limit of two.
    const qaLimit = env.CONTACT_MAIL_QA === "1" && env.CONTACT_TEST_ONLY === "1" &&
      env.CONTACT_HOSTNAME === "uchiwa-production-mail-qa.uchiwa-design.workers.dev" &&
      env.CONTACT_TEST_EMAIL === "uchiwa.cs@gmail.com" &&
      limit === 10;
    const emailLimit = qaLimit ? 10 : 2;
    const day=new Date().toISOString().slice(0,10);
    const emailHash=await digest(data["your-mail"].toLowerCase());
    const inserted=await db.prepare("INSERT OR IGNORE INTO contact_receipts (id,payload_hash,payload,created_at,day,email_hash,admin_state,reply_state) SELECT ?,?,?,?,?,?,'pending','pending' WHERE (SELECT COUNT(*) FROM contact_receipts WHERE day=?) < ? AND (SELECT COUNT(*) FROM contact_receipts WHERE day=? AND email_hash=?) < ?").bind(id,hash,payload,new Date().toISOString(),day,emailHash,day,limit,day,emailHash,emailLimit).run();
    if (inserted.meta.changes !== 1) {
      const existing=await db.prepare("SELECT payload_hash, admin_state, reply_state FROM contact_receipts WHERE id=?").bind(id).first();
      return existing ? (existing.payload_hash===hash?receipt(existing,id):error(409)) : json({status:"mail_failed",message:"受付上限に達しました。時間をおいて再度お試しください。"},429);
    }
    const mails=buildMails(data,env,id);
    for (const [i,kind] of ["admin","reply"].entries()) {
      // Never automatically retry an ambiguous external send. A crash leaves 'sending' for operator review.
      const claim=await db.prepare("UPDATE contact_receipts SET "+kind+"_state='sending' WHERE id=? AND "+kind+"_state='pending'").bind(id).run();
      if (claim.meta.changes !== 1) continue;
      const [state,provider,diagnostic]=await deliver(mails[i],env,fetcher);
      await db.prepare("UPDATE contact_receipts SET "+kind+"_state=?, "+kind+"_provider=? WHERE id=? AND "+kind+"_state='sending'").bind(state,provider,id).run();
      if (env.CONTACT_DIAGNOSTICS_ENABLED === "1") {
        try {
          await db.prepare("INSERT OR IGNORE INTO contact_delivery_diagnostics (receipt_id,kind,recorded_at,phase,http_status,error_code,request_id,field_name) VALUES (?,?,?,?,?,?,?,?)").bind(id,kind,new Date().toISOString(),diagnostic.phase,diagnostic.httpStatus,diagnostic.errorCode,diagnostic.requestId,diagnostic.field).run();
        } catch {
          // Diagnostics must not turn an accepted receipt into a retryable error.
          // Never log raw database or provider errors.
          console.warn("Contact diagnostic persistence unavailable");
        }
      }
    }
    const row=await db.prepare("SELECT payload_hash, admin_state, reply_state FROM contact_receipts WHERE id=?").bind(id).first();
    return receipt(row,id);
  } catch {
    // No personal data or provider error bodies in public responses/logs.
    return error();
  }
}
