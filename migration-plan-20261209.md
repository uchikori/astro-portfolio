# ロリポップ解約に向けた移行計画（2026-12-09）
最終更新: 2026-12-10。正式な移行・進捗管理文書。本番環境・DNS・masterは移行前のまま維持。Local復元完了、隔離ブランチでAstro接続の検証中。以下の初期調査結果は履歴として保持し、末尾の最新進捗と合格条件を優先する。

## 確認済みの現状
- 公開GraphQL（shin-pf.uchiwa-design.net/graphql）: posts 12件、allWebTips 39件、両方ページング残なし。本番 sitemap-0.xml は78 URL、記事39・実績12で一致。
- src/lib/wordpress.js: WPGraphQL、DB ID、投稿/カスタム投稿、class/カテゴリ/タグ、ACF等のフィールド、GA4ランキング。公開ページはSSG。preview.astro と api/preview-data.js の2つのみ明示的に prerender=false。
- contact.astro: CF7フォームID 5（.env、デフォルト166）、ブラウザから /wp-json/contact-form-7/v1/contact-forms/5/feedback にFormDataをPOST。名前・カナ・会社（任意）・メール・種別4択・本文・同意、入力検証、送信制御、mail_sent成功表示、失敗表示。functions.php（未追跡のコピー）にはカナ検証、WordPress側プレビュー転送、旧thanks遷移。実際のサーバーの設定と同一か未確認。
- CF7 Mail/Mail(2)、送信先・差出人・Reply-To・本文・追加ヘッダー・追加設定、プラグイン・スパム対策、保存/外部連携は管理画面確認必須。自動返信の有無は未確認。メールは未送信。
- WordPress画像: Picture/getImage の最適化以外に、worksの生HTML、記事のHTMLフォールバック、JSON-LD image、works OGP、srcset・リンク・動画など旧ホスト残留経路。既存distの11記事HTMLに旧メディアURL、contactに旧CF7 URL。distは2026-08-05の古い/部分的成果物（HTML30、全340ファイル約280.6MB）で再利用不可。
- 25MiB超の公開候補: fresnel_back.mov 54,604,516 bytes、kv.mp4 49,357,199、kv_noise.mp4 51,453,403。Kvの現役参照はconverted版。FresnelBGはBaseでコメントアウト、Videoコンポーネントの参照有無と実際の実行時参照を精査後、配信対象から除外または変換。原本保存。
- .envのCF_PAGES_URLはhttp://localhost/。本番ビルドのsiteはhttps://www.uchiwa-design.netに固定し、ローカル接続先と分離。
- Vercel redirect /web-tips/1970/ -> /web-tips/1582 を引き継ぐ。sitemapの/preview/は公開対象外にする（旧URLは安全な404/410等を検討）。認証なしでIDを受け取りWordPressの認証情報で下書きを取得する既存APIは公開リスク。ローカル専用・no-store・アクセス制御。本番で下書きデータを取得できないことを検証。
- 検索: search.astroは本文も検索するコードだがfetchAllBlogPostsの一覧GraphQLはcontentを取得しない。現状はタイトル・class中心になる可能性。仕様維持と本文検索修正を分けて検証。
- APIエラーを空一覧/本文欠落で握りつぶす経路あり。公開ビルドは失敗時停止、件数・ID・内容差分検証、GA4ランキングはキャッシュ/フォールバック。Vercel AnalyticsはCloudflareに移行する際に切替検討、GTM/GA4/AdSense維持。
- 公開DoH（Google・Cloudflare）でNS brit/david.ns.cloudflare.com、MX route1/2/3.mx.cloudflare.netを確認。一部通常DNS応答は旧ムームーNS・mx01.lolipop.jp。受信転送ログ・実受信と全DNSゾーンの棚卸しは未完。ロリポップ契約上のドメイン/サブドメイン/DB/FTP/メールボックス全量は未確認。

## 推奨構成
LocalでWPを編集、ローカルでAstro SSG、Cloudflare Workers Static AssetsをWranglerで公開。/api/contact のみWorkerで処理。Turnstile Siteverify必須、SMTP2GO APIの鍵はWorker secret。Cloudflare Email Routing→GmailとThunderbirdは維持。Vercel Hobbyは非商用のみ、商用ポートフォリオはCloudflareへ。移行中は既存本番維持。
- Cloudflare静的配信無料・ファイル上限20,000、個別25MiB。Worker free 100,000 requests/日。SMTP2GO free 1,000通/月・200通/日（通常送信と共有）。Turnstile free。R2は必要時のみ、超過費用に注意。
- 公式: https://vercel.com/docs/plans/hobby
- https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/
- https://developers.cloudflare.com/workers/platform/limits/
- https://developers.cloudflare.com/workers/static-assets/routing/static-site-generation/
- https://developers.cloudflare.com/workers/static-assets/redirects/
- https://developers.cloudflare.com/turnstile/get-started/server-side-validation/
- https://support.smtp2go.com/hc/en-gb/articles/223087947-Free-Plan
- https://localwp.com/help-docs/getting-started/how-to-import-a-wordpress-site-into-local/

## 実行順序と合格条件
1. ロリポップ全サービス・DNS・WPプラグイン/テーマ・バージョン・CF7全設定/メール保管を確認。SQL全体、wp-content（uploads含む）、設定・その他サイトとメールを安全に別媒体に保管、復元テスト。秘密や個人情報はGitに入れない。
2. Localに複製。PHP/MySQL/WP/プラグイン互換、投稿ID、タクソノミー、ACF、メディア、WPGraphQLスキーマと件数を確認。シリアライズ対応でURL移行しGUID/外部リンクを無差別に書換えない。Localから旧URLに依存しない。既存本番WPを変更しない。
3. Astroのproduction SSG設定とローカルpreviewを分離。WPメディアをビルド時に同期して公開参照を同一オリジンに正規化（元パスと版管理、srcset/link/poster/video/CSS/OGP/JSON-LDも検証、非公開メディア除外）。画像最適化はローカルで生成。公開URL、末尾スラッシュ、404、redirect、canonical/robots/構造化データを維持。大きい動画は配信対象だけ選定または圧縮。ビルド停止条件と配信物シークレット検査を追加。
4. CF7管理画面の実設定を確定後、Workerを互換実装。既存入力UI・メッセージ維持。サーバー側必須/カナ/メール/種別allowlist/同意/サイズ上限、Turnstile token検証とhostname/action、レート制限、固定管理者宛/固定認証済みFrom、Reply-Toは検証済み問い合わせ元、メール内容・自動返信は現仕様に準拠、宛先の任意指定不可。API応答と配送を区別、通知成功後に返信だけ失敗した場合の重複防止・再試行方針を用意。PIIをログに残さない。秘密はWorker secret。テスト送信先で検証後、明示的に本番へ。
5. ローカルの公開コマンド（例 npm run publish）: Local接続チェック→同期→GA取得/ビルド→78 URLの基準と比較（previewを除く意図した変更のみ）→リンク/画像・動画・旧ホスト参照・サイズ・秘密検査→Wranglerで候補環境へアップロード。候補環境noindex/アクセス制限、運用URLとSEOに注意。手動公開ボタン/ローカルWebhookは後段で検討。初期は明示的な1コマンド。
6. 候補環境でLocalを停止し、全公開ページ/検索/ページ送り/人気記事/フォーム送信・自動返信/スパム対策/SEO/404/301/スマホとWebGLを確認。Cloudflare受信とSMTP送信・転送ログ確認。DNS切替承認後、www/apexのみ切替、旧VercelとWPはロールバック用維持。
7. 安定運用確認後、ロリポップ停止試験・依存ゼロ・別サブドメイン移行・完全バックアップ・受信確認を完了してから解約。ドメイン契約は維持。旧WP credentialsは撤去/ローテーション、公開プレビュー経路撤去。

## 最新の進捗（2026-12-10）

目的: 独自ドメイン維持費を除く月額サービス費0円を目標に、デザイン・機能・公開URL・SEOを保ったままロリポップを解約する。最終候補はCloudflare Workers Static Assets＋Worker＋SMTP2GO＋Turnstile。無料枠への適合を実測して確定する。Vercel Previewは任意、現行Vercel本番は切替・安定確認まで維持する。

| 工程 | 状態 | 合格条件・実績 |
|---|---|---|
| 1. 調査・保全 | 完了（初期対象） | 既存コード調査、WordPressバックアップ取得。契約全体とメールの最終棚卸しは工程10までに実施 |
| 2. Local復元 | 完了 | All-in-One WP Migration成功表示、PHP 8.4.28、MySQL 8.4.0、記事39・実績12のID一致、アイキャッチ51/51 HTTP 200、71テーブル、メディア登録1007件 |
| 3. Astro隔離・保全 | 完了 | master維持、専用worktree・復元ポイント・環境変数等9ファイルの照合済みバックアップ |
| 4. Local接続 | 完了 | Local GraphQLから記事39・実績12を全生成。実機で既存下書きと公開記事のプレビュー合格、ユーザー側も確認済み。非公開fixtureによるWP自動保存反映7項目合格・fixture削除。公開漏洩防止の再ビルド監査合格 |
| 5. 依存解消・静的化 | 静的配信・検索・GA4読み取り合格 | 70種類の生メディア・SEO用URLを変換、旧CMS/Local参照とも0、25MiB超0、画像欠落0。ZIP実配信・検索6/6成功。GA4実API取得・集計試験合格、本番計測は切替後確認 |
| 6. 問い合わせ移植 | 復旧監視の候補反映済み、本番配送確認残 | CF7互換、Turnstile/D1、二重送信防止8/8、検証受付1件・2通受信。監視12/12、復旧11/11、実ローカルWorkers/D1 6段階合格。旧候補Cron直近10/10成功。新候補5041c23e公開済み。最新版Cron実行履歴・実障害通知、保持期間、本番Secret登録・本番メール配送は残る |
| 7. クラウド試験公開 | 合格 | 保護付き候補一括deploy、77/77 URL、認証拒否、noindex、ZIP実配信、検索6/6、旧URL308、ユーザー目視、フォーム2通受信、独立監視経路1通受信。監視Cron有効化済み・実障害時の動作は未検証 |
| 8. 自動公開と総合QA | 一括公開・Local実停止・本番ローカルdry-run合格 | 候補build→検査→実deploy→smoke/検索の一括実行成功。本番専用distも監査/ZIP/dry-run成功。Local停止中の全77ページ・検索・ZIP・D1合格。本番専用DB・認証を準備、公開なしの設定13/13・dry-run合格。PC完全停止試験、実Workerの秘密登録・配送確認は残る |
| 9. 本番切替 | 未承認 | 差分レビュー、明示承認後のmaster統合・本番配信・DNS切替、切り戻し試験 |
| 10. ロリポップ解約 | 未承認 | 全サービス・サブドメイン・メール棚卸し、受信実測、旧環境停止試験、別媒体保全と安定運用確認後に明示承認 |

### 復元と既知の問題

- 原本: `backups/shin-pf-uchiwa-design-net-20261209-114733-vsi7lc49k7cq.wpress`（1,388,871,589 bytes、移動前後SHA-256一致）。Git除外済み。
- Local: `D:\Local Wp Sites\shin-pf`、`http://shin-pf.local/graphql`。PHP不一致による復元停止は8.4.28で解消、成功ダイアログのFinish操作済み。セキュリティプラグインをユーザーがOFFにした後、ログイン画面とwp-adminのHTTP 200を確認（認証済み操作の全検証とは区別）。
- 主要なアーカイブ内ファイル（uploads/themes/plugins/languages）欠落ゼロ、サイズ差1件（AIOS設定）、Windows大小文字衝突1件、旧サーバー固有の不正パス4件。Imagick警告は残存。原本保持のうえ公開用途への影響を確認する。
- 初回Astro試験ビルド: Node 20.18.0ではAstro 7の要件（22.12以上）を満たさない。既存設定を変更せずVolta Node 22.22.2で再試行。完全ログで78 HTML、画像9002/9002、Astro本体のビルド完了を確認。以後終了コード126、Vercel静的成果物未生成。後処理段階で失敗したことは確定、詳細原因は未特定。公開不可。

### Git・切り戻し（Astroプロジェクトが対象）

