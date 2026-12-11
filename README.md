# UCHIWA Creative Studio

Local WordPress を CMS として、Astro で静的サイトを生成し、Cloudflare Workers Static Assets に公開する構成です。
公開済みサイト・問い合わせ・メールは自宅 PC の稼働に依存しません。

## 普段のサイト更新

1. Local で `shin-pf` の **Start site** を押す。
2. WordPress の管理画面で記事・制作実績を編集して公開する。
3. このフォルダの `site-update.cmd` をダブルクリックする。
4. 事前検証が合格した後、画面の指示に従い `UPLOAD` と入力すると検証済みの版をアップロードする。この段階では本番の配信を切り替えない。
5. 版の確認後、`PUBLISH` と入力した場合だけ本番を新しい版へ切り替える。公開後のページと問い合わせ設定を読み取り検査する。

検証だけ行いたい場合は `site-verify.cmd` をダブルクリックする。アップロード・公開・メール送信は行わない。
確認画面で別の文字を入力すれば中止できる。公開まで WordPress の編集や別のビルドを並行して行わない。

### 進捗率と公開状態

`site-update.cmd` と `site-verify.cmd` は工程の目安を % とバーで表示します。画像生成は Astro の実処理件数も表示し、公開後はページ照合件数を表示します。% は所要時間やアップロード転送量の予測ではありません。確認待ちや長い処理中は進捗率が止まることがあります。

本番向けの新しいビルドは固有のビルド ID と生成日時を持ち、公開後に全サイトマップ掲載ページで ID の一致を検査します。公開完了時に 100% と配信版 ID・ビルド日時を表示します。検証だけのモードでは「検証完了（公開なし）」と表示します。

`site-status.cmd` をダブルクリックすると、Local を起動せずに PC 内の最終ビルドと本番のビルド日時・ID、Cloudflare の配信中バージョンを比較できます。本番への初回の新方式公開までは「判定不可」と表示されます。WordPress の編集が未ビルドであるかどうかは判定しません。
本番側の識別情報は [build-info.json](https://www.uchiwa-design.net/build-info.json) でも確認できます（新方式で公開後）。
Cloudflare 管理画面では **Workers & Pages → uchiwa-site-production → Deployments** で配信中の 100% バージョンと日時を確認できます。アップロードだけで公開したことにはなりません。

## コマンドで実行する場合

Windows のターミナルでリポジトリ直下の master から実行する。Node.js は Volta で 22.22.2 に固定。

| コマンド | 用途 |
| --- | --- |
| `npm run dev:local` | ローカル開発 |
| `npm run build:local` | 検証用の静的生成 |
| `npm run build:production-local` | 本番用の静的生成 |
| `python -B scripts/update-site.py` | 本番用の新規生成・全検証。公開しない |
| `python -B scripts/update-site.py --publish` | 新規生成・全検証と対話式公開 |
| `python -B scripts/update-site.py --verify-existing` | 既存成果物の検査。公開不可 |
| `python -B scripts/update-site.py --status` | PC と本番のビルドID照合。生成・公開なし |

Local 停止中、CMS 取得失敗、Git の未コミット変更、設定不一致、検証失敗時には公開を中止する。
作業記録は Git 対象外の `backups/local-cms-ops/` に保存する。認証情報と非公開設定は Git に含めない。
GitHub への push はコードの保存であり、現在の Cloudflare 本番への公開とは別操作。

## 移行後の環境整理

現行の公開先は Cloudflare の `uchiwa-site-production`、問い合わせ用 D1 は `uchiwa-contact-production` のみです。移行時の候補・メール検証 Worker と D1 は削除済みです。検証用 Turnstile と SMTP2GO API キーはユーザー方針により保持します。旧 Vercel の `astro-portfolio` は削除承認済みですが、管理画面での本人による確定操作が残っています。別プロジェクト `astro-wordpress` は対象外です。

旧移行 worktree の生成物は整理済みです。日常運用はこのリポジトリ直下で行い、旧候補のリモート公開・操作コマンドを使用しないでください。隔離試験とソースは保持します。旧候補の非公開設定 `worker/wrangler.candidate.jsonc` は本番との識別子分離・秘密値混入検査で使用するため削除しないでください。WordPress のバックアップは All-in-One WP Migration で手動実施し、既存バックアップと非公開運用資料・開発ツールは保持します。詳細は [旧環境整理記録](docs/legacy-environment-cleanup-20261211.md) を参照。

## 問い合わせの対応完了・自動削除

対応が終わったら `contact-completion.cmd` をダブルクリックし、受付IDを選んで対応完了を記録します。メールの X-Contact-Reference ヘッダー（UUID 部分）と受付日時で照合してください。Local の起動は不要です。誤って完了した場合は「対応再開」で取り消せます。
完了から暦上1年経過した受付を、既存の15分間隔のCronから日本時間の日付ごとに一度、D1で自動削除します。未完了・配送未解決・送信処理中の受付は保持します。完了を推測したり、既存受付を一括完了扱いにしたりしません。
削除時には対応記録・配送診断・メール配送の復旧記録も一括削除し、日時と件数だけを監査記録に残します。自動エクスポートやバックアップは追加しません。
`python -B scripts/contact-completion.py summary` で件数と最終削除処理日を確認できます。本文・メールアドレスは表示しません。メールボックス内のメールはD1と別管理です。

## 異常時

終了コードが 0 以外なら公開を続けない。Local 起動状態とターミナルのエラーを確認する。
アップロードや公開処理の途中で止まった場合、再実行する前に Cloudflare 管理画面で現在のバージョンを確認する。
公開後検証に失敗した場合は、記録にある更新前バージョンを確認し、必要な場合だけ管理画面の Deployments で切り戻す。
データベースの内容はバージョン切り戻しでは復元されない。自動再送・自動切り戻しはしない。
バージョン切り替えは DNS、独自ドメイン、Cron、D1 の migration、メール送信設定を変更する作業ではない。
旧VercelやロリポップへのDNS切り戻しは現行の復旧手順ではありません。旧Worker版のコードと現在のD1スキーマ・設定の互換性を確認してから、Cloudflare内での復旧を検討してください。
詳細は [Worker の運用記録](worker/README.md) を参照。
