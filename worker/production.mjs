import { createSite } from "./site.mjs";
import { monitorContacts } from "./contact-monitor.mjs";
import manifest from "../.astro/cms-downloads-production.json" with { type: "json" };
// Only the separately built production assets may be used with this entry.
export default {
  ...createSite(manifest),
  async scheduled(_controller, env) {
    await monitorContacts(env);
  }
};