- 既存作業フォルダ `D:\ポートフォリオ\astro-portfolio` のmaster、コード、.env、既存未コミット・未追跡ファイルを維持する。移行前HEADは `c8a5f5667c8815d4c54a5f4b1bc960333e490ca5`（確認時origin/masterと一致）。
- ローカル復元ポイント: `backup/pre-local-wordpress-20261210`。別worktree `backups/local-cms-worktree`、ブランチ `migration/local-wordpress` で実装・検証。環境変数コピーはGit除外。元のnode_modulesをjunctionで参照しているため、依存更新・インストール・キャッシュ書き換えに注意し、必要なら独立化する。
- `backups/astro-pre-local-20261210/manifest.json`、`files/`、`tracked.diff` に移行前の環境変数・未コミット/未追跡9ファイルを保管、SHA-256一致確認済み。秘密を含むのでGit・配信物に入れない。現時点でバックアップブランチはローカルのみ。
- 切り戻しは元の作業フォルダで従来の `.env` と `npm run dev` / `npm run build`（対応Nodeで実行）を使用するだけで可能。masterの既存変更を捨てるreset/cleanは不要。将来の統合後は移行コミットをrevertするか復元ポイントを別worktreeでチェックアウトし、manifestに従って必要な設定を復元する。公開切替後は旧Vercelデプロイ・DNS設定も保持して切り戻す。解約後の旧CMS依存の復元には別途サーバー復元が必要。
- 実装の区切りで専用ブランチへローカルコミットし、検証記録を追記する。masterへのマージ、GitHubへのプッシュ、本番デプロイ、DNS変更、解約は承認前に実施しない。

### 運用と公開の方針

記事更新時はLocal起動→WP編集→ローカルAstroプレビュー→公開コマンド→ビルド/監査→Cloudflare配信。公開サイトにLocalへの接続や認証情報を含めない。公開プレビューAPIは廃止し、下書き閲覧はローカル専用。従来のCF7本番フォームは移植・検証完了まで維持する。テストメールは指定テスト宛先のみ。現状メール受信経路は最終確認未了。

### 作業記録

- 2026-12-10: ロードマップ、実績、Astro復元ポイント、承認境界を本書に統合。次の作業はビルド失敗原因の調査と配信物監査。
- 2026-12-10: 初回の `dist/client` を新設 `scripts/audit-static-cms.py` で監査。9309ファイル・78 HTML・980,897,822 bytes、実際のHTML属性に含まれる生成アセット9000種類の欠落0（URLデコード考慮）。旧CMSホスト0、Localホスト86箇所/52ファイル、25MiB超の動画3件、サイトマップ未生成。監査は期待通り不合格。`backups/local-cms-initial-audit.json` に保存。
- 2026-12-10: 専用ブランチにVercelアダプターを切り離した `build:local` 静的モードを追加。公開用ビルドではプレビュー2ルートを無害な404応答にし、サイトマップから除外する（実際のクラウド側404ルーティング・公開物からの除外は今後確認）。`dev:local` と既存 `dev`/`build` は保持。ローカルビルドのキャッシュをworktree内へ分離し、旧キャッシュをコピーして再利用。静的モードでのビルドと再監査を実施中。公開はしない。
- 2026-12-10: `volta run --node 22.22.2 npm run build:local` が終了コード0（3分01秒）。画像9002/9002、79 HTML（404とプレビューの無害なスタブを含む）、サイトマップ生成成功。公開記事39・制作実績12のIDは本番・Local・生成ファイルで一致。公開サイトマップ78 URLに対して候補77 URL、差分は意図した `/preview/` の除外のみ。プレビューとAPIの静的スタブは `Not found` の9バイト、公開環境で実際に404を返す設定は未実装。
- 2026-12-10: `python scripts/audit-static-cms.py dist --report ../local-cms-static-audit.json` で再監査。9313ファイル、980,865,154 bytes、生成アセット9000 URLの欠落ゼロ、旧CMSホスト0、Localホスト86箇所/52ファイル（78種類のURL）。内訳は生メディア70種類（PNG41/JPG24/MP4 4/ZIP1）、内部記事リンク6、priceリンク1、CF7 API1。生メディア70件すべてLocalに存在、合計76,210,244 bytes。全内部リンク先の生成ページあり。25MiB超の現行配信物3動画に加え、生メディアのZIP（27,732,558 bytes）も移行時に上限対応が必要。監査不合格は依存・容量の既知問題による。次はローカル表示比較、参照されるメディアのみの安全な同期、OGP/JSON-LD・内部リンク正規化、動画とZIPの配信方式決定、CF7移植。現段階のdistは公開禁止。
- 2026-12-10: 保全manifestの9/9ファイルを再照合。元のmasterはc8a5f56のまま、保全対象との差はユーザー承認済みの本計画書の更新のみ。試験ビルドログ `backups/local-cms-static-build-20261210.log` と監査JSONはGit除外領域。Vercel・Cloudflareへのデプロイ、GitHubへのpush、DNS変更なし。

### 2026-12-10: 公開用メディア同期・URL変換

- `scripts/prepare-static-cms.py` を `npm run build:local` の後処理に接続。出力HTMLの該当属性・JSON-LDを対象に、参照があるCMSメディアのみLocalのuploadsから取り込み、公開用 `/cms-media/` に変換する。OGP/JSON-LDは公開ドメインの絶対URL、本文は同一オリジンの相対URL。内部記事・priceへのリンクは生成済みページを確認して正規化し、クエリ/フラグメントを保持する。未参照のuploadsは取り込まない。ソースの画像・動画・バックアップは変更しない。Local以外の通常ビルドも維持。
- 25MiB超の未参照動画3件は公開用distからのみ除外。代替動画が存在し、生成済みHTML/JS/CSS等に旧動画参照がないことを確認してから除外する。79 HTMLのうちプレビューの無害なスタブも除外し、公開候補は78 HTML。
- 大容量の公開Figma用ZIP（27,732,558 bytes）は中身を変更せず16MiB以下の2チャンクへ分割。SHA-256をキーとする静的部品と `.astro/cms-downloads.json` を生成。後者は配信ディレクトリ外・Git除外。 `worker/downloads.mjs` は manifest にあるルートだけを対象に元ZIPのGET/HEAD/単一Range応答を再構成する。Nodeの模擬ASSETS bindingで実ファイルの全バイトSHA-256一致、境界をまたぐRange、416、405を検証済み。実際のCloudflare Workerへの組み込み、ルーティング設定、実ダウンロードは未実施。Cloudflareの静的ファイル個別25MiB制限とASSETS binding/ストリーミングを利用する構成で、R2契約は不要な候補とする。
- 自動処理を含む完全再ビルドは終了0（Astro 2分47秒）。9002画像処理、51ページのURL変換、生メディア70種類、内部リンク6種類、ZIP分割1件。再監査: 9379ファイル・78 HTML・901,659,767 bytes、生成アセット9000種類欠落0、CMSメディア70種類欠落0、通常コピー69/69 SHA-256一致、ZIPも元ファイルと一致、25MiB超0、旧CMS参照0、Local参照はcontact/index.htmlのCF7 API 1件のみ。記事39・実績12、サイトマップ77 URL。監査は残存依存のため期待通り終了1。報告 `backups/local-cms-media-audit.json`、ビルドログ `backups/local-cms-media-build-20261210.log`。
- Pythonの変換試験4件合格（日本語ファイル名、OGP/JSON-LD、srcset、外部URL維持、未参照ファイル除外、欠落・パス逸脱・旧動画参照時の停止）。Node ZIPテスト合格。公開環境での動作、画面比較、下書きプレビュー、検索・GA4検証は残る。現状のdistは未公開。
- 参考公式資料: https://developers.cloudflare.com/workers/static-assets/binding/ 、https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/ 、https://developers.cloudflare.com/workers/platform/limits/

### 2026-12-10: Contact Form 7の実設定（読み取り調査）

- LocalのCF7 6.2.6、フォームID 5「お問い合わせ」。必須は名前・カナ・メール・種別4択・本文・同意、会社名は任意。WP側フォームに任意のfile01（2MB、jpg/jpeg/png/gif/pdf）があるが、現行AstroのUIに添付欄はなくMail/Mail(2)のattachmentsも空。現行公開UIにない機能を独断で追加しない。
- Mail: 件名「フォームからお問い合わせがありました。」、管理者通知先 info@uchiwa-design.net、Reply-Toは問い合わせ元、プレーンテキスト。Mail(2)は有効、件名「お問い合わせありがとうございます」、宛先は問い合わせ元、Reply-ToはWP管理者メール、入力内容の控えと営業時間・署名を含むプレーンテキスト。移行後の送信元はSMTP2GOで認証済みの独自ドメインに統一し、Reply-Toを設定として管理する。実際の配送先や署名の変更は確認後。元設定はLocal DBに残っている。メール送信は未実施。
- 有効テーマmyportfolioにはカナのサーバー側検証フック（全角カタカナ）あり。CF7 Extras 0.10.0、Flamingo 2.6.4有効、Flamingo受信履歴4件。履歴本文・個人情報は取得/コミットしていない。CF7追加設定は空。スパム対策の有効状態、Extrasの有効機能、保存・再試行方式はさらに確認する。添付ファイルのUI追加、個人情報保存の新規クラウド移行、本番メール送信は未実施。
- 次工程: 既存表示の比較と、CF7実設定を基準にしたWorker/Turnstile/SMTP2GOの互換実装、Flamingo相当の保存と重複防止の設計。最後に候補環境で実配信とZIPダウンロードを検証し、Local停止時の公開動作を確認する。

### 2026-12-10: お問い合わせWorkerの基本実装

- `worker/contact.mjs`、`worker/index.mjs`、`worker/migrations/0001_contact.sql` を新設。公開候補のフォームのみ同一オリジン `/api/contact` へJSON送信し、従来のCF7モードは保持。既存フォームの項目・4択・同意・完了表示・メール件名/本文を維持。LocalのCF7 Mail/Mail(2)を再読取り済み。WP CLI通常evalで一度エラーが出たため、プラグイン/テーマを省いた読み取り専用CLIで再確認、Local HTTP 200。WP・本番には書込みなし。
- Turnstileは公開サイトキーをconfig APIから取得し、interaction-onlyのwidgetを表示。サーバーでSiteverify成功、hostname/action、Originを照合。必須・全角カタカナ（従来WPテーマの検証規則）・メール形式・選択肢・同意・入力長をサーバーでも検証。秘密はWorker側のみ。CONTACT_ENABLED=0を初期値とし、未設定時は送信不可。フォームに添付欄は追加しない。
- SMTP2GOの標準メールAPIへ管理者通知と自動返信を別々に送る。認証済み送信元・通知先・返信先を設定変数に分離。現行の返信先管理者メールと業務アドレスの扱いは本番設定時に確認する。API受理と最終配送は区別する。
- D1に受付ID・入力内容・時刻・2通の送信状態/識別子を送信前に保存。受付IDと内容一致による重複防止。同時リクエストはSQLの一意制約/条件付き更新で送信を一度に制限。配送結果が不明な状態で自動再送しない。保存済み配送未確認はHTTP 202で受付済みを表示。初期制限はUTC日付あたり全体10件/同一メールアドレス2件（暫定値、無料枠・既存利用と合わせ確認）。個人情報の保存期間・削除・バックアップ・閲覧権限、管理者用の履歴確認/失敗通知/安全な再送運用は本番前の必須課題。既存Flamingoの4件はLocalに保持しクラウドへ転送しない。
- `worker/wrangler.example.jsonc` は未設定・送信OFFのひな形。実際のD1/Turnstile/SMTP2GO設定は未作成。静的ファイル優先ルーティング、APIとpreviewはWorker優先、ZIPは静的ファイルが存在しないパスでWorkerに渡す。 `worker/README.md` に設定・テスト・配送未確認の調査手順を記載。秘密ファイルはGit除外。
- 実際のSQL migrationをNode SQLiteインメモリに適用、HTTPは模擬fetch。 `npm run test:contact` 7/7合格（正常通知/自動返信/保存、同時重複、入力不正、認証・Origin、上限、配送失敗/不明、DB/JSON障害）。ZIPテストも再合格。Worker entryのpreview 404、設定なし503、静的配信委譲をNodeで確認。実際のメール送信なし。ブラウザの実Turnstile操作、実CloudflareのD1・routing・SMTP2GO配送、画面比較は未実施。
- `build:local` 終了0（Astro 2分29秒）。記事39・制作実績12・サイトマップ77 URL。 `scripts/audit-static-cms.py` 終了0：9379ファイル、78 HTML、901,663,652 bytes、旧CMS参照0・Local参照0、生成アセット9000種類欠落0、CMSメディア70種類欠落0、分割ZIP検証済み、25MiB超0。公開候補HTMLのAPI/Turnstile切替とCF7 hidden field除去確認。ログ `backups/local-cms-contact-build-20261210.log`、監査 `backups/local-cms-contact-audit.json`。監査合格は配信物の静的検査に限り、本番公開承認ではない。
- 次工程：ローカルの画面比較・操作確認、検証専用Cloudflare環境の準備（アクセス制限・noindex・別DB/テスト宛先）、実際のメール送受信・ZIP配信・PC停止テスト。配送失敗の運用、履歴管理、保存期間・秘密設定を確認してから公開可否を判定する。master・GitHub・DNS・本番は変更なし。

