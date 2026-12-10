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

候補用build:localは本番GA4/GTM・広告・Vercel Analyticsの読込みを無効化する。2026-12-10の実候補version 569bcfc4-2eeb-4db1-8f46-8d706361c2a0 にて77ページ・認証・ZIP・検索6ケース・ランキング5リンクを確認。候補アクセスにおけるGA/広告・旧CMSへの要求0。GAのData APIによるランキングの読み取りは維持しているが、本番GA4タグの実収集やランキングの厳密な同等性・更新頻度は引き続き確認する。

参考: https://developers.cloudflare.com/turnstile/get-started/server-side-validation/
https://developers.cloudflare.com/d1/worker-api/prepared-statements/
https://developers.cloudflare.com/workers/static-assets/routing/worker-script/
https://developers.smtp2go.com/reference/send-standard-email
