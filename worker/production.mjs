import { createSite } from "./site.mjs";
import { monitorContacts } from "./contact-monitor.mjs";
import { retainContacts } from "./contact-retention.mjs";
import manifest from "../.astro/cms-downloads-production.json" with { type: "json" };
// Only the separately built production assets may be used with this entry.
export default {
  ...createSite(manifest),
  async scheduled(_controller, env) {
    // Keep monitoring independent even if retention fails (and vice versa).
    const results = await Promise.allSettled([monitorContacts(env), retainContacts(env)]);
    if (results.some(result => result.status === "rejected")) {
      throw new Error("Contact scheduled maintenance failed");
    }
  }
};