### 2026-12-10: Cloudflare検証環境の準備

- Wrangler 4.172.1を隔離したbackups/wrangler-toolingに導入。並行npm execのキャッシュ競合を回避。ローカルD1 migration成功、Wrangler dev（127.0.0.1:8790）でサイトマップ77/77 HTTP 200、preview/APIの無効化・不明URL404、未設定contact/config 503を確認。
- ZIPは初回ローカル実配信で404となったため、/cms-media/*をWorker優先ルーティングへ修正。再試験でHTTP 200、27,732,558 bytes・SHA-256一致、HEAD 200、境界を跨ぐ64 bytes Range 206を確認。
- scripts/browser-qa.mjsでPC/スマホ各6ページを現行本番と比較（本番分析通信を遮断、送信なし）。12/12 HTTP 200、title/H1/フォーム項目一致、候補側JS例外・横溢れなし。ローディング途中の比較と人気記事差、未設定フォーム503があるため全画面一致の合格判定は保留。24枚のスクリーンショットと報告はbackups/local-cms-browser-qa。独立Playwrightツールを利用し元node_modulesの更新なし。
- ユーザーのOAuth承認後whoami成功。専用D1 uchiwa-contact-candidateをAPACに新規作成し0001 migration適用成功。既存Flamingoの履歴は転送なし。検証用Worker candidate.mjsは全パスでBasic認証を強制し、noindex/noarchive・private no-storeを付与。未認証・不正認証・設定欠落を拒否する単体試験合格。候補専用config/認証情報はGit除外、メール送信無効、preview URL無効、独自ドメイン割当なし。
- Wrangler deploy --dry-run終了0。実デプロイを試みたが、アカウントのworkers.devサブドメイン未登録で停止。deployments listでWorkerがまだ存在しないことを確認。サブドメインをユーザーが登録した後に再試行する。検証用の全パスWorker実行は無料枠のリクエスト数に計上されるため、最終本番では静的配信優先に戻す。Cloudflare有料契約・DNS・Vercel本番・GitHub・masterの変更なし。
- ユーザーがuchiwa-design.workers.devを登録。2026-12-10、保護付き候補Workerを実デプロイし終了0。URL https://uchiwa-contact-candidate.uchiwa-design.workers.dev 、version f4ace329-e0bd-4c1a-a0dd-9cccdaa69df8。アセット7113件転送・2266件既存と報告。メール無効、全パスWorker優先、独自ドメイン割当なし。認証情報は移行worktreeのGit除外済み .astro/candidate-auth.json に保持。
- scripts/candidate-smoke.pyの実環境試験終了0：未認証・誤認証で代表ページ/静的アセット/メディア/サイトマップ/API/ZIPの401拒否、認証後77/77ページHTTP 200、noindex/no-store、preview/API等404、問い合わせconfig503、ZIPの完全SHA-256・HEAD・Range206、代表CSS/メディアのハッシュ一致。報告backups/local-cms-candidate-smoke.json。次は実Turnstile、SMTP2GO、メール送信と履歴運用、表示・検索・GA4の総合QA。既存本番/DNS/master変更なし。
- ユーザーが実際に検証サイトを閲覧し、画像・ページデザイン・表示について問題なさそうとの確認を得た。目視確認済みとして記録する。全ページの厳密な表示同等性、検索・GA4・問い合わせの実配送、下書きプレビュー、公開自動化の検証および本番切替の承認とは区別する。

### 2026-12-10: Turnstile実環境設定とSMTP2GO連携準備

- Cloudflareの公式Wrangler 4.172.1で検証専用managed widget uchiwa-contact-candidateを新規作成。許可hostnameは検証サイトの1件のみ、pre-clearanceなし。TURNSTILE_SECRETをWorker secretとして登録し、公開サイトキーとhostnameをGit除外済み候補設定に反映。既存ウィジェット・DNS・本番環境には変更なし。
- candidate entryでCONTACT_TEST_ONLYを強制し、指定テスト用メールアドレス以外を拒否。許可先未設定でもfail closed。管理者通知先・送信元は既存業務アドレス、テスト自動返信先は所有Gmail、日次上限2件を暫定設定。実配送前にSMTP2GO側の認証済み送信元を確認する。通常の公開用entryにはテスト制限を適用しない。
- 模擬テスト8/8合格。候補Workerへの再デプロイ成功（version 78bd442c-7e24-428f-8aee-3e8200190e09）。CONTACT_ENABLED=0を維持。SMTP2GO_API_KEYは未登録、実Turnstile認証・実送受信は未実施。SMTP2GOで検証専用のemail/send権限のAPIキーを発行し、Cloudflareの候補WorkerへSecretとして登録するユーザー操作が必要。既存ThunderbirdのSMTP設定は維持。秘密鍵をチャット、Git、公開成果物に含めない。
- ユーザーがSMTP2GO_API_KEYを候補WorkerのSecretとして登録。secret listで両Secretの存在確認（値の取得なし）。CONTACT_ENABLED=1へ変更し、検証専用Workerのみ再デプロイ成功（version e5931ff3-bf07-4c81-8d4e-66e199f67b19）。全パス認証・noindex維持、認証後contact/config HTTP 200、未認証401。指定外メール拒否400、実Siteverifyへの不正token拒否400を確認。D1事前受付件数0。初回の不正token試験はPowerShellからPythonへ渡す日本語の文字化けで入力検証に止まったため、Unicode escapeで再試験し合格。実際の正規Turnstile認証、SMTP2GOの送信元認証とAPI配送、受信箱到達・D1受付記録はユーザーによる1件のテストフォーム送信後に検証する。指定テスト先以外は拒否、日次上限2件、本番・DNS・master変更なし。
- ユーザーが検証サイトから1件送信し、管理者通知と自動返信の両方がGmail受信トレイに届いたことをスクリーンショットで確認（日本語件名・本文・入力内容・署名を確認）。D1を読み取り専用集計で照合し、2026-12-10 11:33:26 JST受付1件、admin_state/reply_stateともsubmitted、両provider IDありを確認。正規Turnstile認証を通過し、実SMTP2GO API・管理者通知の独自ドメイン宛受信経路・Gmail自動返信・D1保存の一連の実動作が成功。入力内容やメール本文、秘密鍵はGitに保存しない。Thunderbird側の受信は別途確認。テスト送信は1件のみ、実環境での再送・異常系テストは未実施（模擬試験済み）。候補環境は認証と宛先限定、日次2件制限を維持。次は履歴管理/配送失敗通知/安全な再送・保存期限の運用整備、検索/GA4/下書きプレビュー・公開自動化とPC停止時の確認。本番・DNS・master変更なし。

### 2026-12-10: 履歴運用・検索・候補公開の自動化

- `scripts/contact-ops.py` を追加。既存の管理者OAuthで候補D1を読み取り専用照合。summary（件数のみ）、issues/history（ID・日時・状態）、detail（明示ID指定時のみ本文）を提供。summary --checkの終了コードで障害を検出。SQLite模擬3/3合格、実DBは1件受付・両API受理・未処理/失敗/不明/識別子欠落0。メール再送・DB更新なし。worker/README.mdにSMTP2GO Activity照合と確認済み未送信メールだけの手動対応手順、個人情報保持期間の暫定案を記録。自動監視通知、再送状態の監査更新、保存期限と削除/バックアップの確定は未完。
- 候補認証情報をキャッシュ外のGit除外済み `backups/local-cms-ops/candidate-auth.json` に追加保全し、原本とハッシュ一致確認。既存認証値は変更しない。candidate-smokeを現在のcontact/config 200に対応（OFF時は明示オプション）。
- 従来検索は本文を取得しない一覧クエリで空の本文を検索していた。移行モードのみ公開記事の本文を含むクエリに切替、日付順と既存OR検索仕様・UIを維持。候補用build:localにWP_CMS_CANDIDATEを設定し、GTM（noscript含む）、AdSenseの読込み、Vercel Analyticsを抑止。本番用GTM/広告コードは保持、Local devも追跡OFF。旧候補にはタグが存在していたため過去のユーザー閲覧が計測された可能性は否定できない。新候補のブラウザ試験で送信要求0を確認。
- `scripts/check-candidate-release.py` と `scripts/publish-candidate.py` を追加。候補名・DB ID・認証hash・宛先・日次制限・全パスWorker優先を照合、匿名の公開CMS IDをページネーションで取得し生成ページ/サイトマップと照合。privateファイル、設定値の混入、候補マーカー、追跡タグを検査。通常はビルドと検査・Wrangler dry-runのみ、--deploy指定かつcleanな移行ブランチのみ実候補デプロイ、--verify-existingは既存成果物の試験のみ。秘密・ログはbackups/local-cms-ops。実公開後のsmoke/検索QAとversion記録を組み込んだ。本番向けコマンドは未作成。完全な--deploy一括実行は未試験で、今回の実デプロイは検査済みの直前ビルドを個別に反映。
- build:local終了0（Astro 4分05秒、79生成ページ、メディア70・ZIP分割1）。実公開記事39・制作実績12のID集合と生成・サイトマップが一致、77 URL・78 HTML。静的監査、変換4/4、ZIP、フォーム8/8、管理CLI3/3、Wrangler dry-run成功。candidateのみ実デプロイ成功、version 569bcfc4-2eeb-4db1-8f46-8d706361c2a0（直前 e5931ff3-bf07-4c81-8d4e-66e199f67b19）。実smoke 77/77、認証拒否、プレビュー404、contact/config200、ZIPハッシュ/HEAD/Range、代表アセット合格。検索ブラウザ試験6/6：39記事すべて本文あり、wordpress 26、画像24、全角空白OR検索33、未知語/空欄0。人気記事5リンク（重複なし・HTTP200）、2ページ目200。追跡/旧CMS通信要求0。試験結果はbackups/local-cms-ops/candidate-feature-qa.json、デプロイログは同ディレクトリ。D1受付件数は1のまま、再送なし。
- Local WP環境はlocal、Application Password機能有効、web-tips下書き12件。テーマのtemplate_redirectはFRONTEND_PREVIEW_URLまたはlocalhost:8000を使用する。移行worktreeにはLocal専用プレビュー認証情報が未設定であることを確認。実プレビュー未合格、認証情報・ルーティングの安全な設定が次の課題。Imagick警告は継続。ランキング表示は確認したがGA4の本番計測・ランキングの厳密な同等性や更新頻度は未検証。
- 現在の工程：1〜3完了（最終棚卸し残）、4はLocal公開データ取得/表示済み・下書き未検証、5は静的依存除去/検索済み・本番GA4確認残、6〜7は正常経路/候補配信済み・監視等残、8は候補公開自動化を実装しdry-runと個別実配信成功・停止試験/一括実行残。9〜10未承認。元master、origin/master、DNS、Vercel本番、ロリポップ契約を変更しない。

### 2026-12-10: Local専用の下書きプレビュー

- 恒久的なWP管理者パスワードをAstroに渡す方式を採用せず、Local専用MUプラグイン `local-wordpress/uchiwa-local-preview.php` を導入。Local環境かつshin-pf.localの場合だけ動作し、ログインとedit_post権限を確認。自動保存時は本人のプレビューノンスを確認して本人のリビジョンを選択。256bitのランダムチケットを発行し、15分間のスナップショットをLocalのWP transientに保存。チケットと記事IDが一致する場合のみLocalのサーバー間POSTで取得する。期限切れで取得不可（期限切れtransientの物理削除はWPの通常管理に依存）。WP本体・テーマ・既存記事・ユーザー認証情報は変更していない。
- `scripts/install-local-preview.ps1` はWPサイトURLとlocal環境を照合し、PHP構文検査・ファイルコピー・SHA-256照合を行う。既存の異なるプラグインは上書きしない。実Localに導入済み。Astroは `volta run --node 22.22.2 npm run dev:local` で127.0.0.1:8000固定、ポート競合時は停止。旧dev/buildは保持。プレビューから恒久認証情報を分離、通常のLocal GraphQL取得は匿名に固定。公開ビルドは従来のプレビュースタブ除去を維持し、公開成果物監査に実装文字列とAPIルートの混入検査を追加。
- PHP構文、Node試験3/3合格。認証済みブラウザで既存下書き1件と公開記事1件のWordPressプレビュー遷移、タイトル・本文一致、画像表示、ローダー完了を実確認。未ログイン403、チケットなし400、未知チケット404、別記事ID流用404、異なるOrigin403。応答はprivate no-store/noindex/no-referrer。計測通信要求0。ユーザー自身もプレビュー動作を確認できたと報告（2026-12-10）。既存投稿の変更はなし。
- 実操作: Localでshin-pfを起動し、移行worktreeで上記dev:localコマンドを実行、WP編集画面のプレビューを開く。15分経過したらWPから再度開く。チケットURLは一時的な秘密として外部共有しない。Localプラグインの再導入は上記installer、撤去は対象ファイルのみ。外部公開には導入しない。実際の自動保存リビジョン反映は未検証。新しい公開ビルドの漏洩防止監査も最終結果未確認。候補Workerのデプロイ・本番変更なし。

### 2026-12-10: 自動保存、ランキング、通知、公開分離

- 前回の一括ビルド（publish-20261210T045347799662Z）はAstro 5分46秒で終了0。後処理、39/12公開ID・77 sitemap URL・78 HTML、公開物へのプレビュー実装/秘密値混入なし、静的監査、変換、ZIP、フォーム、プレビュー、CLI、Wrangler dry-runすべて合格。実デプロイはしていない。
- `scripts/test-local-preview-wp.php` をWP CLI --skip-themes eval-fileで実行。Local専用プラグインと実CPTを使用して一時非公開投稿・WordPressのwp_create_post_autosaveでリビジョン生成、本人の自動保存本文の反映、元投稿不変、匿名拒否、試験記事の完全削除まで7項目合格。実既存記事・公開記事は編集していない（管理画面のクリックによる編集中の再現ではなくWPの実APIによる統合試験）。
- GA4人気記事は移行モードのみwww/apexの正確な記事パスを集計、末尾スラッシュ差を統合、公開IDのみに絞って上位5件、静的build1回のキャッシュ。従来モードは保持。Node模擬4/4と実API試験5/5合格、公開39、GA行35、www399PV・apex0PV、上位5 ID/PV=1216/87,2434/56,1024/46,2641/38,2258/20。本番ドメイン以外を除外。ランキング更新は公開ビルド時。本番GTM/AdSenseの実計測は切替後確認。
- 配送監視を15分Cronで実装、D1の未処理/失敗/不明/識別子欠落を監視し、Cloudflare Email Serviceの認証済み管理者宛の集計通知のみ（SMTP2GOから独立、顧客への再送なし）。模擬10/10合格。既存業務メールの転送ルール・認証済み受信先一致とrouting enabled/readyを読み取り確認。Cloudflare CLIの管理者宛試験メール1通（件名 UCHIWA contact monitor QA (test only)）がGmail INBOXに到達。候補D1の0002 migration成功。候補設定をprivate領域にバックアップしCronと送信制限bindingを追加、候補ガード合格。実Cronの障害発生時の送信は未試験、復旧手動記録・保管期限は未確定。本番/DNS/メール転送変更なし。
- 本番専用build:production-local、dist-production、個別manifest/entry、production markerを追加。候補計測タグOFF、本番GTM/AdSenseのみON、Vercel Analyticsなし。旧URL /web-tips/1970/ → /web-tips/1582/ 308をWorkerと静的redirectで維持（正規URLへ直接）。経路試験3/3。本番専用テンプレートはroutes/D1/Secretなし、CONTACT_ENABLED=0、workers.dev/preview無効。設定ガード14/14。実本番ビルド・Wrangler dry-runは未完、実配信は未承認。無料枠・切り戻し手順をworker/READMEに記載。候補の実デプロイを一括コマンドで検証する次段階へ進む。

### 2026-12-10: 一括公開と本番ローカル検証・DNS保全

- 移行コミット6a0ee4eから `python -B scripts/publish-candidate.py --deploy` を初めて完全実行し終了0。publish-20261210T051516803604Zに全ログ、直前deployment、version記録。候補版411eec04-a0a1-4223-be94-62172a49e681、前版569bcfc4-2eeb-4db1-8f46-8d706361c2a0。Cron */15 * * * * とCONTACT_MONITOR_EMAIL bindingのdeployログ確認。実Cronの発火・実障害時の送信は未確認。D1受付1件、両API受理、要確認0、顧客メール再送なし。
- 候補9380ファイル、78 HTML、902,335,648 bytes、公開記事39・実績12・サイトマップ77、生成URL9000、参照CMSメディア70、分割ZIP1。静的監査、変換4/4、ZIP、問い合わせ8/8、プレビュー3/3、経路3/3、ランキング4/4（実GAは別途5/5）、監視10/10、運用CLI3/3、dry-run、実deploy、実smoke、ブラウザQAすべて合格。77/77 HTTP200、認証拒否、preview/API404、旧URL308、contact/config200、ZIP全バイト/HEAD/Range、検索6/6、ランキング5、CMS/追跡要求0。実送受信正常系は以前のユーザー試験で確認済み。
- 分離した本番用build:production-localが終了0（Astro 44.40秒）、dist-production 9380ファイル・78 HTML・902,402,605 bytes、39/12公開ID・77 URL、GTM/AdSenseタグ維持とVercel/候補タグ/プレビュー混入なし。旧CMS/Local参照0、欠落0、25MiB超0、ZIP完全SHA/HEAD/Range合格。check-production-config.py --dry-run終了0、独自ドメイン・D1・メールなしの安全なテンプレートで予行演習のみ。本番には配信していない。候補と本番の各53ランキング表示HTMLの5記事IDが実GAの集計結果と順序まで一致。ログ・監査はbackups/local-cms-ops/production-qa-20261210。
- Cloudflare公式DNSレコードエクスポートのHTTP200応答を取得し、BINDファイルをGit除外領域 `backups/local-cms-ops/dns-rollback-20261210.txt` に保全（2943 bytes、22レコード、SHA-256 a18f1a90d44061379330273493deb4686b3c052d582a18cf709ddb9b442c9b3b）。元のブラウザダウンロード先を確認できなかったため、同じエクスポートの捕捉済み応答本文から保存・再読取一致を確認した。wwwのCNAMEはVercel。旧CMSとnakamura-dev、unitygame、ワイルドカードのAが同じ接続先。ml/mmのMXはロリポップ、apexのMXはCloudflare。これら別サービスの利用実態・保全・移行/廃止承認はロリポップ解約前の必須条件。DNS変更なし。
- `scripts/verify-candidate-offline.py` を追加。shin-pfのnginx/MySQLポート10107/10108停止とLocal GraphQLの停止を前後で確認、候補smoke/ブラウザQA/D1集計を読取のみ実行する。現在Local稼働中に停止前提を拒否することを確認。ユーザーPCでは別の作業も進行中のため、勝手にLocalやPC全体を終了しない。実停止試験はユーザーの協力が必要。PC完全停止状態は別端末から候補閲覧する。フォーム試験再送は必要時のみ指定テスト宛先で実施。
- 残る前提：本番専用D1/Turnstile/Secret/監視設定、実Cron正常/異常系、手動復旧記録と保持期限、SMTP2GOの実利用量、Local停止と別端末確認、別サブドメイン/メール/旧契約棚卸し。明示承認前にmaster統合・GitHub push・本番配信・DNS変更・解約を行わない。

