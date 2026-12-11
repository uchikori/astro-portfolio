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

## ユーザー承認後の削除結果（同日追記）

旧Vercel、Cloudflare検証環境、旧ローカル生成物の削除承認を取得。上記の未実施記録は事前調査時点のもの。

- 旧worktree内の `dist`、`dist-production`、`.astro/cms-cache` の3ディレクトリのみ削除。削除前にパス、Git未追跡状態、再解析ポイントがないこと、前回調査時の容量との一致、旧worktreeを参照する対象プロセスがないことを確認。合計56,441ファイル、3,437,411,982 bytes。現行rootの `node_modules` とそのジャンクション、現行公開成果物、manifest、旧実設定、既存バックアップは保持。
- `uchiwa-contact-candidate` と `uchiwa-production-mail-qa` のWorkerを、対象名のみを記載した一時設定で削除。両環境で別個のD1 bindingを確認し、dry-run成功後、依存を無視する `--force` は使用せず削除。各Workerのdeployment取得が不存在（Cloudflare error 10007）となることを確認。
- 上記2つの専用D1も名前とUUIDを再照合して削除。検証用受付は合計6件。本番D1は削除せず、各削除後の一覧を照合し、最終的に `uchiwa-contact-production` のみ残ることを確認。旧candidate/QAのリモート運用CLIは当該リソースを再作成しない限り使用できない。ソースと隔離試験は保持。
- Vercel `astro-portfolio` は正式な削除確認画面へのリンク取得まで。Vercelがユーザー本人による最終確認を要求しているため、未削除。`astro-wordpress` は対象外、GitHubリポジトリは保持。
- TurnstileウィジェットやSMTP2GO APIキーの個別削除・失効は未実施。共有依存の誤切断を避けるため、対象が確定するまで保持。Email Routing、DNS、ドメイン契約、現行本番設定は変更していない。

削除後の回帰確認：現行Worker配信版・本番binding一致、公開77/77ページ・ビルドID・問い合わせ設定正常、現行ローカル資産保持、本番D1未対応1件・期限到来0件・日次削除0件、権威DNSのMX 3件とSPF一致。再デプロイ・実メール送信・フォーム送信はしていない。

## 最終保持方針（同日追記）

ユーザー指示により、検証用TurnstileとSMTP2GO APIキーは削除せず保持する。この項目を残作業から除外する。旧検証WorkerとD1は削除済みのまま維持し、再作成しない。Vercelのプロジェクト一覧を再確認し、旧 `astro-portfolio` は残存。本人による削除確定が唯一の未完了の旧クラウド廃止操作である。`astro-wordpress` は対象外。

本番binding、D1一覧（本番1 DBのみ）、公開77ページ、ビルドID、問い合わせ公開設定、未対応1件、日次処理、MX・SPFを再確認した。結果正常。現行READMEとWorker運用記録に廃止済み環境と復旧方針を明記。延期中のPC完全停止試験、未確認のメール配送試験は別項目のままで、アプリ停止・追加送信は行っていない。

本番生成ではVercelアダプターとVercel Analyticsを無効化している。旧候補のリモート環境は不要だが、ローカルの `worker/wrangler.candidate.jsonc` は `prepare-production-config.py` の識別子分離検査と `check-candidate-release.py` の秘密値混入検査に必要なため保持する。現行コード・設定・公開生成物は変更しない。

## 旧環境廃止の完了確認

ユーザーによる旧Vercel `astro-portfolio` の削除後、Vercelのプロジェクト一覧を再取得し、旧プロジェクトが存在せず、対象外の `astro-wordpress` が残っていることを確認した。GitHubリポジトリのremoteも変更なし。これで承認された旧環境・生成物の整理は完了。検証用TurnstileとSMTP2GO APIキーは保持方針のまま。

削除後の本番回帰確認は全77ページ合格、配信版と本番binding一致、PC内と公開ビルドID一致、問い合わせ公開設定正常。D1は本番用1 DBのみ、未対応受付1件・期限到来0件・日次削除0件。権威DNSのMX 3件・SPF正常。本番の再公開・DNS変更・フォーム送信・メール送信は行っていない。PC完全停止試験、Thunderbird実送信、自動返信先での到着確認、SMTP2GO Activityの再照合は引き続き別の未確認項目。ロリポップ契約は解約済みで2027-01-10の利用期限後の確認は未実施。

## Thunderbird実送信確認（2026-12-11追記）

ユーザー自身によるThunderbirdからのテスト送信成功の報告を受け、実送信確認を完了とする。メール本文・ヘッダーの独立検査、追加送信、設定変更は行っていない。上記の未確認項目からThunderbird実送信を除外する。フォーム自動返信先での到着確認とSMTP2GO Activityの再照合は別項目として扱い、PC完全停止試験と旧契約利用期限後の確認も未実施のまま。

## PC完全停止時の別端末閲覧確認（2026-12-11追記）

ユーザー自身によるPC完全停止中の別端末からの公開サイト閲覧成功の報告を受け、当該実機確認を完了とする。追加の停止操作は行わない。停止中の全ページ・フォーム・メールを個別検査したとは扱わない。残る確認項目はフォーム自動返信先での実受信、SMTP2GO Activityの再照合、2027-01-10のロリポップ利用期限終了後の動作確認のみ。通常運用への移行を妨げる新たな不具合は確認されていない。
