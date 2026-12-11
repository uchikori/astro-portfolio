# お問い合わせ・ダウンロード Worker（本番運用・移行記録）

## 現行運用（2026-12-11以降）

### 旧環境の整理と復旧方針（2026-12-11）

候補・メール検証用 Worker と D1 は削除済み。検証用 Turnstile と SMTP2GO API キーはユーザー方針により保持する。旧Vercel `astro-portfolio` はユーザーによる削除後、プロジェクト一覧で不存在を確認済み。別Vercelプロジェクト `astro-wordpress` は保持。正式運用はリポジトリ直下の master と本番 Cloudflare のみ。旧候補のリモート操作コマンドは再作成・再検証するまで利用不可。隔離試験と移行時の記録は保持する。

以下の旧環境・旧DNS切り戻しに関する記載は移行時点の履歴であり、現行手順ではない。ロリポップは解約済み。障害時は現在のD1スキーマと設定との互換性を確認し、Cloudflare内の検証済み版への切り戻し等を検討する。DNSを旧環境へ変更しない。既存バックアップは保持し、WordPressは手動で All-in-One WP Migration を利用する。詳細は [旧環境整理記録](../docs/legacy-environment-cleanup-20261211.md) を参照。

### メール運用の再確認（2026-12-11）

Thunderbirdの設定を読み取り、Gmail IMAP（993/TLS/OAuth2）、Gmail SMTP（465/TLS/OAuth2）、独自ドメインのSMTP2GO SMTP（587/STARTTLS）を確認。旧ロリポップの接続先はない。3接続先のTLS 1.3接続とSMTPの認証方式提示を確認。その後、2026-12-11にユーザー自身がThunderbirdからのテスト送信成功を報告したため、実送信確認を合格とする。追加の送信や設定変更は行わない。
独自ドメインの公開DNSはCloudflare MX 3件とCloudflare向けSPFを維持。Gmailで12月8日以降の対象受信を確認し、12月11日10:36 JSTの外部受信のヘッダーでCloudflare転送と到着を確認。本番フォームの管理者通知は12月10日22:33 JSTに受信済みで、D1本番受付1件の管理者通知・自動返信ともにAPI受理および配送識別子あり。自動返信の個別受信箱到着は未確認。SMTP2GO Activityはログインが必要なため今回の再照合は未実施。再送・メール設定変更なし。
問い合わせ保存期間の初回本番日次処理はD1で2026-12-11の実行記録・削除0件を確認。既存1件は未完了のまま保持。

### PC完全停止時の公開サイト確認（2026-12-11）

ユーザー自身がPC完全停止中に別端末から公開サイトを閲覧できたことを報告。公開サイトのPC非依存性の実機閲覧確認を合格とする。停止中の全77ページやフォーム送信、メール配送を個別に試験したことまでは意味しない。追加のPC停止・アプリ停止は不要。

### 問い合わせ保存期間（2026-12-11実装・本番反映）

`contact-completion.cmd` の対話式操作で業務上の対応完了日時を記録する。対応再開で完了日時を取り消せる。メールの送信成功を業務対応完了と同一視しない。既存の受付は一括完了にしない。保存期限は完了から暦上1年、削除実行日は日本時間で日次。既存の15分間隔のCronを利用し、同日中の成功済み処理は繰り返さない。

0005 migrationの原子的なトリガーで、期限到来・配送解決済み・送信処理中でない受付と対応完了日時、配送診断、配送復旧イベントをまとめて削除する。削除の監査情報は実行日・日時・件数のみ。失敗時は全削除を取り消し、既存の配送監視は独立して実行する。未完了、未解決の配送問題、送信中は削除しない。定期エクスポートや独立バックアップは追加しない。メールボックスの保存・削除は別管理。

本番D1の0004（診断用テーブル）と0005を適用し、既存受付1件・完了0件・削除対象0件を確認。Worker 971e4bdc-46bd-4d49-a08f-7abc522f8d02を100%配信し、静的成果物の変更なし、77/77ページのビルドID一致、問い合わせ設定・bindingの一致を確認した。隔離Miniflare/D1で削除・保持・関連行削除・失敗時ロールバック・重複防止を検証済み。初回定期実行の結果は `python -B scripts/contact-completion.py summary` の last_run / last_deleted で確認する。現行手順は以下の移行時点の記録に優先する。