### 2026-12-10: Local実停止試験合格

- ユーザーがshin-pfのStop siteを実行。nginx/MySQLの10107/10108へのTCP接続不可とLISTENなしを確認。Local router自体は稼働し、GET /graphqlがLocal固有の502 HTML、POSTがnginxの405 HTMLを返した。初回の停止ガードはPOST405を拒否したため、両方のエラーとLocal固有のGETエラー画面の組合せを認めるよう修正。汎用OSErrorを停止成功扱いしない。
- `python -B scripts/verify-candidate-offline.py` 終了0。停止状態を試験前後に検査。候補版411eec04-a0a1-4223-be94-62172a49e681で全77 URL HTTP200、認証拒否、プレビュー/API404、旧記事308、問い合わせconfig200、サンプル画像/CSS完全SHA、ZIP27,732,558バイト完全SHA/HEAD/Range合格。ブラウザ検索6/6、39件全文index、ランキング5、ページ送り正常、旧/Local CMS要求0、計測要求0。D1総受付1、API両受理1、要確認0。新規フォーム送信・メール再送は行わず、実配送は以前の試験結果を保持。
- Local停止中もクラウド配信は独立動作。PC自体の電源断・別端末試験は未実施。Localはユーザーが停止した状態を維持し、勝手に起動しない。本番/DNS/master変更なし。

### 2026-12-10: 本番専用設定・復旧記録の統合

- 前段階で本番専用D1をAPACヒントで作成（候補から分離）、0001〜0003の実migration成功、受付0・未解決0。www専用managed Turnstileを作成しDPAPI保管。実siteverifyの意図的な無効tokenはinvalid-input-response、secret拒否なし。実チャレンジの成功は切替後試験。本番用SMTP2GO送信専用キーを新規作成し、保存済み鍵と作成画面の一致を照合後、/email/sendのみ許可で正式登録（登録API status OK）。秘密値はGit・dist・チャットに出していない。
- 本番SMTP2GOキーによる管理者宛1通の直接送信試験は応答不明。Gmail該当0、SMTP2GO Activityの該当件名なし（全5通表示）。再送せずprivate領域に試行マーカーを保全。送信を伴わない空payloadのAPI応答403 INVALID_IN_PAYLOADを確認したが、実配送は合格扱いにしない。既存候補の送信機能・メール設定は変更なし。
- `scripts/prepare-production-config.py` が本番専用DB・sitekey・監視先の非公開設定を生成。候補資源との混用拒否、フォーム/監視無効、Cron/routeなし、workers.dev/preview false。試験13/13、現設定・既存distを用いたdry-run合格。本番Workerの初回リモート作成・Secret登録・ドメイン割当は未実施。初回uploadの制約、明示承認後の安全なsecret注入をREADMEに記載。
- 追記専用復旧イベント0003を候補にも適用し、両DBの読取集計合格（候補1件・要確認0、本番0件）。監視に有効な復旧イベントの判定を追加、個別のadmin/reply、元状態不変、reopen、欠落schema停止を回帰検証12/12。復旧CLI11/11。draftはprivate領域にのみ作成、実適用は管理者の確認を要する。候補の公開Workerは旧版維持（Local停止中のためfresh build付き再公開を行わない）。本番前に実Cron・障害経路確認、保持期間決定、実配送確認を行う。
- SMTP2GO実利用は試験前5/1000通、残995、2027-01-09リセット、実アカウント情報で支払い失敗なし・downgrade予約なし。旧DNS/HTTP棚卸しは `docs/legacy-host-inventory-20261210.md` に記録。unitygame HTTP/HTTPS200、nakamura-dev403、ml/mmのMX残存、ワイルドカード用途未確認。契約管理画面の全量棚卸しと別サービスの移行/廃止判断が残る。
- 本番DNS・Vercel・master・GitHub・ロリポップ契約は変更なし。Local停止維持。次の合格条件は本番専用キーの配送結果確定、候補新監視のfresh build/実Cron、独立した非公開Workerの作成・Secret登録承認、本番切替承認、旧サービス保全。保存期間の提案は解決済み1年/未解決は解決まで、未承認のため削除しない。

