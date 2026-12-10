// Test the generated manifest against the actual static parts and original SHA-256.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { createReadStream } from "node:fs";
import { readFile, stat } from "node:fs/promises";
import { resolve } from "node:path";
import { Readable } from "node:stream";
import { serveDownload } from "../worker/downloads.mjs";

const production = process.argv.includes("--production");
const manifest = JSON.parse(await readFile(production ? ".astro/cms-downloads-production.json" : ".astro/cms-downloads.json", "utf8"));
assert.ok(Object.keys(manifest).length, "Missing download fixture");
const root = resolve(production ? "dist-production" : "dist");
const assets = {
  async fetch(request) {
    const pathname = new URL(request.url).pathname;
    assert.match(pathname, /^\/_cms-parts\/[a-f0-9]{64}\.bin$/);
    const path = resolve(root, "." + pathname);
    try {
      await stat(path);
      return new Response(Readable.toWeb(createReadStream(path)));
    } catch {
      return new Response("Not found", { status: 404 });
    }
  },
};
for (const [path, entry] of Object.entries(manifest)) {
  const url = "https://example.invalid" + path;
  const response = await serveDownload(new Request(url), assets, manifest);
  assert.equal(response.status, 200);
  const hash = createHash("sha256");
  let size = 0;
  for await (const chunk of response.body) { hash.update(chunk); size += chunk.byteLength; }
  assert.equal(size, entry.bytes);
  assert.equal(hash.digest("hex"), entry.sha256);
  assert.equal(response.headers.get("Content-Length"), String(entry.bytes));
  assert.match(response.headers.get("Content-Disposition"), /filename\*=UTF-8''/);
  const head = await serveDownload(new Request(url, { method: "HEAD" }), assets, manifest);
  assert.equal(head.status, 200);
  assert.equal(head.body, null);
  assert.equal(head.headers.get("Content-Length"), String(entry.bytes));
  const boundary = entry.parts[0].bytes;
  const start = boundary - 32, end = boundary + 31;
  const expected = Buffer.concat([await readFile(resolve(root, "." + entry.parts[0].url)), await readFile(resolve(root, "." + entry.parts[1].url))]).subarray(start, end + 1);
  const partial = await serveDownload(new Request(url, { headers: { Range: "bytes=" + start + "-" + end } }), assets, manifest);
  assert.equal(partial.status, 206);
  assert.equal(partial.headers.get("Content-Range"), "bytes " + start + "-" + end + "/" + entry.bytes);
  assert.deepEqual(Buffer.from(await partial.arrayBuffer()), expected);
  assert.equal((await serveDownload(new Request(url, { headers: { Range: "bytes=" + entry.bytes + "-" } }), assets, manifest)).status, 416);
  assert.equal((await serveDownload(new Request(url, { method: "POST" }), assets, manifest)).status, 405);
  console.log("ZIP full SHA-256, byte count, HEAD, cross-part range, invalid range and method: PASS", entry.bytes, entry.sha256);
}
assert.equal(await serveDownload(new Request("https://example.invalid/unknown.zip"), assets, manifest), null);
