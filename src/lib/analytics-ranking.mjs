// Include the historic apex URL, but never count preview or CMS hostnames.
export const RANKING_HOSTS = ["www.uchiwa-design.net", "uchiwa-design.net"];
export const ARTICLE_PATH = "^/web-tips/[1-9][0-9]*/?$";
const PAGE_SIZE = 10000;
const validPath = new RegExp(ARTICLE_PATH);

export function rankingReportRequest(propertyId, offset = 0) {
  return {
    property: `properties/${propertyId}`,
    dimensions: [{ name: "hostName" }, { name: "pagePath" }],
    dateRanges: [{ startDate: "90daysAgo", endDate: "today" }],
    dimensionFilter: {
      andGroup: {
        expressions: [
          {
            filter: {
              fieldName: "hostName",
              inListFilter: { values: RANKING_HOSTS, caseSensitive: false },
            },
          },
          {
            filter: {
              fieldName: "pagePath",
              stringFilter: {
                matchType: "FULL_REGEXP",
                value: ARTICLE_PATH,
                caseSensitive: true,
              },
            },
          },
        ],
      },
    },
    metrics: [{ name: "screenPageViews" }],
    // Stable order across pagination, rather than truncating to high-PV rows.
    orderBys: [
      { dimension: { dimensionName: "hostName" } },
      { dimension: { dimensionName: "pagePath" } },
    ],
    limit: PAGE_SIZE,
    offset,
  };
}

export async function readRankingRows(client, propertyId) {
  const rows = [];
  let offset = 0;
  for (;;) {
    const [response] = await client.runReport(rankingReportRequest(propertyId, offset));
    const page = response.rows ?? [];
    rows.push(...page);
    offset += page.length;
    const total = Number(response.rowCount ?? offset);
    if (offset >= total) return rows;
    if (!page.length) throw new Error("Incomplete Analytics report");
  }
}

// The published WordPress list is the source of truth for valid article IDs.
export function rankPublishedPosts(rows, publishedPosts, limit = 5) {
  const byId = new Map(publishedPosts.map((post) => [Number(post.id), post]));
  const counts = new Map();
  for (const row of rows) {
    const host = row.dimensionValues?.[0]?.value;
    const path = row.dimensionValues?.[1]?.value;
    const metric = row.metricValues?.[0]?.value;
    if (typeof host !== "string" || !RANKING_HOSTS.includes(host.toLowerCase()) ||
        typeof path !== "string" || path.match(validPath)?.[0] !== path ||
        typeof metric !== "string" || !/^[0-9]+$/.test(metric)) continue;
    const id = Number(path.split("/")[2]);
    const pageViews = Number(metric);
    if (!Number.isSafeInteger(id) || !byId.has(id) ||
        !Number.isSafeInteger(pageViews) || pageViews <= 0) continue;
    counts.set(id, (counts.get(id) ?? 0) + pageViews);
  }
  return [...counts]
    .sort(([leftId, leftViews], [rightId, rightViews]) =>
      rightViews - leftViews || leftId - rightId)
    .slice(0, limit)
    .map(([id, pageViews]) => ({ ...byId.get(id), pageViews }));
}

// Memoize the in-flight promise as well as the completed result. Each static
// build runs in its own process/module instance; dev and legacy stay uncached.
export function oncePerBuild(load) {
  let pending;
  return () => (pending ??= Promise.resolve().then(load));
}