### 2026-12-10: 最新候補の再公開と監視確認

- 前回の本番送信キー照合で登録応答のキーを別のDPAPI暗号化ファイル（Git除外の production-smtp2go-registered.dpapi）に保全し、管理者宛の別件試験1通のみ実施したがHTTP400、詳細コード不明。前回の送信不明も未解決。追加の認証診断はツール安全性チェックで実行できなかったため、再試行・自動再送・本番フォーム有効化を行わない。配送成功扱いしない。
- ユーザーがshin-pfを起動。Local GraphQL接続、移行コミット00dcc46 clean、master/origin/master c8a5f56を確認。publish-candidate.py --deployを完全実行、終了0。ログはbackups/local-cms-ops/publish-20261210T080828317913Z、最新版5041c23e-c087-4970-89fa-0de997ae8769（17:13 JST）、前版411eec04-a0a1-4223-be94-62172a49e681。公開39/12、77 sitemap、78 HTML、公開物/秘密/計測監査、全回帰試験・dry-run・公開後smoke・ブラウザQA合格。77/77 HTTP200、認証拒否、preview/API404、旧URL308、ZIP SHA/HEAD/Range、検索6/6、ランキング5、旧CMS/計測要求0。候補D1受付1・未解決0、本番D1受付0・未解決0。新規問い合わせ送信なし。
- 旧版のCloudflare管理画面Cron履歴（UTC 05:45:50〜08:00:50、JST 14:45:50〜17:00:50）直近10/10成功、CPU0.559〜2.016ms。15分間隔でLocal停止中にも動作。新しい候補版のCron実行履歴は確認時点で未掲載、旧版実績を新版実績と混同しない。
- 実Miniflare/Workers runtimeと隔離D1（永続化なし）による監視統合試験6段階合格。初回はMiniflareの新APIに旧形式を渡し構成エラー、公式同梱のconvertV4MiniflareOptionsで修正し再実行合格。正常、障害、重複抑制、片側復旧、両側復旧、reopen、元の受付状態不変を検証。模擬メールのみ、実D1/メールに変更なし。再現用scripts/test-contact-monitor-runtime.mjsを追加し、次回候補公開の回帰検査へ組み込む。新しいスクリプト単体合格（一括公開は追加前に実施済み）。
- Localはユーザー起動状態を維持。本番Worker作成・secret登録・DNS・Vercel・master・GitHub・契約には変更なし。残作業は新版実Cron・実障害時通知、本番メール配送確認、保存方針、非公開本番Workerの初回作成承認・秘密登録、本番切替承認、旧サービス保全/解約判断。

### 2026-12-10: 新版Cron実行と本番一括preflight

- 候補版5041c23eの公開後、17:15:50 JSTのCron実行成功をCloudflare管理画面で確認（CPU4.014ms）。候補D1受付1・未解決0、本番0。正常時の実Cron合格であり、障害時の実通知送信は未試験。
- 本番SMTP2GOの2件の管理者試験はGmail受信0・Activity全5件中該当0を再確認。15:48:25 JSTの結果不明、15:56:42 JSTのHTTP400は原因未確定、追加送信なし。公式のAPI応答コード資料（https://developers.smtp2go.com/docs/response-codes）を確認。提供元照会用英語ドラフトはGit除外領域backups/local-cms-ops/smtp2go-support-draft-20261210.mdに作成、未送信。秘密値・私的宛先を含まない。
- `scripts/preflight-production.py --fresh` を追加（4a8dc00）し、cleanな移行ブランチで実行、終了0。ログbackups/local-cms-ops/production-preflight-20261210T082051240512Z。最新Local公開39/12、77 sitemap、78 HTML、9380ファイル、902398994 bytes。静的監査、ZIP、問い合わせ、プレビュー、経路、ランキング、監視、隔離Workers/D1、設定/復旧試験、無効本番設定dry-runがすべて合格。全成果物SHA-256 1807c9001f025d26fc0d00a3f290fef709d29ea37bc7ea5026b0f62b7e57e55d、manifest SHA-256 caf2b3985c5eeda2fa677163813ab7f524f7e65e66b13c9a3550b4e95c2f0bec。証跡はpreflight.json。ソースcommit・Local公開ID前後一致を確認。ready_to_switch=false、実公開・メール送信・秘密登録なし。
- 次の明示判断はSMTP2GOへの照会送信と非公開本番Worker初回作成の承認。実配送確認、保持期間決定、実障害通知、独自ドメイン切替承認は別のゲート。既存候補キーの本番流用やメール機能を欠いたままの切替は行わない。Local起動維持。本番サイト・DNS・master・契約変更なし。

### 2026-12-10: 本番キーのブラウザ実送信試験準備

- SMTP2GOサポートへの照会はユーザーがメール認証し正式受付を確認。非公開本番Worker初回作成成功、版4c20b475-b75f-4143-a33a-07591a49e9c7。独自ドメイン・workers.dev・preview URL・フォーム・監視は無効、secret未登録。
- ユーザー承認により、PCからの直接API試験と同じ登録済み本番SMTP2GOキーを使用する専用ブラウザQA Workerを別に作成。uchiwa-production-mail-qa.uchiwa-design.workers.dev、既存候補と同じBasic認証・noindex/no-store、専用D1（APAC、0001〜0003適用）、専用managed Turnstile（QAホストのみ）、固定管理者/テスト宛先、1受付/UTC日、期限2026-12-11 08:44:19 UTC（17:44:19 JST）、期限後は503。routes・preview URL・Cronなし。既存候補・本番WorkerおよびDNSは変更しない。
- QA版803faaf1-d705-46cf-876c-0ef7bb8fef0bのデプロイ後、正式登録済み本番SMTP2GOキーとQA専用Turnstileの秘密をQA Workerのみに登録（版07a18272-93ed-454a-8a92-dfab11b6c3fd）。秘密値は出力せず、Git除外設定とDPAPI保管。qaAllowedテスト2/2、認証なし401、認証ありサイト/フォーム200、config200かつ専用sitekey一致、noindex/no-store、preview404、専用D1受付0を確認。
- ユーザーは専用QAの/contact/で従来の検証用メールアドレスを入力して1回だけ送信し、通知・自動返信を確認する。実配送はまだ未検証。成功すればPC直接試験とWorker経由の差を切り分けられる。失敗時は再送せず、D1とActivityを照合。本試験後はQAを停止し、不要なQA用秘密・Widget・DBは結果保全と確認のうえ整理する。既存本番の切替はまだ行わない。

### 2026-12-10: 本番キーの実ブラウザQA結果・サポート回答

- 専用QA D1の対象名・UUID・有効期限を照合後、読取専用SQLで2026-12-10T08:51:14.518Z（17:51:14 JST）の新規受付1件を確認。admin_state=uncertain、reply_state=uncertain、両provider IDなし。フォームの入力・Turnstile・受付保存は通過したが両配送は未確認。新規受付0の準備時点から1件へ増加した。再送なし。ユーザーからの受信報告はまだ確認していない。
- 17:59 JST頃のSMTP2GO Activityは全5件のまま（午前の候補フォーム2件と既存3件）。今回の本番キーQAに対応する新規記録なし。接続済み管理者Gmailの該当通知は午前の候補試験のみ、今回の受信なし。自動返信先は別アカウントの可能性があり接続済みGmailだけで未着断定しない。Activityの不在も未送信の確証にはしない。
- サポートチケット #424682 に08:43:01 UTC（17:43:01 JST）返信あり。request_IDと接続元IPを求めている。過去の直接試験のrequest_IDは未取得、今回もuncertain時にHTTP status/error/request_IDを保存しない実装のため遡及取得不可。Cloudflare実Workerの送信元IPも未確認。推測で提出しない。追加照会は同じチケットへ、送信は別途判断。
- 実公開ブラウザ経由でも本番キーを用いた配送の成功は確認できなかった。今回のSMTP2GO応答がHTTP400だったかも不明であり、前回の400と同一原因とは断定しない。既存候補キーの午前の成功とは区別する。候補D1受付1・未解決0、本番D1受付0・未解決0、元master/origin/master c8a5f56。新規メール送信・クラウド設定・DNS・本番切替なし。
- 次の工程はサポートへの今回の追加結果の共有と、必要なら秘密・本文・宛先を記録しない診断強化の隔離試験（既存受付を再送しない、別の実送信は承認後）。専用QAは1受付/UTC日の制限と既存期限を維持。本番フォーム/監視は無効、secret未登録、ready_to_switch=false。QAの削除・延長・本番公開は行わない。

### 2026-12-10: 成功候補と本番キーQAの差分調査

- ユーザーは通知・自動返信とも未受信、2回目のフォーム操作で日次受付制限表示と緑色受付表示が同時に出たと報告。追加報告は既存サポート #424682 へ返信送信済み（Gmail sent ID 1a25f32079d7ee80）。その後、ユーザー指示によりサポート回答待ちより実環境差分の特定を優先。
- candidate/QAのprivate configはメールFrom/To/Reply-To/TEST_EMAIL/有効化・asset routing・認証hashが一致。DB、Worker/hostname、Turnstile、監視、日次上限、期限が異なる。git 1a70540..0971d15では共有送信処理・テンプレート・フォームの差分なし、QA専用entryのみ追加。D1の非PII集計では両方固定返信先、会社名空、氏名/カナ長一致、本文長のみ10対7文字（30対21バイト）。同一の入力本文だったとは断定しない。
- SMTP2GO管理画面を読取比較。両キーとも選択済み権限 /email/send のみ、status Allowed、既定rate limit Unlimited。キー自体の値は出力/取得しない。UIの設定差は未発見。以前の作成画面の生成値と正式登録応答値の不一致、実Workerの秘密の一致未証明、provider応答未保存が残る。401/403/400/transport等の実結果なしに鍵不良と断定しない。Cloudflare履歴tracesの追加確認は所有ブラウザタブ終了により未実施。
- 新規 contact-diagnostics.mjs と0004 migrationをローカル実装。専用QA entryのみ診断を強制有効にし、receiptごと・メール片側ごとにHTTP status、固定allowlist error code、UUID形式request_id、限定field名、response/invalid_json/transport/timeoutを私的D1へ記録。生の本文・応答・secret・宛先・例外メッセージは保存しない。未知コードOTHER、非UUID識別子非保存。診断テーブル障害でも既存受付結果を保持、再送しない。クラウドDB migration・デプロイは未実施。
- contact.astroのhidden CSS競合、acceptedの表示と再送防止を修正。成功後はフォームを非表示、エラーを消去し、202は配送確認中のメッセージのみ表示、Turnstile reset/errorで成功表示を上書きしない。429は成功枠を隠す。Node回帰25/25、build:local終了0（最後の小修正前にbuild開始したため最新成果物とは扱わない）、生成済みHTML/CSSに最新source scriptを組み合わせた完全通信遮断のブラウザQA 200/202/429の3/3合格。次回fresh build後にcompiled版のQAを実行必須。候補一括公開にもUI回帰検査追加。
- 次の切り分け: 最新成果物の再build、同じ専用QAのみ0004適用・診断有効版のデプロイ。既存の1受付/UTC日と期限を保持し、追加実送信の前に条件を確認。まず現在のキーと新診断で具体的なprovider応答取得。その後必要なら同一QA構成・同じ固定テスト内容でキー登録のみ変更し比較。既存候補キーを本番に流用しない。現時点で原因未確定、本番切替不可、既存クラウド設定・DNS・masterを変更しない。

### 2026-12-10: 専用QAへの診断版反映・実キー形式検査

