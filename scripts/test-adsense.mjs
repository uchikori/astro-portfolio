import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";

const adUrl = "https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-3842486595943279";

function fixture({ hostname = "www.uchiwa-design.net", enabled = true, widths = [300, 600], existing = [] } = {}) {
  const scripts = [];
  const requests = [];
  const slots = widths.map((width, i) => ({
    width,
    hasAttribute: () => existing.includes(i),
    getBoundingClientRect() { return { width: this.width }; },
  }));
  let observer;
  globalThis.ResizeObserver = class {
    constructor(callback) { this.callback = callback; observer = this; }
    observe(slot) { this.slot = slot; }
    disconnect() { this.slot = undefined; }
  };
  globalThis.window = { location: { hostname }, adsbygoogle: requests };
  globalThis.document = {
    querySelector: () => enabled ? { content: adUrl } : null,
    querySelectorAll: () => slots,
    createElement: () => ({
      events: {},
      addEventListener(name, callback) { this.events[name] = callback; },
    }),
    head: { append(script) { scripts.push(script); } },
  };
  return { scripts, requests, slots, getObserver: () => observer };
}

test("AdSense only starts after bootstrap invokes it, then initializes once after script load", async () => {
  const f = fixture({ widths: [300, 600, 250], existing: [1] });
  const { initAdsense } = await import("../src/scripts/component/adsense.js?once");
  assert.equal(f.scripts.length, 0);
  initAdsense();
  initAdsense();
  assert.equal(f.scripts.length, 1);
  assert.equal(f.scripts[0].src, adUrl);
  assert.equal(f.scripts[0].async, true);
  assert.equal(f.scripts[0].crossOrigin, "anonymous");
  assert.equal(f.requests.length, 0);
  f.scripts[0].events.load();
  assert.deepEqual(f.requests, [{}, {}]);
});

test("zero-width slot waits for a measurable width and keeps document order", async () => {
  const f = fixture({ widths: [300, 0, 600] });
  const { initAdsense } = await import("../src/scripts/component/adsense.js?width");
  initAdsense();
  f.scripts[0].events.load();
  assert.equal(f.requests.length, 1);
  assert.equal(f.getObserver().slot, f.slots[1]);
  f.slots[1].width = 250;
  f.getObserver().callback();
  assert.equal(f.requests.length, 3);
  assert.equal(f.getObserver().slot, undefined);
});

test("candidate, localhost and failed script do not request ads", async () => {
  const f = fixture({ enabled: false });
  const { initAdsense } = await import("../src/scripts/component/adsense.js?guard");
  initAdsense();
  assert.equal(f.scripts.length, 0);
  const local = fixture({ hostname: "localhost" });
  initAdsense();
  assert.equal(local.scripts.length, 0);
  const live = fixture();
  initAdsense();
  live.scripts[0].events.error();
  assert.equal(live.requests.length, 0);
});

test("publisher matches ads.txt and bootstrap calls initializer after the loader", async () => {
  const base = await readFile(new URL("../src/layout/Base.astro", import.meta.url), "utf8");
  const bootstrap = await readFile(new URL("../src/scripts/bootstrap.js", import.meta.url), "utf8");
  const adsTxt = await readFile(new URL("../public/ads.txt", import.meta.url), "utf8");
  assert.ok(base.includes(adUrl));
  assert.equal(adsTxt.trim(), "google.com, pub-3842486595943279, DIRECT, f08c47fec0942fa0");
  assert.match(bootstrap, /await loader\.letsBegin\(\);[\s\S]*?initAdsense\(\);/);
  for (const file of ["BlogAdsence", "BlogAdsenceDisplay", "BlogAdsenceSidebar"]) {
    const markup = await readFile(new URL(`../src/components/blog/${file}.astro`, import.meta.url), "utf8");
    assert.doesNotMatch(markup, /\.push\(/);
    assert.match(markup, /data-ad-client="ca-pub-3842486595943279"/);
  }
});
