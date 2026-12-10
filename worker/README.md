# お問い合わせ・ダウンロード Worker（検証候補）

候補環境はBasic認証・noindex付きでデプロイ済み。2026-12-10に管理者通知・自動返信の実受信とD1保存を確認した。本番ドメイン、DNS、master、既存のCF7は変更しない。

## 構成

- `index.mjs`: 同一オリジンの /api/contact と /api/contact/config、ZIPルート、プレビュー404、静的配信。
- `contact.mjs`: サーバー入力検証、Origin/hostname/actionの照合、Turnstile Siteverify、D1への先行保存、管理者通知と自動返信、重複防止。
- `migrations/0001_contact.sql`: D1の新規受付テーブル。履歴は公開APIから閲覧できない。既存Flamingoの4件はLocalとバックアップに残す。
- `wrangler.example.jsonc`: 設定のひな形。実際の検証用D1・hostname・Turnstile・テスト宛先が決まるまで使用しない。CONTACT_ENABLEDは0が初期値。
- `downloads.mjs`: 生成済みmanifestに載るZIPだけをストリーミング復元する。

## 検証

移行用worktreeで Node 22 を使用し、`volta run --node 22.22.2 npm run test:contact` を実行。
Node SQLiteのインメモリDBに実際のmigrationを適用し、D1のprepared statementの薄いアダプターを使用する。HTTP送信は全て偽の応答で置換し、外部通信や本物のメールは発生しない。
次に `volta run --node 22.22.2 npm run build:local`、`python scripts/audit-static-cms.py dist`、`volta run --node 22.22.2 npm run test:downloads`。

## 受付状態・運用上の注意

受付内容は送信前にD1へ保存する。IDと内容が一致する再送は既存の受付結果を返す。2通ともAPIに受理された場合は mail_sent、保存済みで配送が不明/不成功なら accepted。mail_sentはSMTP2GOの受付であり、受信箱到達を保証しない。
初期制限はUTC日付あたり全体10件・同一メールアドレス2件。2通/件のため最大20通/日。既存SMTP2GO利用分・無料枠・運用上の妥当性は実運用前に確認する。

pending / sending / failed / uncertain は要確認。送信結果が不明な状態で自動再送しない。SMTP2GOのActivityと照合するため、各メールに X-Contact-Reference ヘッダーを付ける。DBにはAPIの識別子も保存する。管理者専用D1コンソールで以下を確認できる（本文をログやGitへ出さない）。

```sql
SELECT id, created_at, admin_state, reply_state, admin_provider, reply_provider
FROM contact_receipts
WHERE admin_state <> 'submitted' OR reply_state <> 'submitted'
ORDER BY created_at DESC;
```

### 履歴・配送状態の確認（候補専用、管理者のPC）

移行worktreeから以下を実行する。Cloudflareの既存Wrangler OAuth権限を使用するため、新たな公開管理画面や管理者用Worker APIは不要。候補のWorker名・DB IDを固定照合し、SQLは読み取り専用。

```powershell
python -B scripts/contact-ops.py summary --check
python -B scripts/contact-ops.py issues
python -B scripts/contact-ops.py history --limit 30 --offset 0
python -B scripts/contact-ops.py detail --id <受付UUID> --show-private
```

summaryは件数のみ、issues/historyはID・日時・状態のみ。detailは明示指定した1件の本文をローカル端末に表示するため、共有画面・チャット・ログ・Gitに出さない。summary --check は要調査または識別子欠落ありで終了2、接続エラーで1、問題なしで0。個人情報を出さない監視用の入口として使用できるが、自動通知や定期実行は未設定。sending/pendingは送信中の場合もあるので、受付直後に再送しない。

### 配送障害への対応手順

1. issuesで対象受付・片方または両方の状態を確認。受付自体は保存済みなので、問い合わせ元にフォーム再送を求めない。
2. SMTP2GOのActivityで日時・宛先・件名・provider IDを照合し、可能な場合はメールヘッダーのX-Contact-Referenceも確認する。submittedでもbounce等の可能性がある。
3. sending/uncertainは外部送信完了後のDB障害を含み得る。記録が見つからないだけでは未送信の証明にならない。配送済み・受理済み、または結果不明なら再送しない。
4. 明示的な失敗を確認した場合のみ、該当する1通について管理者がThunderbird/SMTP2GOで手動対応する。既に送った側のメールを再送しない。受付ID・照合結果・対応日時を管理者の非公開記録に残す。現時点ではDBの状態を自動変更する管理者再送機能は未実装で、手動対応済みの受付も要調査として残る。
5. SMTP2GO全体障害も想定し、Cloudflareコンソール/CLIで履歴を独立に確認する。定期監視と独立通知経路は本番前の残課題。