- ユーザー承認により差分調査を継続。fb45760からfresh build:local終了0、compiled HTML/CSS/最新scriptで模擬ブラウザ200/202/429すべて合格。公開39記事/12実績、77 sitemap/78 HTML、9380ファイル/902330535 bytes、参照CMSメディア70、分割ZIP1、旧CMS参照/欠落/25MiB超0、候補計測・秘密混入監査合格。ログはprivate ops/mail-qa-diagnostics-build-20261210.log。
- SMTP2GO公式 https://developers.smtp2go.com/docs/getting-started のキー形式（api- + 32 generated characters）を参考に、QAの認証済みconfig取得成功時だけ、実bindingが文書化された形式に合うかをbooleanとしてD1のcontact_qa_key_formatに保存。キー自体、長さ、断片、hashは出力/保存しない。公開レスポンスは従来どおり。形式適合は認証・登録値一致・配送成功の証明ではない。3914c87、Node回帰26/26。
- 専用QA設定/期限/DB UUID照合、dry-run成功。Wranglerの相対outdirが作業ツリー内に生成されたため初回deployガードで停止（クラウドdeploy未実行）。自分で作ったbundleだけをGit除外のprivate opsへ移動しcleanを再確認。QA DBの0004のみ適用成功。両診断テーブル確認、従来受付1件・両uncertainのまま。candidate/production DBには0004未適用。
- QA版29c28f10-7ec5-4caa-b1e0-600baeafaefb公開成功、以前のQA版07a18272-93ed-454a-8a92-dfab11b6c3fdを保全。匿名401、認証済み200、config200、preview404、noindex/no-store、secret名2件確認。09:24:53.787 UTC（18:24:53 JST）に実bindingのdocumented_format=1を確認。診断機能は実メール未試験。既存QA受付1、両uncertain、配送診断0。候補受付1/未解決0、本番受付0/未解決0、master/origin/master c8a5f56。
- QAの12月10日UTC受付枠は消費済み。制限と既存期限を変更しない場合、次の新規試験は12月11日09:00〜17:44:19 JSTの範囲内。既存受付を再送せず、固定テスト内容・宛先を使う。現時点で診断付きの実メール送信は実施していない。キー形式不備の可能性は除外したが、登録値一致、provider response、原因特定、同一環境でのキー比較と配送成功は未完。本番・候補Workerの再配信、キー再登録、DNS切替なし。

### 2026-12-10: 専用QAの受付上限引き上げ

- ユーザー指示により専用QAのみ日次全体および固定宛先別を10件/UTC日へ変更（最大20通/日）。既存受付の削除・リセットなし、既存受付の自動再送なし。候補・本番の宛先別2件制限は維持。認証、固定宛先、Turnstile、診断、DB、キー、公開期限2026-12-11 17:44:19 JSTは変更しない。設定旧版はprivate opsへ保全。
- コミット42e8c50、回帰27/27、同一固定宛先の並列10件受付・11件目拒否・別宛先拒否・重複送信防止・他環境の宛先別制限維持を模擬試験で確認。専用QA dry-run/deploy成功、版60871dfb-c852-40ff-b602-6661fd65a21f。認証・config・noindex/no-store・preview404の公開smoke合格。実D1の本日使用1件、残9件。今回の変更で新規メール送信なし。次は同じ内容の新規試験を1回実施し、診断と実受信を照合する。

### 2026-12-10: 診断付き実送信・同一入力の成功/失敗比較

- ユーザー報告: 専用QAは通知・自動返信とも未着、候補は両方受信。実D1照合で候補の18:33:33 JST受付（09:33:33.002Z）両submitted/両provider IDあり、候補計2件・未解決0。QAの18:37:44 JST受付（09:37:44.701Z）両uncertain。新規診断はadmin/replyともphase=response、HTTP400、API_EXCEPTION、field_nameなし。request_idはadmin aea5f49a-fc29-4296-9e55-7879638d28a0、reply 2585e02b-93bc-4c29-a6c3-0931f7c90c57。QA計2件、残8件/UTC日。既存受付の再送なし。
- 2環境の保存済みpayload_hashをローカルメモリ内で比較し一致booleanのみ出力。候補18:33:33成功受付とQA17:51:14失敗受付の正規化フォーム入力は完全一致。QA18:37:44の診断付き入力は一致しない（本文長11文字対7文字）。受付IDに由来するX-Contact-Referenceは個別で異なる。入力内容やハッシュ自体は記録しない。WorkerからSMTP2GOのHTTP応答を受信しているため当該試験での通信タイムアウトではない。公式response-codesではAPI_EXCEPTIONは一般的なエラーであり、具体的な原因やキー無効は確定できない。今回の詳細error文は保存されていない。
- 次のA/B試験は同一の専用QA版・DB・Turnstile・宛先・入力内容を固定し、QAのSMTP2GO_API_KEYのみ既存成功キーへ一時変更する。秘密値は管理者がSMTP2GOとCloudflareの正式管理画面間で直接扱い、チャットへ出さない。候補・非公開本番Workerのキーや設定は変更しない。元の本番キーを復元可能に保つ。比較試験後、必要なら本番キーをSMTP2GO管理画面から改めて正しく設定して検証する。現在はキー交換・追加メール送信・DNS変更なし。サポート返信待ちを必須としない。本番切替保留。

### 2026-12-10: 専用QAの成功キー交換試験

- サポート#424682の追加返信は接続元IPの提示依頼。ユーザー承認の下、既存キーが動作するため自環境調査を優先し、外部調査を一旦保留する旨を返信済み（Gmail送信ID 1a25fca6588c7fe8）。追加調査依頼なし。
- ユーザーがSMTP2GO管理画面の既存成功キーを専用QAのSMTP2GO_API_KEYへ設定し、送信完了と報告。Cloudflare Dashboardによる新QA版26f59401-a2ad-4c90-b477-516d8917b545（11:54:33.02034Z）を確認。20:55:15 JST（11:55:15.872Z）の新規受付でadmin/replyともHTTP200、error_codeなし、submitted、provider IDあり。管理者通知のGmail INBOX着信（11:55:17Z）も確認。自動返信の実受信はユーザー確認待ち。
- 入力ハッシュのboolean比較では今回の受付は過去の4受付と一致しないため、厳密な単一変数の比較ではない。ただし前回は候補成功/QA失敗の入力一致を確認済みで、今回同じQAがキー交換後に両API受理成功。旧新キーの設定値・登録/転送過程に強く絞られるが、キー無効・登録不備・provider側のキー固有問題の区別は未確定。次は現在の本番用キーを管理画面から直接コピーしてQAに設定し、今回と同じ入力で1回確認。なお実際の本番Workerへの成功キー流用は行わない。
- QA受付3件（旧2件両uncertain保持）、残7件/UTC日。候補受付2件・未解決0、本番受付0。QAの認証・固定宛先・日次上限10・期限は維持。今回エージェントによるsecret変更、追加送信、DNS/本番設定変更なし。本番切替保留。

### 2026-12-10: 本番用キーを管理画面から直接再設定した試験

- ユーザーは20:55の既存キー試験の自動返信も実受信したと報告。続いてSMTP2GO管理画面の本番用キーをコピーし、同じ専用QAのsecretを再設定して送信完了と報告。
- QAのDashboard版1d7226e3-a332-4997-a813-58ba842bf53e（11:58:30.880371Z）を確認。20:59:47 JST（11:59:47.001Z）の受付はadmin/replyともHTTP200、error_codeなし、submitted、provider IDあり。管理者Gmail INBOX着信20:59:48 JSTを確認。今回の自動返信の実受信はユーザー確認待ち。
- 前回とのpayload_hash一致はfalse、厳密な一変数比較ではない。しかし同一QAが両キーで成功し、本番キー直接再設定後のAPI受付成功を実測。初回のキー取得・登録過程が有力原因。元の秘密値の厳密比較は未実施、過去の失敗原因の断定はしない。以前のDPAPI保管キーを未検証のまま本番に使わず、正しいキーは管理者が正式管理画面から直接本番Workerへ設定する。新規キー再発行は現時点で不要。
- QA受付4件、うち旧2件uncertain保全、残6件/UTC日。サポート保留継続、追加返信・再送なし。実本番Workerはまだ無効・secret未登録・ルートなし。自動返信実受信の確認後、本番専用secret登録を無効状態で行う工程に進む。本番ドメイン/DNSの切替は別途承認。
- ユーザーが20:59の本番用キー試験でも自動返信を実受信したと報告。管理者通知・自動返信とも実受信を確認し、隔離QAにおける本番用キーの配送合格。初回失敗の原因はキー取得・登録過程が有力だが厳密な値の比較は未実施。SMTP2GOサポートへの追加調査依頼は不要。次は正しい本番専用SMTP2GOキーを管理者が公式画面から実本番Workerへ直接登録し、本番専用Turnstile secretも登録。実本番Workerのsecret listは空、ローカル設定はフォーム/監視無効、workers.dev/preview false、route/cronなしと再確認。実本番での配送・ドメイン切替は未実施。

### 2026-12-10: 本番secret登録確認と最終preflight再開

- ユーザーが本番WorkerへSMTP2GO_API_KEY、TURNSTILE_SECRETを直接登録。Wrangler secret listで両secret_text名、Dashboard版4563094a-a65b-4df0-87e4-3a532648a80e（12:09:40.136517Z）、実version bindingのCONTACT_ENABLED=0、CONTACT_MONITOR_ENABLED=0、CONTACT_DAILY_LIMIT=10、正しいhostname、D1/監視メールbindingの存在を確認。秘密値自体は照合していない。実本番D1受付0件、未解決0件。ローカル本番configはworkers.dev/preview false、route/cronなし、フォーム/監視無効。wwwのDNS CNAMEは現行Vercelを指す。
- 3b0e4efで本番preflightに生成済み本番HTML/CSS/scriptを使った完全通信遮断contact UI回帰を追加。最新ソースからpreflight --freshを実行したが、Local GraphQLへの接続エラーでbuild前に停止。Local/nginx/mysqld/php-cgiプロセスなし、127.0.0.1:10107/10108 TCP接続不可。Localを勝手に起動・停止しない。ユーザーがshin-pfをStart siteした後に再実行する。
- CMS非依存試験を別途実行: Node 38件中37合格、GA4/Local live統合1 skip（opt-in、未実施）、Python 14+13+11=38件合格、隔離Miniflare/D1監視6段階合格（模擬メールのみ）、候補のcompiled UI 3/3合格。既存の本番dist 9380ファイル/分割ZIP1は静的構成検査合格、無効本番設定Wrangler dry-run合格。ただし旧buildの検査であり、最新本番UI/成果物の検証合格や最新デプロイとは扱わない。
- 本番D1ではQA診断専用の0004が未適用（本番診断無効）。現段階では適用しない。候補・本番・DNS/旧サービスへの追加変更、メール送信、監視有効化なし。実障害通知、最新のDNS保全/切り戻し、保持期限、PC完全停止時の別端末確認などは残る。次はLocal起動後に最新preflight、live GA4、無効本番の再配信とsecret保持確認を行う。本番切替には別途明示承認。

### 2026-12-10: 最新本番preflight・非公開本番更新・隔離実警告試験

