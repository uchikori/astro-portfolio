// @ts-check
import { defineConfig } from "astro/config";
import glslify from "rollup-plugin-glslify";
import path from "path";
import { fileURLToPath } from "url";
import { loadEnv } from "vite";
import sitemap from "@astrojs/sitemap";
import vercel from "@astrojs/vercel";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const env = loadEnv(process.env.NODE_ENV, __dirname, "CF_");
const localCms = process.env.WP_CMS_LOCAL === "1";
const staticCms = localCms && process.env.WP_CMS_STATIC === "1";
const productionCms = staticCms && process.env.WP_CMS_PRODUCTION === "1";
const candidateCms = staticCms && process.env.WP_CMS_CANDIDATE === "1";
if (staticCms && productionCms === candidateCms) {
  throw new Error("Choose exactly one explicit static CMS target");
}

// The public candidate must never contain the local draft-preview server.
const localPreviewOnlyRoutes = {
  name: "local-cms-static-preview-guard",
  hooks: {
    "astro:route:setup": ({ route }) => {
      if (["src/pages/preview.astro", "src/pages/api/preview-data.js"].includes(route.component)) {
        route.prerender = true;
      }
    },
  },
};

if (localCms && process.env.VERCEL) {
  throw new Error("Local WordPress mode is for local verification only.");
}

// https://astro.build/config
export default defineConfig({
  site: localCms
    ? "https://www.uchiwa-design.net"
    : env.CF_PAGES_URL || "https://www.uchiwa-design.net",
  trailingSlash: "always",
  // Astroの標準設定（出力先など）
  outDir: productionCms ? "./dist-production" : "./dist",
  publicDir: "./public",
  ...(localCms ? { cacheDir: "./.astro/cms-cache" } : {}),
  adapter: staticCms ? undefined : vercel(),
  image: {
    domains: localCms ? ["shin-pf.local"] : ["shin-pf.uchiwa-design.net"],
    // remotePatterns: [
    //   {
    //     protocol: "https",
    //     hostname: "shin-pf.uchiwa-design.net",
    //   },
    // ],
  },
  server: {
    host: localCms ? "127.0.0.1" : true,
  },
  integrations: staticCms
    ? [localPreviewOnlyRoutes, sitemap({ filter: (url) => !["/preview/", "/api/preview-data", "/api/preview-data/"].includes(new URL(url).pathname) })]
    : [sitemap()],

  // Vite固有の設定はこちらに記述します
  vite: {
    ...(localCms ? { cacheDir: path.resolve(__dirname, ".astro/vite-local-cms") } : {}),
    plugins: [
      glslify({
        compress(code) {
          let needNewline = false;
          return code
            .replace(
              /\\(?:\r\n|\n\r|\n|\r)|\/\*.*?\*\/|\/\/(?:\\(?:\r\n|\n\r|\n|\r)|[^\n\r])*/gs,
              "",
            )
            .split(/\n+/)
            .reduce((result, line) => {
              line = line.trim().replace(/\s{2,}|\t/, " ");
              if (line.charAt(0) === "#" || /else/.test(line)) {
                if (needNewline) {
                  result.push("\n");
                }
                result.push(line, "\n");
                needNewline = false;
              } else {
                result.push(
                  line.replace(
                    /\s*({|}|=|\*|,|\+|\/|>|<|&|\||\[|\]|\(|\)|-|!|;)\s*/g,
                    "$1",
                  ),
                );
                needNewline = true;
              }
              return result;
            }, [])
            .join(process.env.NODE_ENV === "development" ? "\n" : "")
            .replace(/\n+/g, "\n");
        },
      }),
    ],
    resolve: {
      alias: [
        {
          find: "#",
          replacement: path.resolve(__dirname, "src/scripts"),
        },
      ],
    },
    server: {
      host: localCms ? "127.0.0.1" : true,
      ...(localCms ? { strictPort: true } : {}),
    },
  },
});
