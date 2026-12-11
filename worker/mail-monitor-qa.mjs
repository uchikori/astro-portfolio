// Temporary isolated, authenticated one-shot alert test. Never a production entry.
import { authorized } from "./candidate.mjs";
import { qaAllowed } from "./mail-qa.mjs";
import { monitorContacts } from "./contact-monitor.mjs";

const reply=(body,status)=>Response.json(body,{status,headers:{
  "Cache-Control":"private, no-store","X-Robots-Tag":"noindex, nofollow, noarchive"
}});
export const PROBE="monitor-qa-v2";
export default {
  async fetch(request,env){
    if(!await authorized(request,env))return reply({status:"unauthorized"},401);
    const url=new URL(request.url);
    if(!qaAllowed(request,env) || env.CONTACT_ENABLED!=="0" ||
      env.CONTACT_MONITOR_ENABLED!=="0" || env.MONITOR_QA_ONCE!=="1")
      return reply({status:"unavailable"},503);
    if(url.pathname!=="/api/monitor-qa" ||
      !["GET","POST"].includes(request.method))
      return reply({status:"unavailable"},404);
    if(request.method==="POST"){
      if(request.headers.get("Origin")!==url.origin ||
        request.headers.get("Content-Type")!=="application/json")
        return reply({status:"unavailable"},404);
      let body;
      try{body=await request.json()}catch{return reply({status:"invalid_request"},400)}
      if(body?.probe!==PROBE)return reply({status:"invalid_request"},400);
    }
    try {
      const state=await env.CONTACT_DB.prepare("SELECT last_attempt_at FROM contact_monitor_state WHERE singleton=1").first();
      if(!state || state.last_attempt_at!==null)return reply({status:"already_attempted"},409);
      const counts=await env.CONTACT_DB.prepare("SELECT COUNT(*) AS total, SUM(CASE WHEN admin_state='uncertain' AND reply_state='uncertain' THEN 1 ELSE 0 END) AS uncertain, SUM(CASE WHEN admin_state='submitted' AND reply_state='submitted' THEN 1 ELSE 0 END) AS submitted, (SELECT COUNT(*) FROM contact_resolution_events) AS resolutions FROM contact_receipts").first();
      if(!counts || counts.total!==4 || counts.uncertain!==2 || counts.submitted!==2 || counts.resolutions!==0)
        return reply({status:"unexpected_qa_state"},409);
      // The old version returned 404 on this URL too. Require a unique
      // authenticated readiness response before allowing the test POST.
      if(request.method==="GET")
        return reply({status:"ready",probe:PROBE,total:counts.uncertain,
          emailBinding:typeof env.CONTACT_MONITOR_EMAIL?.send==="function"},200);
      const result=await monitorContacts({...env,CONTACT_MONITOR_ENABLED:"1"});
      return reply(result,200);
    }catch{
      // An uncertain send must be investigated, not repeated.
      return reply({status:"review_required"},502);
    }
  }
};