- ユーザーがLocalを起動。GraphQL HTTP200を確認し、b56743b01fe85466e291d421682b3fcdcea41815からfresh preflight終了0。公開39記事/12実績、77 sitemap/78 HTML、9380ファイル/902403561 bytes。公開ID前後一致、静的監査/ZIP/問い合わせ/プレビュー/経路/ランキング/監視/compiled本番UI/実ローカルWorkers+D1/構成/復旧/無効本番dry-runすべて合格。別途GA4 live 5/5合格（39記事、35集計行、上位5件）。証跡private ops/production-preflight-20261210T121554362439Z。全成果物SHA-256 03ed41af18446c9587336aed3ec0f17cd169a2f12137012e3f2edcf4927549b0、manifest SHA-256 caf2b3985c5eeda2fa677163813ab7f524f7e65e66b13c9a3550b4e95c2f0bec。
- Dashboardで本番workers.dev/previewともoff・カスタムドメイン/routeなしを確認。成果物fingerprintを再照合して一致、実本番のsecret名2件・旧版4563094aの100%配信を確認した上で無効configで再deploy。WranglerのDashboard設定差分警告がPowerShellのNativeCommandErrorになりコマンド終了コード1、ログは途中で停止したが、実deployments listでは4839e7b4-9ebb-47db-b4ac-eb245f413463が100%（12:22:05.721989Z）。versions viewで全vars一致、両secret_text保持、専用D1 UUID一致、監視メールbindingの宛先一致、ASSETS存在を確認。secret list再確認、実本番D1受付0。再deployは行わない。設定上送信/監視/Cron/route無効のまま、現行wwwはVercel CNAMEのまま・HTTP200・新環境markerなし。実secret値の照合/本番ホスト実配送はまだ行っていない。
- 実警告試験は本番や候補のDBを使わず、既存mail QAの4受付（2件両uncertain、2件両submitted）を対象に320bcfeで認証・Origin・期限・固定DB・固定宛先・通常フォーム無効・一度限りの監視呼出しを準備。ローカル模擬単体合格、最初のdry-runのPowerShell引数組み立て失敗をPython subprocessで修正してdry-run終了0。QA baseline 1d7226e3を確認して一時版e2b4fe8d-843f-4358-a7ee-c1ef50004360へ反映。全vars/専用D1/検証済み宛先binding照合済み。未認証GET401・認証GET404を確認後に1回だけPOST、非JSON応答のため試験失敗/HTTP statusの記録不足。原因未特定。再送なし、attempt marker保全。QA monitor_stateのlast_attempt_at/last_success_atはnull、受付4件/uncertain 2件不変、Gmailで新規監視通知なし。警告メール送信成功とは扱わない。
- QA rollback実行、旧版1d7226e3-a332-4997-a813-58ba842bf53eが100%（12:30:34.3913Z）に復元。直後smokeの/contact/404は再度読取確認で解消し、認証・フォーム・config・preview404・noindex/no-store合格。元の本番用キーを含むQA版を保持。QA一時版は無効。テスト用POSTの診断を改善（HTTP status/content-typeだけ、raw body非出力）。次に実監視の原因を調査し、必要なら実scheduled handlerにより検証する。今回の試験を自動で再試行しない。
- 本番切替は未承認、現時点ready_to_switch=false。最新DNS保全、実警告通知、保存期間、PC完全停止状態の別端末確認、旧契約棚卸し、切替後の実本番フォーム/Turnstile/GA4/通知確認、明示承認が残る。Localは起動状態を維持。master/origin/masterとVercel/ロリポップ契約は変更しない。

### 2026-12-10: 隔離QAでの障害監視実通知成功

- 前回一時版の公開から切り戻しまで約15秒、認証GET404は旧版と区別不能、直後の復元smokeも一時404。デプロイの伝播/準備確認不足が有力原因だが前回POSTのHTTP status未記録のため断定しない。前回の送信試行/成功時刻はnull、4受付（2件uncertain、2件submitted）は保持。
- b6f287fで認証済みの新版固有readiness（GET、読取専用、DB4件/未解決2件/未試行/メールbinding存在）を2回連続確認し、専用JSONマーカーとOriginが一致したPOSTだけを許可。従来の試行マーカーは保全。別試験マーカーを排他的に生成し自動再送なし。監視/QA関連16/16合格、dry-run合格。一時版90cb64b7-4c91-4c4a-8ac2-7c7c87fcd098へ反映・実bindings照合後、Pythonクライアントの既存構文ミスで送信前に停止。旧版復元とsmoke成功、v2試行マーカーなし、D1未試行を確認。8aca67cで修正、AST構文検査合格。
- 既に検証済みの同じ一時版を100%再有効化。readiness HTTP200×2、新規POST1回、HTTP200/JSON/status=sent/total=2。D1 last_attempt_at=last_success_at=1796906274339、fingerprintあり。Gmailで21:37:54 JST（12:37:54 UTC）に実警告メール受信（ID 1a25ff5eb743bd5a、件名 [Contact monitor] Delivery review required）。要確認受付2、管理者通知/自動返信の送信結果不明2/2、他カテゴリ0、個人情報なし、自動再送なしの文言を確認。実Cloudflare Email Service binding・監視本体・D1・受信の全経路合格。HTTPから監視本体を起動した隔離試験であり、本番Cron実発火/本番ホストでの受信確認とは区別。
- 一時版を元のQA版1d7226e3-a332-4997-a813-58ba842bf53eへ復元し、認証・フォーム200/config200・preview404・noindex/no-storeのsmoke合格。QA受付4件/uncertain2件不変、候補受付2件・未解決0、本番受付0、本番版4839e7b4不変。問い合わせ再送なし、本番・DNS・旧サービス変更なし。
- 残る切替条件: 保存期間決定、DNSの直前バックアップと切り戻し手順、PC完全停止時の別端末確認、切替承認、本番ホストの実Turnstile・配送・Cron/GA4/SEO動作確認。旧サービス棚卸しと解約は別工程。ready_to_switch=false。

### 2026-12-10: DNS再保全と切替手順の整備

- ユーザー指示で切替前準備を継続。公式Cloudflare DashboardのBIND export HTTP200をprivate ops/dns-rollback-20261210-2143.txt（2943 bytes、SHA-256 6ffbdffe58c8c68ac811c5d2e38e07b65c04a62b1192843c15291e5cd6875414）へ保存。22非コメント行（SOA含む）、cf-proxiedタグ9行、前回とSOA以外完全一致。wwwの旧Vercel CNAME・TTL=1(自動)・DNS-onlyを保全。apex・メール・その他のレコード変更なし。実切替直前にも再取得する。
- 本番Worker現行版4839e7b4、secret名2件、D1受付0、無効設定一致を再確認。b56743bからの差分は隔離監視QA用コード・文書のみ。scripts/prepare-production-cutover.pyを追加、現行の無効configを保持し、フォームのみ有効・経路/Cronなしの準備draftとwww custom domainのみ・フォーム/監視有効・15分Cronのlive draftを別々のGit除外領域に生成。Python構文検査および両draftのWrangler dry-run合格。いずれも実配信・有効化していない。
- docs/production-cutover-20261210.mdに承認境界、wwwだけの段階的切替、TLS/フォーム/全URL/SEO/GA4/監視の確認、旧CNAMEのみ復元する手順を記載。公式Custom Domain、DNS import/export、Cron、rollback文書を確認。旧Vercel/旧CMS/CF7を維持し、全ゾーン一括importは行わない。
- 保存方針は未承認の提案: 対応完了後1年目安、未対応/配送不明/業務上保持が必要なものは別途判断。D1は業務上の対応完了日を持たないため配送成功のみで削除判定しない。月次読取レビューと初回削除前の別途検証、バックアップ/メールボックス/委託先の保持整理が必要。自動削除は未実装、無断削除なし。
- 既存Policy.astroの窓口メールの綴り誤りを発見（deisgn→design）。公開前修正と再ビルドが必要。保存方針と公開文言はユーザー決定待ち。PC完全停止での別端末試験は未実施（Local単独停止合格済み）。本番切替承認・切替後検証・旧契約棚卸しは残る。master/origin/master、DNS、本番配信状態を変更しない。ready_to_switch=false。

### 2026-12-10: 保存方針の確定

- ユーザー承認「お問い合わせデータの保存方針はOKですよ」。対応完了後1年目安、未対応/配送結果不明は解決まで、業務上必要な記録は個別判断、月1回の手動レビューを確定。自動削除は未実装であり、削除や再送を実施しない。対応完了日は配送状態と区別する。
- Policy.astroの受付項目を実装に合わせ、Cloudflare/SMTP2GOの利用と受付データの保持方針を明示し、窓口メールの誤記を修正。切替手順を承認済み方針に更新し、production preflightにcompiled policyの検査を追加。メールボックス/委託先/バックアップの保存条件は別途整理。公開切替や旧環境廃止の承認とは区別する。
- 2dbd42d12dad245d20329dc4bac4b9da14946a1eのclean worktreeでfresh preflight全工程合格。証跡 private ops/production-preflight-20261210T125921829732Z/preflight.json。公開39記事/12実績、77 sitemap、78 HTML、9380ファイル、902406937 bytes。compiled policy PASS、全成果物SHA-256 effaaee79c2c2b9ca8d500e3dfa00d19e0923f531fdc6727dfd4ca58917c3643、ZIP manifest SHA-256 caf2b3985c5eeda2fa677163813ab7f524f7e65e66b13c9a3550b4e95c2f0bec。静的監査・ダウンロード・フォーム/UI・Localプレビュー・経路・GA4ランキング・監視/復旧・設定・無効本番dry-run合格。
- 成果物/manifest SHA・無効config完全一致・旧版4839e7b4実bindingsを再照合し、本番非公開Workerのみ更新。Wrangler exit 0、最新version 28ac749e-f214-45a0-a49a-f590caa1775e（2026-12-10T13:04:51.931441Z、100%）。実plain_text vars、本番D1、ASSETS、監視binding、secret名2つ一致（秘密値は未照合）。private ops/production-disabled-policy-refresh-20261210.log。workers.dev HTTP404、本番D1受付0、www HTTP200・production markerなし・旧Vercel CNAME一致。master/origin/master c8a5f56不変。DNS変更・送信・監視有効化・旧環境停止なし。ready_to_switch=false。次はPC完全停止時の独立端末確認、直前DNS再保全と切替明示承認。月次手動レビュー/対応完了記録の具体運用、初回削除の安全確認、旧サービス棚卸しを継続する。
### 2026-12-10: PC完全停止試験の延期

- ユーザー指示「PC完全停止時の動作確認は後回しで良いです」。PC完全停止・独立端末試験は未実施として後工程に移す。Local単独停止試験合格の証跡は維持し、旧環境の廃止前までに完全停止試験を実施する方針。PCやLocal、別作業中のアプリは操作しない。切替直前の準備・読み取り確認を先行する。延期はwww本番切替の承認ではないため、別途明示承認までDNS/公開経路/フォーム/監視設定は変更しない。
- 最新preflightのビルド関連ソース差分なし、dist/ZIP manifest fingerprint一致、無効config一致、既存DNS保全SHA一致。実本番版28ac749e 100%、vars/D1/ASSETS/監視binding名/secret名一致（秘密値未照合）、D1受付0、workers.dev HTTP404、現行www HTTPS200と旧Vercel CNAME一致。production-contact-ready/live-draftを最新成果物で再dry-runし両方合格。実デプロイなし。次はwww切替の明示承認後、実切替直前の全DNS再取得・差分照合とルート/Cron/設定の最終確認。ready_to_switch=false（未承認）。

### 2026-12-10: www本番切替・フォーム・監視稼働

- ユーザーの本番切替承認「OKです」、続行指示に基づき実施。公式BIND export dns-rollback-cutover-20261210T131201Z.txt（2943 bytes、SHA-256 6fa28fc53e59cf15d148d6a3ec3c21e63828174155c29a5e65701fdf286e61c5）をprivate opsへ保存、前回とSOA以外21行一致。非公開フォーム有効版0c0044b8-87d9-4833-9db9-b18a65d41db6を100%反映、監視無効で秘密名/D1/ASSETS一致。既存CNAME競合を確認後、wwwの旧CNAMEのみ削除し、本番Workerのwww Custom Domain登録成功。www HTTPS200、Cloudflare server、production marker確認。Vercel側の構成・旧CMS・契約は維持。
- 公開77/77 URLが200かつproduction marker、canonicalは生成HTMLと77/77一致（diverseとsearchは生成HTMLにもcanonicalなし）。sitemap/robots 200、旧URL308、存在しないURL/preview API 404、contact config 200。日本語ポリシー検査の初回失敗はHTTP charset未指定時のクライアントデコードに由来。UTF-8の本番contact HTMLと生成物の完全バイト一致、保存文言・修正アドレス確認。27,732,558 bytes ZIP全量SHA/HEAD/206分割境界/416合格。実ブラウザでもポリシー表示確認。
- ユーザー報告「本番でのフォーム送信はOKでした」。本番D1受付1、管理者通知/自動返信ともsubmitted、要確認0、provider ID欠落0。SMTP2GOによる受理と受信箱実受信は区別（個別の受信箱確認未実施）。追加送信なし。live draftをdeploy、版9338c088-0d07-4321-8c84-34b67fc962fbが100%、フォーム/監視とも1、本番D1/ASSETS/監視binding/secret名一致。www HTTPS200、設定API200、workers.dev 404、apex 301旧経路維持。管理画面でEvery 15 minutes Cron登録確認、実発火履歴は未確認。隔離QAでの実障害通知受信は既に合格。本番の偽障害や再送を行わない。
- 正式worker/wrangler.production.jsoncを厳密なwwwのみのlive設定へ切替、旧無効設定をprivate ops/production-config-disabled-before-live-20261210.jsoncに保全。prepare-production-config/preflight-productionへ明示--liveを追加、従来の無効設定コマンドは設定不一致で拒否。設定単体14/14、live dry-run合格。worker/README.mdに公開済み運用の更新方法を追記。将来のdeployに旧無効設定を使用しない。
- 切替後公式BIND export dns-after-cutover-20261210T133829Z.txt（2845 bytes、SHA-256 00f26cb7e094f7a70972db473dbf162f5460e5ae1ddd18693e34ed1fad70db9b）保存。SOAを除く差分はwww旧CNAME1行の除去のみ、他20行不変。追加レコードはexportに現れていない（Custom Domainの実登録・DNS応答と別途照合）。1.1.1.1/8.8.8.8でwww A応答を確認。既存apex、メール、他サブドメインを変更していない。PC完全停止試験は延期、実Cron発火、公開ブラウザ機能/計測の詳細、旧サービスの利用確認と廃止承認は別途残る。master/origin/master、既存作業ツリー、旧契約を変更しない。