日常更新の入口はルートの [README.md](../README.md) と `site-update.cmd` / `site-verify.cmd`。
既定の検証はリモート変更なし。対話式公開は新規 preflight 合格後、版のアップロードと 100% 配信切替を別々に確認する。
現行版の設定・D1・メール binding・秘密名と成果物の指紋を照合し、公開前の版を非公開記録に残す。
本番の問い合わせ送信や自動切り戻しは行わない。以下の移行時の記録は履歴として保持する。

正式な作業場所はリポジトリ直下の master ブランチです。移行用 worktree は検証・復旧用に保持します。Node.js は Volta の 22.22.2 を利用します。

- Local で shin-pf を起動してから、記事編集・開発・静的生成を行います。公開済みサイトの閲覧には Local の起動は不要です。
- 開発: `npm run dev:local`
- 検証用生成: `npm run build:local`
- 本番用生成: `npm run build:production-local`
- 本番向け検証（デプロイなし）: コミット済みのクリーンな master で `python -B scripts/preflight-production.py --live --fresh`
- Local 停止・取得失敗時は生成前または生成中に失敗として中止し、生成後は公開 CMS ID とサイトマップを照合します。失敗した出力は公開しないでください。
- 非公開の運用資料・Wrangler・ブラウザー検証ツールは `backups/` 内に保持します。実際の Wrangler 設定、環境変数、認証情報、生成物は Git に含めません。
- 旧 Vercel は廃止済みです。本番 Cloudflare の再公開は別の明示承認を要します。


---

## 以下は移行時点の履歴（現行の操作手順ではない）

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

有効化前に専用DBへ0001〜0003 migrationを適用し、Email Routingが有効な送信元ドメインと認証済み受信先を確認する。`send_email` binding名はCONTACT_MONITOR_EMAIL、destination_addressとallowed_sender_addressesで制限。CONTACT_MONITOR_ENABLED=1、CONTACT_MONITOR_FROM/TO、triggers.crons=["*/15 * * * *"]を設定する。無料プランで検証済み受信先宛の送信が可能（2026-11-24公式変更）。候補・本番それぞれの固定設定をレビューしてから有効化し、実際の通知受信も検証する。未検証宛先の登録やDNS変更・有料契約はしない。

通知送信試行は全体1時間に1回以下、同じ状態の再通知は1日1回。通知の送信結果不明の場合も次の試行まで待つため、通知メール自体が重複する可能性はあるが顧客メールには影響しない。D1自体の障害はCronエラーとして観測する必要があり、メール通知を保証できない。0003の追記専用復旧イベントにより、管理者が確認した配送・手動対応を個別メール単位で記録できる。元のAPI状態は変更しない。未確認のもう一方のメールは監視対象に残る。訂正はreopen。未送信の証明なしに再送しない。監視12/12、復旧11/11合格。保持期間は別途確定し、現状自動削除なし。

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

### 本番専用リソースの準備（2026-12-10）

独立D1 `uchiwa-contact-production` をAPACヒントで作成、0001〜0003適用済み・受付0件。候補D1にも0003を適用、既存受付1件・未解決0件。本番専用Turnstile（managed、wwwのみ、no_clearance）を登録し、無効tokenでのsiteverifyはinvalid-input-response（秘密鍵の拒否なし）。新SMTP2GOキーの登録応答OK、送信専用/email/send。新規キーの管理者宛試験1通は応答が不明でActivity・Gmail受信未確認。再送せず照合継続。空payloadのみのAPI検査は403 INVALID_IN_PAYLOAD（配送成功の証明ではない）。

Git除外の `backups/local-cms-ops/` に本番DB識別子、公開sitekey、認証済み監視宛先、本番秘密鍵とSMTP2GOキーのWindows DPAPI暗号化ファイルを保管。同一Windowsユーザー/PCでの復号に依存する。秘密値をGit・dist・ログ・チャットへ出さない。実Workerへのsecret登録は未実施。初回Worker作成と独自ドメイン切替は別の承認工程。

