// Serve only the explicitly generated download manifest. No origin or R2 required.
function normalizePath(path) {
  try {
    return path.split("/").map(segment => encodeURIComponent(decodeURIComponent(segment))
      .replace(/[!'()*]/g, ch => "%" + ch.charCodeAt(0).toString(16).toUpperCase())).join("/");
  } catch {
    return null;
  }
}

function parseRange(header, length) {
  if (!header) return { start: 0, end: length - 1, partial: false };
  const m = /^bytes=(\d*)-(\d*)$/.exec(header.trim());
  if (!m || (!m[1] && !m[2])) return null;
  const start = m[1] ? Number(m[1]) : Math.max(0, length - Number(m[2]));
  const end = m[1] && m[2] ? Math.min(length - 1, Number(m[2])) : length - 1;
  if (!Number.isSafeInteger(start) || !Number.isSafeInteger(end) || start < 0 || end < start || start >= length) return null;
  return { start, end, partial: true };
}

export async function serveDownload(request, assets, manifest) {
  const path = normalizePath(new URL(request.url).pathname);
  if (!path || !Object.hasOwn(manifest, path)) return null;
  const entry = manifest[path];
  if (!["GET", "HEAD"].includes(request.method)) {
    return new Response("Method not allowed", { status: 405, headers: { Allow: "GET, HEAD" } });
  }
  const etag = '"' + entry.sha256 + '"';
  const rangeHeader = request.headers.get("Range");
  const ifRange = request.headers.get("If-Range");
  const range = parseRange(ifRange && ifRange !== etag ? null : rangeHeader, entry.bytes);
  if (!range) {
    return new Response(null, { status: 416, headers: { "Content-Range": "bytes */" + entry.bytes } });
  }
  const headers = new Headers({
    "Content-Type": "application/zip",
    "Content-Disposition": "attachment; filename=\"download.zip\"; filename*=UTF-8''" + encodeURIComponent(entry.name).replace(/[!'()*]/g, ch => "%" + ch.charCodeAt(0).toString(16).toUpperCase()),
    "Accept-Ranges": "bytes",
    "Content-Length": String(range.end - range.start + 1),
    "Cache-Control": "public, max-age=300",
    "X-Content-Type-Options": "nosniff",
    ETag: etag,
  });
  if (range.partial) headers.set("Content-Range", "bytes " + range.start + "-" + range.end + "/" + entry.bytes);
  if (request.method === "HEAD") return new Response(null, { status: range.partial ? 206 : 200, headers });

  // Fetch only overlapping chunks, in order; stream without buffering the whole ZIP.
  let position = 0;
  const segments = entry.parts.flatMap(part => {
    const start = position;
    position += part.bytes;
    return start <= range.end && position > range.start
      ? [{ ...part, start, from: Math.max(0, range.start - start), to: Math.min(part.bytes, range.end + 1 - start) }]
      : [];
  });
  if (position !== entry.bytes) return new Response("Invalid download manifest", { status: 500 });
  let index = 0, reader = null, offset = 0;
  const body = new ReadableStream({
    async pull(controller) {
      try {
        while (index < segments.length) {
          const segment = segments[index];
          if (!reader) {
            const response = await assets.fetch(new Request(new URL(segment.url, request.url)));
            if (response.status !== 200 || !response.body) throw new Error("Missing download part");
            reader = response.body.getReader();
            offset = 0;
          }
          const { done, value } = await reader.read();
          if (done) {
            if (offset !== segment.bytes) throw new Error("Truncated download part");
            reader.releaseLock();
            reader = null;
            index++;
            continue;
          }
          const start = Math.max(segment.from, offset);
          const end = Math.min(segment.to, offset + value.byteLength);
          const previous = offset;
          offset += value.byteLength;
          if (offset > segment.bytes) throw new Error("Invalid part size");
          if (end > start) controller.enqueue(value.subarray(start - previous, end - previous));
          if (offset >= segment.to && segment.to < segment.bytes) {
            await reader.cancel();
            reader.releaseLock();
            reader = null;
            index++;
          }
          if (end > start) return;
        }
        controller.close();
      } catch (error) {
        if (reader) {
          try { await reader.cancel(); } catch {}
          reader.releaseLock();
          reader = null;
        }
        controller.error(error);
      }
    },
    async cancel(reason) {
      if (reader) {
        await reader.cancel(reason);
        reader.releaseLock();
        reader = null;
      }
    },
  });
  return new Response(body, { status: range.partial ? 206 : 200, headers });
}
