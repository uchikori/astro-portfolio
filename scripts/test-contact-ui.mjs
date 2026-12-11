// Test the actual built contact page, with all HTTP traffic intercepted.
// No external network, real Turnstile, D1 or SMTP calls.
import { toolingUrl, privateRoot, opsDir } from "./ops-paths.mjs";
const { chromium } = await import(toolingUrl("qa-tooling", "node_modules/playwright/index.mjs"));
import { readFile } from "node:fs/promises";
import { resolve, extname, sep } from "node:path";
import assert from "node:assert/strict";
const production=process.argv.includes("--production");
const root=resolve(production?"dist-production":"dist");
const origin="https://contact-ui.example.invalid";
let html=await readFile(resolve(root,"contact/index.html"),"utf8");
assert(html.includes('name="uchiwa-environment" content="'+(production?"production":"candidate")+'"'),"correct build required");
assert(html.includes("completed = true") || html.includes("completed=true"),"rebuilt contact script required");
// Optional source-level regression using compiled markup/styles but the latest
// inline script. A release must pass again without this flag.
if(process.argv.includes("--source-script")){
  assert(!production,"production release must use compiled script");
  const source=await readFile("src/pages/contact.astro","utf8");
  const script=source.match(/<script define:vars=\{\{ cf7Endpoint, workerContact \}\}>([\s\S]*?)<\/script>/)?.[1];
  assert(script,"source contact script missing");
  let replaced=0;
  html=html.replace(/<script\b[^>]*>[\s\S]*?<\/script>/g,tag=>{
    if(!tag.includes("let receiptPayload"))return tag;
    replaced++;
    return "<script>{const cf7Endpoint='/api/contact';const workerContact=true;"+script+"}</script>";
  });
  assert.equal(replaced,1);
}else{
  assert(html.includes("!completed && !result.textContent"),"fresh build with current error guard required");
}
const browser=await chromium.launch({executablePath:"C:/Program Files/Google/Chrome/Application/chrome.exe",headless:true});
const cases=[
  {status:200,data:{status:"mail_sent",message:"ありがとうございます。メッセージは送信されました。"},accepted:true},
  {status:202,data:{status:"accepted",message:"お問い合わせを受け付けました。メール配送の確認中です。再送せず、担当者からの連絡をお待ちください。"},accepted:true},
  {status:429,data:{status:"mail_failed",message:"受付上限に達しました。時間をおいて再度お試しください。"},accepted:false}
];
try {
  for(const item of cases) {
    const ctx=await browser.newContext({serviceWorkers:"block"});
    let attempts=0,resets=0;
    await ctx.exposeBinding("testReset",()=>{resets++});
    await ctx.addInitScript(()=>{
      window.turnstile={
        render(_el,options){window.testTurnstileError=options["error-callback"];options.callback("mock-token");return 1;},
        reset(){window.testReset();window.testTurnstileError?.();}
      };
    });
    await ctx.route("**/*",async route=>{
      const u=new URL(route.request().url());
      if(u.origin!==origin)return route.abort();
      if(u.pathname==="/contact/")return route.fulfill({contentType:"text/html",body:html});
      if(u.pathname==="/api/contact/config")return route.fulfill({json:{sitekey:"mock-site-key"}});
      if(u.pathname==="/api/contact" && route.request().method()==="POST"){
        attempts++;
        return route.fulfill({status:item.status,json:item.data});
      }
      // Only real compiled styles are needed for display/hidden assertions;
      // suppress unrelated WebGL, analytics and network activity.
      if(u.pathname.endsWith(".css")){
        const file=resolve(root,"."+decodeURIComponent(u.pathname));
        if(file.startsWith(root+sep)&&extname(file)===".css"){
          try { return await route.fulfill({contentType:"text/css",body:await readFile(file)}); }
          catch { return route.abort(); }
        }
      }
      return route.abort();
    });
    const page=await ctx.newPage();
    await page.goto(origin+"/contact/",{waitUntil:"load"});
    const form=page.locator("#contact-form"), success=page.locator("#submit-success"), result=page.locator("#submit-result");
    assert.equal(await form.evaluate(e=>getComputedStyle(e).display==="none"),false);
    assert.equal(await success.evaluate(e=>getComputedStyle(e).display), "none");
    await page.evaluate(()=>{
      const fields={"your-name":"テスト太郎","your-kana":"テストタロウ","your-mail":"test@example.invalid","your-message":"テスト"};
      for(const [id,value] of Object.entries(fields)){
        const e=document.getElementById(id);e.value=value;e.dispatchEvent(new Event("input",{bubbles:true}));
      }
      const select=document.getElementById("your-menu");select.value=[...select.options].find(x=>x.value).value;
      select.dispatchEvent(new Event("change",{bubbles:true}));
      const check=document.getElementById("your-accept");check.checked=true;check.dispatchEvent(new Event("change",{bubbles:true}));
    });
    await page.waitForFunction(()=>!document.getElementById("submit-button").disabled);
    await page.evaluate(()=>document.getElementById("contact-form").requestSubmit());
    await page.waitForFunction(accepted=>accepted ? !document.getElementById("submit-success").hidden : !!document.getElementById("submit-result").textContent,item.accepted);
    if(item.accepted){
      assert.equal(await form.evaluate(e=>getComputedStyle(e).display),"none");
      assert.notEqual(await success.evaluate(e=>getComputedStyle(e).display),"none");
      assert.equal(await result.textContent(),"");
      if(item.status===202)assert.equal((await success.locator(".bl_contactForm_success_text").textContent()).trim(),item.data.message);
      await page.evaluate(()=>{window.testTurnstileError?.();document.getElementById("contact-form").dispatchEvent(new Event("submit",{bubbles:true,cancelable:true}));});
      assert.equal(await result.textContent(),"");
      assert.equal(await page.locator("#submit-button").isDisabled(),true);
      assert.equal(resets,0);
    }else{
      assert.equal(await success.evaluate(e=>getComputedStyle(e).display),"none");
      assert.notEqual(await form.evaluate(e=>getComputedStyle(e).display),"none");
      assert.equal((await result.textContent()).trim(),item.data.message);
    }
    assert.equal(attempts,1,"no repeat API request after success");
    await ctx.close();
    console.log("Mock browser contact status "+item.status+" PASS");
  }
}finally{await browser.close();}