```powershell
python -B scripts/prepare-production-config.py --dry-run
python -B scripts/test-prepare-production-config.py
python -B scripts/test-contact-resolution.py
volta run --node 22.22.2 npm run test:contact-monitor
```

実本番用設定は `worker/wrangler.production.jsonc`（Git除外）。テンプレートから生成し、候補DB/sitekeyを拒否。フォーム・監視無効、Cron/独自ドメインなし、workers.dev/preview URLs false、秘密のinline設定なし。D1とメールbindingのみ本番専用で用意。既存成果物を使ったWrangler dry-run合格。初回のリモートWorker作成は、公開ルートなし・フォーム無効・監視無効を再確認してから別途承認の下で実施する。Cloudflare公式の--secrets-fileによる同時secret登録を用い、実値の永続平文ファイルは作らない。初回のversions uploadは利用できない場合があるため、deployと混同しない。実際の本番ドメイン・フォーム・Cron有効化はさらに別の切替手順とする。

### 手動復旧の記録

`scripts/contact-resolution.py summary --target candidate` または `summary --target production --expected-database-id <独立確認済みUUID>` は読み取り専用集計。障害発生時は既存の履歴ツールとSMTP2GO Activity/受信確認で一通ずつ調査する。配信済みの証拠または手動対応完了を確認した場合だけ、同CLIのinspect→prepare（--private-terminal、--confirm-reviewed、--id、--kind、--outcome、--evidence）で追記SQLの私的ドラフトを作る。ドラフト作成だけでは未解決状態は変わらない。承認された管理者が対象D1のUUIDと内容を再照合して適用し、集計を再確認する。DBトリガーで古い状態/重複/上書き/削除を拒否する。クラウド実データの復旧イベント適用は未試験。現候補Workerは旧版のため、次回のLocal起動後にfresh build付き候補公開で新しい監視ロジックを反映する。

保管方針は提案として、解決済み受付・対応記録1年、未解決は解決まで維持。法的・業務上の要件とユーザー承認後に、追記専用制約と整合する削除手順を別途設計する。現時点で削除は行わない。

2026-12-10追加確認: 候補版5041c23e-c087-4970-89fa-0de997ae8769へ復旧監視を反映、fresh buildと全公開後検査合格。旧版Cronの実行履歴は10/10成功（CPU0.559〜2.016ms）、新版の履歴は確認時点で未掲載。実Miniflare/D1の隔離試験は6段階合格（模擬メールのみ、元受付不変）。再現は `volta run --node 22.22.2 node scripts/test-contact-monitor-runtime.mjs`。次回の公開検査にも組み込んだ。本番メールの登録応答キーを別DPAPI保管したうえでの別件試験はHTTP400、詳細不明。追加認証診断はツール安全性チェックで実行できず、追加送信なし。実配送確認まで本番フォームを有効にしない。

Local停止試験はshin-pfだけをLocalアプリから停止し、移行worktreeで `python -B scripts/verify-candidate-offline.py` を実行する。稼働中は拒否。2026-12-10にユーザーがStop siteを実行し、前後のLocal停止確認・全77 URL・検索6/6・ランキング5・ZIP・D1要確認0が合格。停止時のLocal routerのGET502/POST405にも対応済み。PCを完全停止した状態の別端末閲覧試験は未実施。送信を伴わない検査であり、正常メール実配送は以前の候補テストで確認済み。

### 本番切替の前提と切り戻し

本番の最終確認は `python -B scripts/preflight-production.py --fresh` で行う。移行ブランチのclean状態、Local公開IDの前後一致、別本番dist、公開物・ZIP・回帰試験・実ローカルWorkers/D1・無効化した本番設定のdry-runを一括確認し、private領域にソースcommit・全ファイルの内容/パスのSHA-256・ZIP manifest SHA-256を記録する。引数なしでは既存成果物を再検査するだけで、再ビルド済みとは扱わない。結果は常にready_to_switch=false、公開・secret登録・DNS操作・メール送信を実施しない。公開時には同じ成果物と設定であることを照合し、別の承認を得る。