### 2026-12-11: 翌朝の本番安定性・残存依存確認

- 本番版9338c088-0d07-4321-8c84-34b67fc962fb 100%、正式live configと実vars/D1/監視binding/secret名一致（秘密値は未照合）。www HTTPS200・production marker、contact config200、workers.dev404。D1受付1、両leg submitted、要確認/識別子欠落0。受付UTC13:33:21.249に対しGmail受信箱の管理者通知13:33:22（JST22:33、同日）の到着確認。自動返信はprovider受理済みだが受信箱の個別確認なし。追加送信なし。
- Cloudflare公式Cron履歴の全5ページ45件を照合、全45件成功、初回2026-12-10 13:45:31 UTC〜最新2026-12-11 00:45:31 UTC、CPU0.818〜6.111ms。監視実行確認合格。実障害通知は前日の隔離QAで受信確認済み。
- 本番検索6/6、本文含む39記事、ランキング5件・各リンク200、2ページ目200、旧/Local CMSへのブラウザ要求0。GTMとAdSenseの読み込み要求あり（合成アクセスによる計測・広告表示を避けるためQAでは遮断）。private ops/production-feature-qa-20261211.json。PC1440x900/モバイル390x844の主要6URLずつ、計12ケースHTTP200、canvas可視、横はみ出し0、JS例外0、同一origin 4xx/5xx 0。画像の遅延読み込み・完全な視覚比較/実機操作は未完、private ops/production-browser-qa-20261211/report.json。GA4 Data API実集計（Asia/Tokyo）で切替後の12/10 23時台1PV・12/11 00時台2PV確認。wwwの同一計測プロパティ継続を支持するが広告収益・実表示は未確認。
- 解約前の残存依存: apexのHTTP/HTTPS転送はApache301、パス/クエリ保持。unitygame HTTPS200、nakamura-dev403、shin-pf403（前日200。廃止可能とは判断しない）。docs/legacy-host-inventory-20261210.mdに再確認結果とapex転送の個別承認前案、全量棚卸し手順を記載。ロリポップ公式ログイン画面を開いたが未ログインのためユーザー操作が必要。契約・DNS・旧サービスは変更しない。PC停止試験は延期のまま。

- ユーザー「ログインしました」を受け管理画面・FTP一覧を閲覧。ライト605円/月、12/11〜2027/01/10入金済み、次回自動決済2027/01/08、解除期限2027/01/07。独自ドメイン1、サブドメイン4、MySQL8.4 DB1（166MB）、Web2746.664MB/22,507ファイル・フォルダ、総2965.012MB。nakamura-dev空、rootは.htaccessのみ。旧infoメール1,579件/52.35MB、初期ドメインinfo受信無効0件、ML/MM未作成、旧Cron0、有料バックアップ未契約。Unity公開19ファイルをprivate ops `unitygame-public-backup-20261211T010000Z` に保存、FTP一覧サイズ19/19一致、15,350,724 bytes、SHA-256 manifest保全。非公開設定・完全FTP/SQL・旧メール独立アーカイブ・Unity実プレイ/移行・ドメイン更新契約確認は残る。旧環境/契約/DNS/データ変更なし。詳細と優先順はdocs/legacy-host-inventory-20261210.md。自動更新解除/廃止は別途承認。

- 最新ユーザー指示「今ロリポップ上にあるサイトデータやメールデータは基本無視して良いです」。従前の旧Web/DB・過去メール完全保全を原則省略し、取得済みWP/Unity/DNSバックアップは保持。未取得の旧データは解約後に失われ得る。現行Local CMS・Cloudflare本番・D1・現行メールは引き続き保護。apex転送、現行メール経路、旧サブドメインへの現行リンク依存、ドメイン契約を優先し、旧データの移行自体を必須としない。PC完全停止試験延期は継続。DNS変更・自動更新解除・契約解約・削除の個別承認は維持する。


## 2026-12-11: apex????????????

???????????????Apache???apex???Cloudflare Single Redirects???????????????????????????????????
- ????BIND export: `dns-before-apex-20261211T010759Z.txt`?SHA-256 `50aa6dc89345cc5370160e11dc6bf74df37762719c75303bb2bd3493a25c4b7a`?www????SOA??20????
- ??? `Apex to www - UCHIWA`?ID `9312bd2c101541d58ad04dbebf988598`?????? `(http.host eq "uchiwa-design.net")`?????? `concat("https://www.uchiwa-design.net", http.request.uri.path)`???????302???301????
- apex A?????????TTL?????????????192.0.2.0????????????????HTTP/HTTPS?6???302???301???12/12???Location?????www??5URL HTTP200?production marker???????API???
- apex robots.txt?Cloudflare Managed robots?HTTP200????cdn-cgi???????????Worker????????
- ??: private ops `apex-redirect-verification-20261211.json`?????export `dns-after-apex-20261211.txt`?SHA-256 `ab4de217fe6568949a35d4aa5c1c2002dab5fec99ffa73d62a6f983c3cec6214`??SOA?????1???1??19????apex A?????MX/TXT/???????????
- ???????export?apex A/TTL/proxy????????????????DNS?????????????????
- ?????????????DNS???????????????????????????????????????????????PC???????????????????????


## 2026-12-11: ??????DNS??????????????

- Thunderbird?????????prefs.js?????????????????account1?Gmail IMAP imap.gmail.com:993?OAuth2?????????account2?Local Folders???Gmail identity?smtp.gmail.com:465???????info identity?account1?????mail.smtp2go.com:587?STARTTLS????????????????????????????DB???????????????????Thunderbird?????SMTP????????????
- Cloudflare Email Routing??UI????info??Gmail?????1????catch-all?????1??????Activity log???????info??????????2????9??????????????????????????QA?????Gmail????12/8???info?INBOX???18????????????????????leg submitted???????????????????????????????
- ??DNS?MX3??Cloudflare???NS?brit/david.ns.cloudflare.com??????????SMTP2GO?return/tracking/DKIM CNAME3????export???DNS????apex SPF?Cloudflare include???????include?????????????????????????SPF include?????????Cloudflare include????SMTP2GO????????????DMARC?Cloudflare DKIM?????SPF include?????????????????????
- DNS????: nakamura-dev?shin-pf?unitygame??????????A 4??ml/mm?MX?TXT?2???4???apex SPF??include????????????????????????????Unity???URL???ml/mm??????????????????????Unity??????????????????????????????0????DNS?????
- Verisign??RDAP: ??2020-07-14?????2027-07-14T13:21:13Z?registrar GMO Internet Group d/b/a Onamae.com (IANA49)?Cloudflare NS??????????????????2026-06-14 JST????????????uchiwa-design.net 1???????2,327?????2025???????????????????????????????????????????????????????
- ??????????????????2027-01-08?????2027-01-07???????2026-12-11?2027-01-10????????????????????????????????????????????????????? https://support.lolipop.jp/hc/ja/articles/11663589117843 ??? https://support.lolipop.jp/hc/ja/articles/5312945214995 ?https://support.lolipop.jp/hc/ja/articles/5315244568339 ?https://lolipop.jp/manual/user/autopayment/ ???
- ?????????????????????????????????????????????????????????/?????????????????????????????DNS???????PC?????????????


## 2026-12-11: ???????????????

??????????????????????????????????????????????????????????????????????
- ????1?????uchiwa-design.net???????????2027-07-14?????????????????????????????????????????????????????
- ????: ??2020-07-14?2021-07-14 792???1????2021?1,628??2022?1,628??2023?1,944??2024?2,035??2025?2,258??2026?2,327??2026-07-15?2027-07-14????????????????????????????????????????? https://muumuu-domain.com/domain/price ? .net ?????1,848???????????????????????????2027????????????????????2,327????????
- ?????????????????????????????brit.ns.cloudflare.com / david.ns.cloudflare.com ?2??RDAP???DNS?????????????????605??2027-01-10???2027-01-08?????2027-01-07??????????????????????????????????????????????????https://lolipop.jp/service/specs/domain-free/ ?https://lolipop.jp/pricing/?????????????????????????????????????????????????????????????????
- ??????????? https://support.lolipop.jp/hc/ja/articles/11663589117843 ???????????????????????????????????????????????????????????????????????????????????????????
- 2026-12-11???: www????contact?contact/config?robots?sitemap-0?5/5?HTTP200 Cloudflare????production marker???apex HTTP/HTTPS??????????2/2?301??Location???????MX3??Cloudflare?????????????DNS/Worker/?????/?????????
- ??????????????????A4??ml/mm MX/TXT?4?????apex SPF??????include?????????????????????????????????????????????????Unity??URL??????????????????????????????????????????????PC???????????????????Thunderbird???????????????????????????????????????????
- ???????????????????????????????????????????????????????????????????????


## 2026-12-11: ?????DNS????

??????Unity?????WordPress?????????DNS?????????????????????OK???????
- ???????BIND export `dns-before-legacy-cleanup-20261211.txt`?SHA-256 9850f6795230b1ab6c7372fef15c31b98bf789c057b8a3288738113b60bf5809????apex????SOA??20??????
- Cloudflare??UI??A 4??nakamura-dev?shin-pf?unitygame??????????ml/mm MX?TXT?2????8????????apex SPF?? `include:_spf.lolipop.jp` ????? `v=spf1 include:_spf.mx.cloudflare.net ~all` ????
- ?????export `dns-after-legacy-cleanup-20261211.txt`?SHA-256 0567081bfbe212e62fa1564a2d0fa5fe69c976f0f673c12cdb2f3397010fc940??SOA??20?12????9???1???11???8??SPF??1????????????NS?apex A???MX?SMTP2GO CNAME?DKIM?DMARC???
- ?HTTP??: www????contact?contact/config?robots?sitemap-0 ?5/5 HTTP200 Cloudflare?production marker???apex HTTP/HTTPS??????????2/2 301?Location?????Cloudflare??DNS?MX3??SPF1??SMTP2GO CNAME3???????????????????Thunderbird????PC???????????????????
- ????????????????2027-01-10?????2027-01-08?????????2027-01-07?????????????????????????????????????????????????????????????????????????????????????????????????
- ??????????????Worker?Vercel?Local??????????????


## 2026-12-11: ???????????????????????

????????????????????????????????????????????????????????
- ??????????2027-01-10???????????????????????????????????????????????????????????????????????????????????
- ?????mode=upd_end&exec=2????????????????????????????????mode=account???????????? ?2027/01/10?????????????????
- ????????mode=contract???????????????????2027-01-08???????????????????????????????????????????????????????????????????
- ????????????????????2027-07-14????????????Cloudflare NS???????????????????????????????????????????????????????????????????????????
- ?????????: sitemap??77/77 URL HTTP200?Cloudflare?production marker?????5/5 URL HTTP200 Cloudflare?apex HTTP/HTTPS?6???12/12 HTTP301?Location?????Cloudflare???DNS MX3?SPF1?SMTP2GO CNAME3????????? `../local-cms-ops/final-cancellation-verification-20261211.json`???????????
- ???????7,260???605??12??????????2,327??????????????????????PC???????????????Thunderbird?????????????????????????????Vercel??????/QA??????master???push?????
- ??????????DNS?????????????????????live config?worker/README.md??????????????????????????????
