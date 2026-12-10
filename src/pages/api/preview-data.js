// ----------------------------------
// 記事のプレビューデータを取得するAPI
// ----------------------------------
import { readLocalPreview, privateHeaders } from "../../lib/local-preview.mjs";

// サーバーサイドレンダリングを指定
export const prerender = false;

// GETメソッドのハンドラ
export const GET = async ({ request, url }) => {
  if (import.meta.env.WP_CMS_STATIC === "1") {
    return new Response("Not found", { status: 404, headers: { "X-Robots-Tag": "noindex", "Cache-Control": "no-store" } });
  }
  if (import.meta.env.WP_CMS_LOCAL === "1") {
    const result = await readLocalPreview(url);
    return Response.json(result.data ?? { error: "Local preview unavailable" }, { status: result.status, headers: privateHeaders });
  }
  //1. クエリパラメータから記事IDを取得
  const id = url.searchParams.get("id");

  // 記事IDがなければ400エラー
  if (!id) {
    return new Response(JSON.stringify({ error: "Missing id" }), {
      status: 400,
      headers: { "Content-Type": "application/json" },
    });
  }

  const localCms = import.meta.env.WP_CMS_LOCAL === "1";
  const WP_USER = localCms
    ? import.meta.env.LOCAL_WORDPRESS_USER
    : import.meta.env.WORDPRESS_USER;
  const WP_PASSWORD = localCms
    ? import.meta.env.LOCAL_WORDPRESS_PASSWORD
    : import.meta.env.WORDPRESS_PASSWORD;
  const WP_GRAPHQL_URL = import.meta.env.WORDPRESS_API_URL;

  if (localCms && (!WP_USER || !WP_PASSWORD)) {
    return new Response(JSON.stringify({ error: "Local preview credentials are not configured" }), {
      status: 503,
      headers: { "Content-Type": "application/json", "Cache-Control": "no-store" },
    });
  }

  // 認証情報の作成（Basic認証）
  const token = Buffer.from(`${WP_USER}:${WP_PASSWORD}`).toString("base64");

  // 投稿のステータスを取得
  const statusQuery = `
    query getStatus($id: ID!) {
      webTips(id: $id, idType: DATABASE_ID) {
        status
      }
    }
  `;

  // IDを渡して該当投稿のステータスを取得
  const statusResponse = await fetch(WP_GRAPHQL_URL, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Basic ${token}`,
    },
    body: JSON.stringify({
      query: statusQuery,
      variables: { id },
    }),
  });

  // ステータス情報の結果を取得
  const statusData = await statusResponse.json();

  // GraphQLでエラーが出た場合
  if (statusData.errors) {
    console.error(statusData.errors);
    return new Response(
      JSON.stringify({
        error: "Status fetch failed",
        details: statusData.errors,
      }),
      {
        status: 500,
        headers: { "Content-Type": "application/json" },
      },
    );
  }

  // 投稿のステータス(publish or draft)
  const postStatus = statusData.data?.webTips?.status;

  // 投稿のステータスが取得できない場合はエラー
  if (!postStatus) {
    return new Response(JSON.stringify({ error: "Post not found" }), {
      status: 404,
      headers: { "Content-Type": "application/json" },
    });
  }

  // ----------------------------
  // ② 記事状態に応じて asPreview を切り替える
  // ----------------------------
  const isPreview = postStatus !== "publish"; // 公開でなければ preview 扱い

  // WordPressへのクエリ発行
  const query = `
       query getDraft($id: ID! $asPreview: Boolean) {
         webTips(id: $id, idType: DATABASE_ID, asPreview: $asPreview) {
                databaseId
                title
                content
                excerpt
                modified
                dateGmt
                lastEditedBy {
                    node {
                        name
                    }
                }
                terms {
                    nodes {
                        databaseId
                        name
                        slug
                        taxonomyName
                        count
                    }
                }
                date
                featuredImage {
                    node {
                        altText
                        mediaItemUrl
                    }
                }
            }
        }
      `;

  // ----------------------------
  // ③ 本体データ取得（asPreview: true/false）
  // ----------------------------
  try {
    // WordPressへクエリを送信
    const response = await fetch(WP_GRAPHQL_URL, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Basic ${token}`,
      },
      body: JSON.stringify({
        query,
        variables: { id, asPreview: isPreview },
      }),
    });

    // JSONとしてパースし直す (ここでJSONエラーが出ないかチェック)
    const data = await response.json();

    // ... (GraphQLエラーチェック) ...
    if (data.errors) {
      console.error("GraphQL Error:", data.errors);
      return new Response(
        JSON.stringify({ error: "GraphQL query failed", details: data.errors }),
        {
          status: 500,
          headers: { "Content-Type": "application/json" },
        },
      );
    }

    //フロントエンドにデータを返す
    return new Response(JSON.stringify(data.data.webTips), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  } catch (e) {
    console.error(e);
    return new Response(JSON.stringify({ error: "Failed to fetch data" }), {
      status: 500,
      headers: { "Content-Type": "application/json" },
    });
  }
};
