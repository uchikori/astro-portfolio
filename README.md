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

Local 停止中、CMS 取得失敗、Git の未コミット変更、設定不一致、検証失敗時には公開を中止する。
作業記録は Git 対象外の `backups/local-cms-ops/` に保存する。認証情報と非公開設定は Git に含めない。
GitHub への push はコードの保存であり、現在の Cloudflare 本番への公開とは別操作。

## 異常時

終了コードが 0 以外なら公開を続けない。Local 起動状態とターミナルのエラーを確認する。
アップロードや公開処理の途中で止まった場合、再実行する前に Cloudflare 管理画面で現在のバージョンを確認する。
公開後検証に失敗した場合は、記録にある更新前バージョンを確認し、必要な場合だけ管理画面の Deployments で切り戻す。
データベースの内容はバージョン切り戻しでは復元されない。自動再送・自動切り戻しはしない。
バージョン切り替えは DNS、独自ドメイン、Cron、D1 の migration、メール送信設定を変更する作業ではない。
詳細は [Worker の運用記録](worker/README.md) を参照。
