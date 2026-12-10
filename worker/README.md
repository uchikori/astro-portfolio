# お問い合わせ・ダウンロード Worker（検証候補）

未デプロイ。本番ドメイン、DNS、master、既存のCF7は変更しない。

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

配送失敗の監視・通知、未送信を照合した後の管理者再送機能、個人情報の保存期間/削除/バックアップと閲覧権限は本番前に確定する。D1は既存Flamingo管理画面の完全互換ではない。既存履歴を無断でクラウドへコピーしない。
Cloudflareへの候補デプロイ、実際のTurnstile、SMTP2GO配送と返信、D1保存、PC停止状態のテストが未実施。検証時は本番とは別DB・別宛先を使用し、検証サイトへのアクセス制限を先に設定する。

参考: https://developers.cloudflare.com/turnstile/get-started/server-side-validation/
https://developers.cloudflare.com/d1/worker-api/prepared-statements/
https://developers.cloudflare.com/workers/static-assets/routing/worker-script/
https://developers.smtp2go.com/reference/send-standard-email
