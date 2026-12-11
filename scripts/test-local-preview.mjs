import test from "node:test";
import assert from "node:assert/strict";
import { readLocalPreview, privateHeaders } from "../src/lib/local-preview.mjs";
const url=new URL("http://127.0.0.1:8000/preview/?id=123&ticket="+"a".repeat(64));
test("fixed local endpoint and valid ticket",async()=>{
  const r=await readLocalPreview(url,async(address,opts)=>{
    assert.equal(address,"http://shin-pf.local/wp-admin/admin-ajax.php");
    assert.equal(opts.method,"POST"); assert.equal(opts.redirect,"error");
    assert.equal(opts.body.get("ticket"),"a".repeat(64));
    return Response.json({success:true,data:{id:123,title:"Draft",content:"Body"}});
  });
  assert.equal(r.status,200);
  assert.match(privateHeaders["Cache-Control"],/no-store/);
});
test("reject hostile host, wrong port and invalid IDs/tickets without a request",async()=>{
  for(const x of ["https://www.uchiwa-design.net/preview/?id=123&ticket="+"a".repeat(64),"http://127.0.0.1:4321/preview/?id=123&ticket="+"a".repeat(64),"http://127.0.0.1:8000/preview/?id=bad&ticket="+"a".repeat(64),"http://127.0.0.1:8000/preview/?id=123"]){
    const r=await readLocalPreview(new URL(x),()=>{throw new Error("must not fetch")});
    assert.ok([400,403].includes(r.status));
  }
});
test("expired ticket and backend failures never reveal data",async()=>{
  for(const [status,fetcher] of [[404,()=>new Response("",{status:404})],[503,()=>{throw new Error("secret")}],[503,()=>Response.json({success:true,data:{id:456,title:"wrong",content:"other"}})]]){
    assert.deepEqual(await readLocalPreview(url,fetcher),{status});
  }
});
