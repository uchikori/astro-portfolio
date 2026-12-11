import assert from "node:assert/strict";
import { test } from "node:test";
import { createSite } from "../worker/site.mjs";
const site = createSite({});
const env = { ASSETS: { fetch: async r => new Response(new URL(r.url).pathname) } };
const call = path => site.fetch(new Request("https://test.invalid" + path),env);
test("old article URL permanently redirects to its canonical replacement", async () => {
  for (const path of ["/web-tips/1970/", "/web-tips/1970?ref=old"]) {
    const r=await call(path);
    assert.equal(r.status,308);
    const url=new URL(r.headers.get("Location"));
    assert.equal(url.pathname,"/web-tips/1582/");
    assert.equal(url.search,new URL("https://test.invalid"+path).search);
  }
});
test("public preview routes never touch assets or CMS",async()=>{
  for (const path of ["/preview","/preview/?id=123","/api/preview-data","/api/preview-data/?id=123"]) {
    const r=await call(path);
    assert.equal(r.status,404);
    assert.equal(r.headers.get("Cache-Control"),"no-store");
  }
});
test("disabled contact and fallback asset dispatch",async()=>{
  assert.equal((await call("/api/contact/config")).status,503);
  assert.equal(await (await call("/web-tips/1582/")).text(),"/web-tips/1582/");
});
