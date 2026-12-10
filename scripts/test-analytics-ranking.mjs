import test from "node:test";
import assert from "node:assert/strict";
import {
  ARTICLE_PATH,
  RANKING_HOSTS,
  oncePerBuild,
  rankingReportRequest,
  rankPublishedPosts,
  readRankingRows,
} from "../src/lib/analytics-ranking.mjs";

const www = RANKING_HOSTS[0];
const apex = RANKING_HOSTS[1];
const row = (host, path, views) => ({
  dimensionValues: [{ value: host }, { value: path }],
  metricValues: [{ value: String(views) }],
});
const posts = [1, 2, 3, 4, 5, 6, 7].map((id) => ({ id, title: `Post ${id}` }));
const pairs = (ranking) => ranking.map(({ id, pageViews }) => [id, pageViews]);

test("aggregate exact paths across both public hosts before applying top five", () => {
  const rows = [
    row(www, "/web-tips/1", 25), row(www, "/web-tips/1/", 30),
    row(apex, "/web-tips/1/", 40), row(www, "/web-tips/2/", 80),
    row(www, "/web-tips/3/", 70), row(www, "/web-tips/4/", 60),
    row(www, "/web-tips/5/", 50), row(www, "/web-tips/6/", 20),
    row(www, "/web-tips/7/", 40),
    row(www, "/web-tips/999/", 99999),
    row("shin-pf.local", "/web-tips/2/", 99999),
    row("preview.vercel.app", "/web-tips/2/", 99999),
    row("shin-pf.uchiwa-design.net", "/web-tips/2/", 99999),
    ...["/web-tips/2foo/", "/web-tips/02/", "/web-tips/2/extra",
      "/web-tips//2/", "/web-tips/2//", "/web-tips/2?x=1",
      "/web-tips/2/\n", "/web-tips/page/2/", "/web-tips/"].map(
        (path) => row(www, path, 99999)),
    ...["bad", "-1", "1.5", "Infinity", "0", "9007199254740992"].map(
      (views) => row(www, "/web-tips/2/", views)),
    {},
  ];
  const ranking = rankPublishedPosts(rows, posts);
  assert.deepEqual(pairs(ranking), [[1, 95], [2, 80], [3, 70], [4, 60], [5, 50]]);
  assert.equal(ranking[0].title, "Post 1");
  assert.equal(posts[0].pageViews, undefined);
});

test("deterministic ties and empty/unpublished data retain fallback contract", () => {
  assert.deepEqual(pairs(rankPublishedPosts([
    row(www, "/web-tips/3", 20), row(www.toUpperCase(), "/web-tips/2", 20),
  ], posts)), [[2, 20], [3, 20]]);
  assert.deepEqual(rankPublishedPosts([], posts), []);
  assert.deepEqual(rankPublishedPosts([row(www, "/web-tips/999/", 1)], posts), []);
  assert.deepEqual(rankPublishedPosts([row(www, "/web-tips/1/", 1)], []), []);
});

test("report filters, period and pagination include every matching row", async () => {
  const req = rankingReportRequest("123");
  assert.equal(req.property, "properties/123");
  assert.deepEqual(req.dateRanges, [{ startDate: "90daysAgo", endDate: "today" }]);
  assert.deepEqual(req.dimensions.map((d) => d.name), ["hostName", "pagePath"]);
  assert.deepEqual(req.dimensionFilter.andGroup.expressions[0].filter.inListFilter.values, RANKING_HOSTS);
  assert.equal(req.dimensionFilter.andGroup.expressions[1].filter.stringFilter.value, ARTICLE_PATH);
  assert.equal(req.metrics[0].name, "screenPageViews");
  const a = row(www, "/web-tips/1", 3);
  const b = row(www, "/web-tips/1/", 8);
  const offsets = [];
  const rows = await readRankingRows({ runReport: async (request) => {
    offsets.push(request.offset);
    return [{ rows: request.offset === 0 ? [a] : [b], rowCount: 2 }];
  } }, "123");
  assert.deepEqual(offsets, [0, 1]);
  assert.deepEqual(pairs(rankPublishedPosts(rows, posts)), [[1, 11]]);
  await assert.rejects(readRankingRows({
    runReport: async () => [{ rows: [], rowCount: 2 }],
  }, "123"), /Incomplete Analytics report/);
});

