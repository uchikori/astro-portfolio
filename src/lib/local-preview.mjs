// Local-only WordPress preview snapshots; never use the production WP credentials.
const CMS = "http://shin-pf.local/wp-admin/admin-ajax.php";
export const privateHeaders = {
  "Cache-Control": "private, no-store",
  "X-Robots-Tag": "noindex, nofollow, noarchive",
  "Referrer-Policy": "no-referrer",
  "X-Content-Type-Options": "nosniff",
};
export function validPreviewUrl(url) {
  return url.protocol === "http:" && ["127.0.0.1", "localhost"].includes(url.hostname) && url.port === "8000";
}
export async function readLocalPreview(url, fetcher=fetch) {
  if (!validPreviewUrl(url)) return {status:403};
  const id=url.searchParams.get("id")||"", ticket=url.searchParams.get("ticket")||"";
  if (!/^[1-9]\d{0,9}$/.test(id) || !/^[a-f0-9]{64}$/.test(ticket)) return {status:400};
  try {
    const response=await fetcher(CMS,{
      method:"POST", body:new URLSearchParams({action:"uchiwa_local_preview_read",id,ticket}),
      redirect:"error",cache:"no-store",signal:AbortSignal.timeout(10000),
    });
    if (!response.ok) return {status:response.status===404?404:503};
    const result=await response.json();
    if (result.success!==true || result.data?.id!==Number(id) || typeof result.data?.content!=="string" || typeof result.data?.title!=="string") return {status:503};
    return {status:200, data:result.data};
  } catch { return {status:503}; }
}
