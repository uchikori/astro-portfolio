import candidate, { authorized } from "./candidate.mjs";

// Temporary browser QA only; never attach this entry to the production hostname.
export const HOST = "uchiwa-production-mail-qa.uchiwa-design.workers.dev";
export const RECIPIENT = "uchiwa.cs@gmail.com";
export function qaAllowed(request, env, now = Date.now()) {
  const until = Date.parse(env.MAIL_QA_EXPIRES || "");
  return new URL(request.url).hostname === HOST &&
    Number.isFinite(until) && until > now && until - now <= 24 * 60 * 60 * 1000 &&
    env.CONTACT_HOSTNAME === HOST &&
    env.CONTACT_FROM === "info@uchiwa-design.net" &&
    env.CONTACT_TO === "info@uchiwa-design.net" &&
    env.CONTACT_REPLY_TO === "info@uchiwa-design.net" &&
    env.CONTACT_TEST_EMAIL === RECIPIENT &&
    env.CONTACT_DAILY_LIMIT === "1";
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
    return candidate.fetch(request, {...env, CONTACT_TEST_ONLY:"1", CONTACT_MONITOR_ENABLED:"0", CONTACT_DIAGNOSTICS_ENABLED:"1"});
  }
};