個人情報の保存期間/削除/バックアップと閲覧権限は本番前に確定する。暫定案は通常受付を1年、対応中の受付は対応完了まで保持することだが、ユーザー承認前には削除ジョブを設定しない。D1のアクセスは必要な管理者のみ、エクスポートが必要なら暗号化された非公開領域に保存し、Git・distへの混入を禁止する。既存Flamingo4件および候補のテスト受付は無断削除・移行しない。

PC/Local停止状態の試験と本番設定は未実施。候補のメール送信は指定テスト宛先のみ・日次2件を維持する。

## 候補への公開・回帰確認

```powershell
# 既定はビルドと検査、Wrangler dry-runのみ（デプロイしない）
python -B scripts/publish-candidate.py
# 既存distの検査だけ（再ビルド・実デプロイなし）
python -B scripts/publish-candidate.py --verify-existing
# 保護付き候補にのみ反映する。移行worktreeがcleanの場合だけ。
python -B scripts/publish-candidate.py --deploy
```

候補専用config・D1・宛先限定・全パスBasic認証・認証hashを事前照合。公開済みCMS IDと全生成ページの照合、旧CMS参照・静的容量・メディア・ZIP・プレビュー除外、privateファイルと設定値の検査、変換/ZIP/フォーム/運用のテストを通過した場合だけ候補へ進む。ログはGit除外の `backups/local-cms-ops/publish-*` 内。実デプロイ後は読み取り専用smokeと検索ブラウザ試験、バージョンID保存。失敗時はログと直前のdeploymentsを確認し、必要なら候補のみWrangler rollbackを行う。本番設定・DNS変更は対象外。公開用buildは追って本番専用のガードを整備する。

候補用build:localは本番GA4/GTM・広告・Vercel Analyticsの読込みを無効化する。2026-12-10の実候補version 569bcfc4-2eeb-4db1-8f46-8d706361c2a0 にて77ページ・認証・ZIP・検索6ケース・ランキング5リンクを確認。候補アクセスにおけるGA/広告・旧CMSへの要求0。GA Data APIの本番ホストの公開記事だけを集計し、末尾スラッシュの違いを同一IDに集約する。ランキングは静的ビルドごとに1回読み取って更新する。実APIの読み取りは合格、本番GA4タグの実収集は切替後に確認する。

## 独立した配送監視（候補設定準備済み）

`contact-monitor.mjs` を候補・本番entryのscheduled handlerに接続。設定がない場合は何もしない。15分ごとのCronでD1を調べ、15分以上のpending/sending、failed/uncertain、submittedの識別子欠落を検出する。CloudflareのEmail Serviceから検証済み管理者アドレスへ集計件数だけを通知し、問い合わせ本文・メールアドレス・受付IDを含めない。SMTP2GOの障害から独立した通知経路。顧客へのメール再送は行わない。

有効化前に専用DBへ0002 migrationを適用し、Email Routingが有効な送信元ドメインと認証済み受信先を確認する。`send_email` binding名はCONTACT_MONITOR_EMAIL、destination_addressとallowed_sender_addressesで制限。CONTACT_MONITOR_ENABLED=1、CONTACT_MONITOR_FROM/TO、triggers.crons=["*/15 * * * *"]を設定する。無料プランで検証済み受信先宛の送信が可能（2026-11-24公式変更）。候補・本番それぞれの固定設定をレビューしてから有効化し、実際の通知受信も検証する。未検証宛先の登録やDNS変更・有料契約はしない。

通知送信試行は全体1時間に1回以下、同じ状態の再通知は1日1回。通知の送信結果不明の場合も次の試行まで待つため、通知メール自体が重複する可能性はあるが顧客メールには影響しない。D1自体の障害はCronエラーとして観測する必要があり、メール通知を保証できない。監視対象の未解決受付は手動確認後も残る。管理者による復旧記録と保持期間は別途確定し、未送信の証明なしに再送しない。SQLite/模擬メール10件合格。

2026-12-10に既存Email Routingがenabled/readyであること、業務アドレスの有効なforward ruleと認証済み受信先が完全一致することを読み取り確認。管理者専用のCloudflare Email Sending CLIから試験通知1通を送り、実Gmail INBOXに到達したことを確認。秘密の宛先設定はGit除外領域に保存。候補D1のみ0002 migrationを適用し、元の候補設定をバックアップしたうえで候補configに固定宛先・固定差出人bindingとCronを追加。一括deploy成功（411eec04-a0a1-4223-be94-62172a49e681）、デプロイログのbindingとCronを確認。実Cronの発火・障害検知・送信は未試験（CLIによる送信経路試験と区別）。本番設定、DNS、メール転送ルールは変更していない。

