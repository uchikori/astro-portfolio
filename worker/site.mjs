import { handleContact } from "./contact.mjs";
import { serveDownload } from "./downloads.mjs";

export function createSite(manifest) {
  return {
    async fetch(request, env) {
      const path = new URL(request.url).pathname;
      if (path === "/web-tips/1970/" || path === "/web-tips/1970") {
        const target = new URL(request.url);
        target.pathname = "/web-tips/1582/";
        return Response.redirect(target, 308);
      }
      if (path === "/api/contact" || path === "/api/contact/config") return handleContact(request, env);
      if (path === "/preview" || path.startsWith("/preview/") || path === "/api/preview-data" || path.startsWith("/api/preview-data/")) {
        return new Response("Not found", {status:404,headers:{"X-Robots-Tag":"noindex","Cache-Control":"no-store"}});
      }
      const download = await serveDownload(request, env.ASSETS, manifest);
      if (download) return download;
      return env.ASSETS.fetch(request);
    }
  };
}