切替判定の順序: (1) 本番SMTP2GO実配送確認・保持期間決定、(2) 公開経路なしの本番Worker初回作成とsecret登録の承認、(3) 既存DNS最新バックアップ・本番設定レビュー・切替承認、(4) www切替後に全URL/旧URL/SEO・実Turnstile・通知/自動返信・GA4・監視・メール受信を確認。異常時はフォーム停止のみで放置せず、旧VercelへのDNS切り戻しを実施する。既存候補キーの流用や旧CMS停止はしない。管理者通知の実障害試験は顧客データを使わず、別途検証対象とする。

既存Vercel配信とロリポップを保持したままDNSのwww/apex・CNAME/A/AAAAとproxy状態を非公開バックアップに記録する。メール用MX/TXT（SPF/DKIM/DMARC等）は変更しない。候補全URL・フォーム・ZIP・検索・SEO・PC停止時動作を確認後、ユーザーの明示承認を得る。本番用Cloudflare設定に独立DB・Secret・監視を準備して、wwwの割当/切替とapex転送を個別確認する。切替失敗時は直前のDNS設定を復元し、Vercelと旧CMSへの依存を保持した旧サイトへ戻す。DNS反映は即時とは限らない。安定確認までは旧Vercel/ロリポップ契約と復元バックアップを削除しない。

公式BINDエクスポート22レコードを `backups/local-cms-ops/dns-rollback-20261210.txt` に保全済み。旧CMSとnakamura-dev、unitygame、ワイルドカードのAが同じ接続先。ml/mmのMXはロリポップ。これらの利用実態・移行または廃止承認がない限りロリポップを解約しない。DNS変更前に直近のエクスポートを再取得して差分を確認する。

詳細は `docs/legacy-host-inventory-20261210.md`。unitygameのUnity WebGL公開ルートはHTTP/HTTPS 200、nakamura-devは403、ml/mmはMX残存。契約全体の管理画面棚卸しは未完。SMTP2GO実アカウントは5/1000通（残995、次回2027-01-09、今回の送信試験前の値）、実プラン情報に支払い失敗・ダウングレード予約なし。今回の試験送信は不明のため残数の変更を断定しない。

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
https://developers.cloudflare.com/workers/configuration/secrets/
https://developers.cloudflare.com/workers/versions-and-deployments/deployment-management/

## 現在の本番運用（2026-12-10 切替済み・上記の準備時点の記述に優先）

www.uchiwa-design.net は Cloudflare Workers で公開中。`worker/wrangler.production.jsonc` は Git 除外の正式な公開設定（www のみ、フォーム/監視有効、15分 Cron、workers.dev/preview 無効）。以前の無効設定・切替 draft を公開に使用しない。復元用無効設定は private ops に保全する。

記事・実績更新は Local で公開した後、移行 worktree で `python -B scripts/preflight-production.py --live --fresh` を実行する。公開せずに全検査と成果物 fingerprint を記録する。設定のみの検査は `python -B scripts/prepare-production-config.py --live --dry-run`。`--live` を付けない旧コマンドは現行設定との不一致で停止する。ビルド後に最新公開版・www custom domain・Cron・D1・secret 名を照合し、明示承認後に同一成果物を正式設定で deploy する。公開直後に HTTPS・全公開 URL・SEO・ZIP・フォーム設定を確認し、失敗時は適切な版への切り戻しを実施する。メールの追加テスト送信・自動再送はしない。

保存方針は承認済み。対応完了後1年目安、月次手動確認、未対応/配送不明/業務上保持が必要なものを例外とする。配信受付と業務上対応完了は区別する。PC完全停止時の別端末確認と旧環境の廃止は別工程。旧Vercel・ロリポップは保持し、master/origin/master は変更しない。

### apex 転送（2026-12-11確定）

apexはCloudflare Single Redirectsでwwwへ301転送する。パスとクエリを保持する。apex Aは192.0.2.0のプロキシ有効・TTL自動。Workerの正式live configはwww-onlyとし、apex routeを追加しない。Cloudflare Managed robotsとcdn-cgiは管理側の例外。旧ロリポップのオリジンに依存しない。
