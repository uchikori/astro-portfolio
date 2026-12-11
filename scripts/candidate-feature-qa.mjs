// Read-only candidate browser QA. Never submit a contact form or send analytics.
import { toolingUrl, privateRoot, opsDir } from "./ops-paths.mjs";
const { chromium } = await import(toolingUrl("qa-tooling", "node_modules/playwright/index.mjs"));
import { readFile, writeFile } from "node:fs/promises";
import assert from "node:assert/strict";
import { join } from "node:path";
const BASE = "https://uchiwa-contact-candidate.uchiwa-design.workers.dev";
const auth = JSON.parse(await readFile(join(opsDir, "candidate-auth.json"),"utf8"));
const html = await readFile("dist/web-tips/search/index.html","utf8");
const marker = "const searchData = ";
const start = html.indexOf(marker);
assert(start >= 0, "search index missing");
const rest = html.slice(start + marker.length);
let quoted=false, escaped=false, depth=0, end=-1;
for(let i=0;i<rest.length;i++){
  const ch=rest[i];
  if(quoted){if(escaped)escaped=false;else if(ch==="\\")escaped=true;else if(ch==='"')quoted=false;continue;}
  if(ch==='"')quoted=true;
  else if(ch==="[")depth++;
  else if(ch==="]" && --depth===0){end=i+1;break;}
}
assert(end>0,"search JSON missing");
const index=JSON.parse(rest.slice(0,end));
assert(index.length>0 && index.every(x=>typeof x.content==="string"));
assert(index.some(x=>x.content.length>0),"body index empty");
const testTerms=["wordpress","画像","デザイン","javascript","css","パフォーマンス","サイト","設定","コンテンツ","プラグイン"];
const bodyTerm=testTerms.find(k=>index.some(x=>x.content.includes(k)&&!x.title.includes(k)&&!x.classes.includes(k)));
assert(bodyTerm,"no body-only search fixture");
const cases=[bodyTerm,"WordPress","画像","WordPress　画像","zz_no_match_uchiwa_qa_84239",""];
const browser=await chromium.launch({executablePath:"C:/Program Files/Google/Chrome/Application/chrome.exe",headless:true,args:["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"]});
const report={indexed:index.length,withContent:index.filter(x=>x.content.length>0).length,bodyTerm,cases:[],blockedTracking:[],blockedCMS:[],rankingCount:0};
try{
 const ctx=await browser.newContext({httpCredentials:{username:auth.username,password:auth.password,origin:BASE},viewport:{width:1440,height:900},reducedMotion:"reduce"});
 await ctx.route("**/*",route=>{
   const u=new URL(route.request().url());
   if(/(^|\.)(google-analytics\.com|googletagmanager\.com|analytics\.google\.com|googlesyndication\.com|doubleclick\.net|vercel-insights\.com)$/.test(u.hostname)||u.pathname.startsWith("/_vercel/insights")){
     report.blockedTracking.push(u.hostname);return route.abort();
   }
   if(u.hostname==="shin-pf.local"||u.hostname==="shin-pf.uchiwa-design.net"){report.blockedCMS.push(u.hostname);return route.abort();}
   return route.continue();
 });
 const page=await ctx.newPage();
 for(const term of cases){
   const r=await page.goto(BASE+"/web-tips/search/?q="+encodeURIComponent(term),{waitUntil:"domcontentloaded",timeout:35000});
   assert.equal(r.status(),200);
   await page.waitForFunction(()=>document.getElementById("search-results-wrapper")?.style.opacity==="1",{},{timeout:15000});
   const terms=term.toLowerCase().trim().split(/[\s\u3000]+/).filter(Boolean);
   const expected=index.map((x,i)=>terms.some(k=>x.title.includes(k)||x.content.includes(k)||x.classes.includes(k))?i:-1).filter(i=>i>=0);
   const actual=await page.evaluate(()=>[...document.querySelectorAll("#search-results-wrapper .bl_blogGrid_item")].map((x,i)=>x.style.display==="none"?-1:i).filter(i=>i>=0));
   assert.deepEqual(actual,expected,"search result mismatch");
   const message=(await page.locator("#search-result-message").textContent())||"";
   assert(term?message.includes(expected.length+"件"):message.includes("入力されていません"), "Search message mismatch for "+JSON.stringify(term)+": "+JSON.stringify(message));
   report.cases.push({term,count:actual.length});
   assert.equal(await page.locator('meta[name="uchiwa-environment"][content="candidate"]').count(),1);
 }
 const r=await page.goto(BASE+"/web-tips/",{waitUntil:"domcontentloaded",timeout:35000});
 assert.equal(r.status(),200);
 const ranking=await page.locator(".bl_blogSidebar_rankingLink").evaluateAll(xs=>xs.map(x=>x.getAttribute("href")));
 report.rankingCount=ranking.length;
 assert.equal(ranking.length,5,"ranking must contain five articles");
 assert.equal(new Set(ranking).size,ranking.length,"duplicate ranking");
 for(const path of ranking){
   assert(/^\/web-tips\/\d+\/$/.test(path));
   assert.equal((await ctx.request.get(BASE+path)).status(),200);
 }
 assert.equal((await ctx.request.get(BASE+"/web-tips/page/2/")).status(),200);
 await ctx.close();
 assert.equal(report.blockedTracking.length,0,"candidate attempted tracking");
 assert.equal(report.blockedCMS.length,0,"candidate attempted CMS access");
 await writeFile(join(opsDir, "candidate-feature-qa.json"),JSON.stringify(report,null,2),"utf8");
 console.log(JSON.stringify(report));
}finally{await browser.close();}
