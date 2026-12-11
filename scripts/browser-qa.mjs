// Read-only comparison of published pages and local Worker candidate.
import { toolingUrl, privateRoot, opsDir } from "./ops-paths.mjs";
const { chromium } = await import(toolingUrl("qa-tooling", "node_modules/playwright/index.mjs"));
import { mkdir, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
const output=resolve(privateRoot, "local-cms-browser-qa");
await mkdir(output,{recursive:true});
const origin="http://127.0.0.1:8790";
const live="https://www.uchiwa-design.net";
const routes=["/","/works/","/works/1137/","/web-tips/","/web-tips/1129/","/contact/"];
const browser=await chromium.launch({executablePath:"C:/Program Files/Google/Chrome/Application/chrome.exe",headless:true,args:["--disable-dev-shm-usage","--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"]});
const reports=[];
try {
 for (const [size,viewport] of [["desktop",{width:1440,height:900}],["mobile",{width:390,height:844}]]) {
  for (const [label,base] of [["local",origin],["production",live]]) {
   const ctx=await browser.newContext({viewport,deviceScaleFactor:1,isMobile:size==="mobile",hasTouch:size==="mobile",reducedMotion:"reduce",ignoreHTTPSErrors:false});
   // Avoid recording synthetic visits in production analytics; no form submission.
   await ctx.route("**/*",route=>{
    const u=new URL(route.request().url());
    if(/(^|\.)google-analytics\.com$|(^|\.)googletagmanager\.com$|(^|\.)analytics\.google\.com$|(^|\.)vercel-insights\.com$/.test(u.hostname)||u.pathname.startsWith("/_vercel/insights")) return route.abort();
    return route.continue();
   });
   const page=await ctx.newPage();
   let errors=[],bad=[];
   page.on("pageerror",e=>errors.push(e.message.slice(0,200)));
   page.on("response",r=>{if(r.status()>=400&&new URL(r.url()).origin===base)bad.push({path:new URL(r.url()).pathname,status:r.status()})});
   for(const path of routes) {
    errors=[];bad=[];
    const name=(path.replaceAll("/","_").replace(/^_|_$/g,"")||"home");
    try {
      const response=await page.goto(base+path,{waitUntil:"domcontentloaded",timeout:25000});
      await page.waitForTimeout(2200);
      await page.evaluate(()=>document.fonts.ready).catch(()=>{});
      const dom=await page.evaluate(()=>{
        const main=document.querySelector("main")||document.body;
        return {title:document.title,h1:[...document.querySelectorAll("h1")].map(x=>x.textContent.trim()),mainText:main.innerText.replace(/\s+/g," ").trim().slice(0,30000),images:document.images.length,loadedImages:[...document.images].filter(x=>x.complete&&x.naturalWidth>0).length,overflow:document.documentElement.scrollWidth>innerWidth+2,fields:[...document.querySelectorAll("#contact-form input:not([type=hidden]),#contact-form select,#contact-form textarea")].map(x=>({name:x.name,required:x.required})),canonical:document.querySelector('link[rel=canonical]')?.href};
      });
      await page.screenshot({path:resolve(output,size+"-"+label+"-"+name+".png"),animations:"disabled",timeout:15000});
      reports.push({size,label,path,status:response?.status(),...dom,errors:[...errors],bad:[...bad]});
    } catch(e){reports.push({size,label,path,error:String(e).slice(0,300)});}
    await writeFile(resolve(output,"report.json"),JSON.stringify(reports,null,2));
    console.log(size,label,path,reports.at(-1).status??reports.at(-1).error);
   }
   await ctx.close();
  }
 }
}finally{await browser.close();}
const summary=[];
for(const a of reports.filter(x=>x.label==="local")){
 const b=reports.find(x=>x.label==="production"&&x.path===a.path&&x.size===a.size);
 summary.push({size:a.size,path:a.path,status:a.status,production:b?.status,titleMatch:a.title===b?.title,h1Match:JSON.stringify(a.h1)===JSON.stringify(b?.h1),mainTextMatch:a.mainText===b?.mainText,fieldsMatch:JSON.stringify(a.fields)===JSON.stringify(b?.fields),localErrors:a.errors,localBad:a.bad,overflow:a.overflow});
}
await writeFile(resolve(output,"summary.json"),JSON.stringify(summary,null,2));
console.log(JSON.stringify(summary));