test("static build callers share one promise, including fallback results", async () => {
  for (const result of [[{ id: 1 }], []]) {
    let calls = 0;
    const cached = oncePerBuild(async () => { calls++; return result; });
    const first = cached();
    assert.equal(first, cached());
    assert.deepEqual(await Promise.all([first, cached()]), [result, result]);
    assert.equal(await cached(), result);
    assert.equal(calls, 1);
  }
});

// Opt-in read-only integration test: never log credentials or raw API errors.
// Run from worktree: node --env-file=.env --test scripts/test-analytics-ranking.mjs
// with GA_RANKING_LIVE=1 in the process environment.
test("live published WordPress IDs and GA4 aggregate ranking", {
  skip: process.env.GA_RANKING_LIVE !== "1",
}, async () => {
  const { BetaAnalyticsDataClient } = await import("@google-analytics/data");
  const { GOOGLE_ANALYTICS_PROPERTY_ID, CLIENT_EMAIL, PRIVATE_KEY } = process.env;
  assert.ok(GOOGLE_ANALYTICS_PROPERTY_ID && CLIENT_EMAIL && PRIVATE_KEY,
    "Private Analytics environment must be configured");
  const published = [];
  let after = null;
  for (;;) {
    const response = await fetch("http://shin-pf.local/graphql", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        query: `query Published($after: String) {
          allWebTips(first: 100, after: $after, where: {status: PUBLISH}) {
            pageInfo { hasNextPage endCursor }
            nodes { databaseId status }
          }
        }`,
        variables: { after },
      }),
    });
    assert.ok(response.ok, "Local GraphQL request failed");
    const connection = (await response.json()).data?.allWebTips;
    assert.ok(connection, "Local published list unavailable");
    assert.ok(connection.nodes.every((post) => post.status === "publish"));
    published.push(...connection.nodes.map(({ databaseId: id }) => ({ id })));
    if (!connection.pageInfo.hasNextPage) break;
    after = connection.pageInfo.endCursor;
    assert.ok(after);
  }
  assert.ok(published.length > 0);
  const client = new BetaAnalyticsDataClient({ credentials: {
    client_email: CLIENT_EMAIL, private_key: PRIVATE_KEY.replace(/\\n/g, "\n"),
  } });
  try {
    let rows;
    try {
      rows = await readRankingRows(client, GOOGLE_ANALYTICS_PROPERTY_ID);
    } catch (error) {
      throw new Error(`GA report failed (code: ${typeof error?.code === "number" ? error.code : "unknown"})`);
    }
    const allowed = new Set(published.map((p) => p.id));
    const counts = new Map();
    const hostTotals = Object.fromEntries(RANKING_HOSTS.map((host) => [host, 0]));
    let excludedViews = 0;
    let slashRows = 0;
    let noSlashRows = 0;
    for (const item of rows) {
      const [host, path] = item.dimensionValues.map((v) => v.value);
      const match = /^\/web-tips\/([1-9][0-9]*)\/?$/.exec(path);
      assert.ok(match && RANKING_HOSTS.includes(host.toLowerCase()));
      const views = Number(item.metricValues[0].value);
      hostTotals[host.toLowerCase()] += views;
      path.endsWith("/") ? slashRows++ : noSlashRows++;
      const id = Number(match[1]);
      if (!allowed.has(id)) { excludedViews += views; continue; }
      counts.set(id, (counts.get(id) ?? 0) + views);
    }
    const expected = [...counts].filter(([, views]) => views > 0)
      .sort((a, b) => b[1] - a[1] || a[0] - b[0]).slice(0, 5);
    const actual = pairs(rankPublishedPosts(rows, published));
    assert.deepEqual(actual, expected);
    assert.equal(actual.length, Math.min(5, counts.size));
    console.log(JSON.stringify({
      published: published.length, rows: rows.length, hostTotals,
      slashRows, noSlashRows, excludedViews, ranking: actual,
    }));
  } finally {
    await client.close().catch(() => {});
  }
});
