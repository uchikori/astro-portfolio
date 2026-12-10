import site from "./index.mjs";
import { monitorContacts } from "./contact-monitor.mjs";

// Staging-only entry point; protect every request, including static assets.
const deny = () => new Response("Authentication required", {
  status: 401,
  headers: {"WWW-Authenticate": 'Basic realm="UCHIWA candidate", charset="UTF-8"', "Cache-Control":"private, no-store", "X-Robots-Tag":"noindex, nofollow, noarchive"}
});
export async function authorized(request, env) {
  const value = request.headers.get("Authorization") || "";
  if (!/^Basic [A-Za-z0-9+/=]{1,512}$/.test(value) || !/^[a-f0-9]{64}$/.test(env.CANDIDATE_AUTH_HASH || "")) return false;
  const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(value)));
  let mismatch = 0;
  for (let i = 0; i < hash.length; i++) mismatch |= hash[i] ^ parseInt(env.CANDIDATE_AUTH_HASH.slice(i*2,i*2+2),16);
  return mismatch === 0;
}
export default {
  async scheduled(_controller, env) {
    await monitorContacts(env);
  },
  async fetch(request, env) {
    if (!await authorized(request, env)) return deny();
    // Even if enabled for testing, this entry point must never send to arbitrary visitors.
    const response = await site.fetch(request, {...env, CONTACT_TEST_ONLY:"1"});
    const headers = new Headers(response.headers);
    headers.set("X-Robots-Tag","noindex, nofollow, noarchive");
    headers.set("Cache-Control","private, no-store");
    headers.append("Vary","Authorization");
    return new Response(response.body,{status:response.status,statusText:response.statusText,headers});
  }
};