## 本番用成果物（ローカル検査のみ）

```powershell
volta run --node 22.22.2 npm run build:production-local
python -B scripts/check-candidate-release.py --production
python -B scripts/audit-static-cms.py dist-production --manifest .astro/cms-downloads-production.json
volta run --node 22.22.2 node scripts/test-cms-downloads.mjs --production
python -B scripts/check-production-config.py --dry-run
```

候補distと本番dist-production、ZIP manifest、Worker entryを分離。両者の環境フラグは排他的。本番用テンプレートは独自ドメイン・D1・メール・workers.dev・preview URLを一切有効にしない。候補のDBや秘密を流用しない。本番GTMとAdSenseを維持するが実計測はDNS切替後の確認対象。旧記事 /web-tips/1970/ は正規URL /web-tips/1582/ へ308転送。正式公開には本番専用D1、Turnstile、SMTP2GO Secret、監視通知経路と実配送・切り戻し確認が必要。上記は実公開しない検査コマンドのみ。

2026-12-10に上記本番ローカル手順を全て実行・合格。候補と本番用の各53ページで実GA4上位5記事の順序一致。候補の一括公開も終了0、77/77ページ、308、認証、ZIP、検索、D1集計合格。

Local停止試験はshin-pfだけをLocalアプリから停止し、移行worktreeで `python -B scripts/verify-candidate-offline.py` を実行する。稼働中は拒否。2026-12-10にユーザーがStop siteを実行し、前後のLocal停止確認・全77 URL・検索6/6・ランキング5・ZIP・D1要確認0が合格。停止時のLocal routerのGET502/POST405にも対応済み。PCを完全停止した状態の別端末閲覧試験は未実施。送信を伴わない検査であり、正常メール実配送は以前の候補テストで確認済み。

### 本番切替の前提と切り戻し

既存Vercel配信とロリポップを保持したままDNSのwww/apex・CNAME/A/AAAAとproxy状態を非公開バックアップに記録する。メール用MX/TXT（SPF/DKIM/DMARC等）は変更しない。候補全URL・フォーム・ZIP・検索・SEO・PC停止時動作を確認後、ユーザーの明示承認を得る。本番用Cloudflare設定に独立DB・Secret・監視を準備して、wwwの割当/切替とapex転送を個別確認する。切替失敗時は直前のDNS設定を復元し、Vercelと旧CMSへの依存を保持した旧サイトへ戻す。DNS反映は即時とは限らない。安定確認までは旧Vercel/ロリポップ契約と復元バックアップを削除しない。

公式BINDエクスポート22レコードを `backups/local-cms-ops/dns-rollback-20261210.txt` に保全済み。旧CMSとnakamura-dev、unitygame、ワイルドカードのAが同じ接続先。ml/mmのMXはロリポップ。これらの利用実態・移行または廃止承認がない限りロリポップを解約しない。DNS変更前に直近のエクスポートを再取得して差分を確認する。

無料枠（2026-12-10公式資料）: 静的アセット20,000件/版・25MiB/件、静的配信リクエスト無料、Worker実行100,000/日・CPU10ms/実行・50サブリクエスト/実行、D1 500万行read/日・10万行write/日・5GB/アカウント、Turnstile 20 widget/アカウント、SMTP2GO 1,000通/月・200通/日。暫定フォーム10件/日なら最大20通/日・620通/31日、通常メール送信との合計が無料枠以内であることを別途確認する。実アカウントの契約/使用量は未確認。監視は最大96 Cron/日、検証済み宛先の通知送信無料。全表scanは保存件数とともに増加するためD1使用量を監視する。

参考: https://developers.cloudflare.com/turnstile/get-started/server-side-validation/
https://developers.cloudflare.com/d1/worker-api/prepared-statements/
https://developers.cloudflare.com/workers/static-assets/routing/worker-script/
https://developers.smtp2go.com/reference/send-standard-email
https://developers.cloudflare.com/changelog/post/2026-11-24-email-sending-workers-free/
https://developers.cloudflare.com/email-service/configuration/send-bindings/
https://developers.cloudflare.com/workers/platform/limits/
https://developers.cloudflare.com/d1/platform/pricing/
https://support.smtp2go.com/hc/en-gb/articles/223087947-Free-Plan
