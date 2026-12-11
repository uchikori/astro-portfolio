# 旧環境整理の事前調査（2026-12-11）

本番公開・メール移行後の整理。今回の調査ではクラウドリソース、DNS、メール設定、本番データを変更していない。

## クラウド

| 対象 | 確認結果・方針 |
|---|---|
| Vercel `astro-portfolio` | 旧環境。`www.uchiwa-design.net` と `astro-portfolio-ten-blush.vercel.app` の関連付けが残る。現行の配信は Cloudflare。旧環境の切り戻し用途を終了する承認後に削除を検討する。GitHubリポジトリ自体は保持。 |
| Vercel `astro-wordpress` | ユーザー確認により今回の移行と無関係。対象外。 |
| Worker `uchiwa-site-production` | 現行本番。保持。 |
| Worker `uchiwa-contact-candidate` / 同名D1 | 候補環境。専用D1への接続確認、受付2件。フォーム・監視有効の設定。削除承認まで保持。 |
| Worker `uchiwa-production-mail-qa` / 同名D1 | メール検証環境。専用D1への接続確認、受付4件。フォーム有効、監視無効、検証期限2026-12-11 17:44:19 JST。削除承認まで保持。 |

Cloudflare管理画面上のWorkerは3件、WranglerのD1一覧は3件。各Workerの現在版を読み取り、各D1の分離と3つの異なるTurnstile sitekeyを確認した。検証用D1の件数のみ読み取り、個別の受付内容は取得していない。検証用の実トリガー、Turnstile管理画面上のウィジェットとの対応、SMTP2GO鍵の共有有無、VercelのGit連携詳細は削除前に追加確認する。現行メール配送・本番鍵・本番Turnstile・ドメインは保持する。

## ローカル

`backups/local-cms-worktree` は移行ブランチのクリーンな作業ツリー。旧生成物 `dist`（902,330,535 bytes）、`dist-production`（902,406,937 bytes）、CMSキャッシュ `.astro/cms-cache`（1,632,674,510 bytes）は整理候補。合計3,437,411,982 bytes。旧作業ツリー全体の単純走査値6,839,070,991 bytesには現行 `node_modules` へのジャンクション（2,866,269,745 bytes）が含まれるため、実際の削減可能容量とは異なる。ジャンクションのリンク先を削除しない。旧作業ツリーの実設定や候補認証資料、旧QAローカルD1等も残るため、一括削除しない。

現在の `dist-production`、`.astro/cms-downloads-production.json`、`.env`、`worker/wrangler.production.jsonc`、`backups/local-cms-ops`、`backups/wrangler-tooling`、`backups/qa-tooling`、既存のWordPressバックアップ、DNSエクスポート、旧master退避資料は保持。`pnpm-lock.yaml.531704939` はGit追跡済みのため一時ファイルと断定せず保持。

消失済みのCodex worktree登録4件のみ、実体が存在せず全HEADがmasterの祖先であること、dry-run対象が4件のみであることを確認して `git worktree prune --expire now --verbose` で整理した。現行masterおよび旧移行worktreeは残っている。実体ファイルの削除は行っていない。

## 回帰確認

- 本番配信版 `971e4bdc-46bd-4d49-a08f-7abc522f8d02` のbinding確認成功。
- PCと本番ビルドID `de4cc547-b86d-4858-9961-71caf75edf99` が一致。
- サイトマップの77ページすべてでHTTP、環境、ビルドIDの照合成功。問い合わせ公開設定も一致。
- 本番D1は未対応1件、完了0件、期限到来0件。日次処理2026-12-11、削除0件。
- 権威DNSのCloudflare Email Routing用MX 3件を確認。

クラウド削除と旧生成物の削除は未実施。SMTP2GO Activity・Thunderbirdの新規実送信・自動返信の相手先到着は引き続き未確認。PC完全停止試験は延期のまま。
