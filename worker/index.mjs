import { handleContact } from "./contact.mjs";
import { serveDownload } from "./downloads.mjs";
import manifest from "../.astro/cms-downloads.json" with { type: "json" };
export default {
  async fetch(request, env) {
    const path = new URL(request.url).pathname;
    if (path === "/api/contact" || path === "/api/contact/config") return handleContact(request, env);
    if (path === "/preview" || path.startsWith("/preview/") || path === "/api/preview-data" || path.startsWith("/api/preview-data/")) {
      return new Response("Not found", {status:404,headers:{"X-Robots-Tag":"noindex"}});
    }
    const download = await serveDownload(request, env.ASSETS, manifest);
    if (download) return download;
    return env.ASSETS.fetch(request);
  }
};
