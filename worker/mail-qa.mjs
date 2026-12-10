import candidate, { authorized } from "./candidate.mjs";

// Temporary browser QA only; never attach this entry to the production hostname.
export const HOST = "uchiwa-production-mail-qa.uchiwa-design.workers.dev";
export const RECIPIENT = "uchiwa.cs@gmail.com";
// Compare only against the documented format. Never expose a key, its
// prefix fragment, length, or a hash to a client, logs or D1.
export function documentedKeyFormat(value) {
  return typeof value === "string" && /^api-[\x21-\x7e]{32}$/.test(value) ? 1 : 0;
}
async function recordKeyFormat(env) {
  try {
    await env.CONTACT_DB.prepare("INSERT INTO contact_qa_key_format (singleton, documented_format, recorded_at) VALUES (1,?,?) ON CONFLICT(singleton) DO UPDATE SET documented_format=excluded.documented_format,recorded_at=excluded.recorded_at").bind(documentedKeyFormat(env.SMTP2GO_API_KEY),new Date().toISOString()).run();
  } catch {
    console.warn("QA key format check unavailable");
  }
}
export function qaAllowed(request, env, now = Date.now()) {
  const until = Date.parse(env.MAIL_QA_EXPIRES || "");
  return new URL(request.url).hostname === HOST &&
    Number.isFinite(until) && until > now && until - now <= 24 * 60 * 60 * 1000 &&
    env.CONTACT_HOSTNAME === HOST &&
    env.CONTACT_FROM === "info@uchiwa-design.net" &&
    env.CONTACT_TO === "info@uchiwa-design.net" &&
    env.CONTACT_REPLY_TO === "info@uchiwa-design.net" &&
    env.CONTACT_TEST_EMAIL === RECIPIENT &&
    env.CONTACT_DAILY_LIMIT === "10";
}
export default {
  async fetch(request, env) {
    if (!await authorized(request, env)) {
      return candidate.fetch(request, env);
    }
    if (!qaAllowed(request, env)) {
      return new Response("Mail QA unavailable or expired", {status: 503, headers: {
        "Cache-Control": "private, no-store", "X-Robots-Tag": "noindex, nofollow, noarchive"
      }});
    }
    const response = await candidate.fetch(request, {...env, CONTACT_TEST_ONLY:"1", CONTACT_MONITOR_ENABLED:"0", CONTACT_DIAGNOSTICS_ENABLED:"1", CONTACT_MAIL_QA:"1"});
    if (request.method === "GET" && new URL(request.url).pathname === "/api/contact/config" && response.ok) {
      await recordKeyFormat(env);
    }
    return response;
  }
};
