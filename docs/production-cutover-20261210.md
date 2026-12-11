# 本番移行直前の運用手順（未承認・実行禁止）

対象: www.uchiwa-design.net のみ。apex転送、MX/TXT、他のサブドメイン、Vercel、ロリポップは維持する。Git master・origin/master・既存作業フォルダは変更しない。

## 直前保全

- 2026-12-10夜、Cloudflare公式BIND exportを private ops の dns-rollback-20261210-2143.txt に保全。SHA-256 6ffbdffe58c8c68ac811c5d2e38e07b65c04a62b1192843c15291e5cd6875414。前回との差はSOAのみ。22非コメント行（SOA含む）、プロキシタグ9行。実切替直前にも再取得し差分確認する。
- www は DNS-only の既存Vercel CNAME。旧CNAMEの名前・値・TTL・proxyは個別に復元できるよう保全。全ゾーン一括importによる復旧は禁止（他レコードを変更しない）。
- 本番Worker 28ac749e-f214-45a0-a49a-f590caa1775e は保存方針反映済み、非公開構成/フォーム無効/監視無効。既存secret名2つ・本番D1受付0、workers.dev HTTP404、現行www HTTP200（旧Vercel）を確認済み。旧Vercelプロジェクト・旧CMS・旧CF7は削除しない。実切替直前に現在のバージョン・全bindings・ドメイン・Cron・DNS・TLSを再確認する。

## 切替前ゲート

1. 最新preflightの成果物fingerprint、ソース差分、公開ID、旧サイトの到達性を確認。変更があればfresh buildと検査を再実行。
2. PC完全停止時の別端末試験はユーザー指示により後工程へ延期。切替前の準備を先行し、試験未実施のまま記録する（既存のLocalのみ停止試験は合格済み）。旧環境の廃止までに、PC完全停止中にスマートフォン等の別端末でクラウド配信・主要機能を確認する。PC停止はユーザー自身が行い、作業中アプリを無断終了しない。
3. 問い合わせデータの保持方針は2026-12-10にユーザー承認済み。修正したプライバシーポリシーを含む最新ビルドの検査と非公開本番Workerへの反映は完了。保存期間の自動削除は実装・実行していない。
4. 直前DNSバックアップを検証し、ユーザーの明示的なwww切替承認を得る。

## 切替順序（承認後のみ）

1. `scripts/prepare-production-cutover.py --dry-run` でローカルdraftを再生成/照合し、実行時の全bindings・secret保持を確認する。production-contact-readyはルート/Cronなしでフォームのみ有効、production-live-draftはwww custom domainのみ、フォーム・監視有効、15分Cron。どちらもworkers.dev/preview無効。現行無効configを上書きしない。
2. 非公開本番Workerをフォーム有効の準備版に更新し、公開経路なし・本番DB・秘密保持・監視無効を確認する。反映確認が済むまではDNS操作しない。
3. Cloudflare Custom Domainは既存CNAMEと競合するため、実際の管理画面でwwwのみ対象を確認し、旧CNAMEを保全した状態でCustom Domainを割り当てる。必要なら既存www CNAMEのみを削除して直ちに割り当てる。apex・他レコードは触らない。DNS/TLS/実HTTPが正常でなければ直ちに復旧へ。Vercelからドメインを外さない。
4. 本番の環境マーカーを確認して、77 URL、308、404、canonical/sitemap/robots、スマホ/WebGL、検索、ランキング、ZIP GET/HEAD/Range、preview非公開を照合。実Turnstile、固定テスト宛先へのフォーム一回、D1・管理者通知・自動返信の実受信、GTM/GA4/AdSenseの実動作を確認。独立した受信テストも別途行う。
5. 問題がなければ、www Custom Domainを保持するlive設定で監視とCronを有効化し、実bindings・domain・Cronを確認。Cronの伝播と実発火記録を確認する。実障害通知は隔離QAで既に受信確認済み。本番に偽の障害受付は作らない。以後の本番公開時には、無効版configを誤って使用しないよう正規の運用設定を明示的に切り替える（承認後）。

## 切り戻し

- wwwのTLS・ルーティング・フォーム・主要ページ・SEOに重大な異常があれば、新規送信の停止と旧サイトへの復帰を優先する。単にWorker版をrollbackしてもDNS/ドメインは元に戻らない。
- www Custom DomainをWorkerから解除し、保全した旧CNAMEだけを元の値/TTL/DNS-onlyに復元。apex・MX/TXTその他の変更なしを確認。キャッシュを考慮して複数回線でDNS・HTTPS・旧サイト・CF7を確認。必要なら本番Workerを非公開/フォーム監視無効に戻す。Cronも停止し、実状態を照合する。
- 切替後に受け付けた問い合わせがあれば本番D1を保持し、管理者が送信状態を照合して対応する。自動再送や削除は行わない。旧環境の契約・バックアップは安定確認後も解約承認までは保持。

## 保存期間の方針（2026-12-10 ユーザー承認済み）

- 問い合わせ対応完了後1年を目安に、保存する必要がなくなったD1の受付本文・個人情報を削除対象とする。未対応・送信結果不明・紛争/契約等で保持が必要なものは別途判断し、無条件には消去しない。
- 月1回の件数・期限レビュー。現行D1は受付/配送状態を記録するが業務上の問い合わせ対応完了日を記録していないため、配送成功を対応完了とみなさない。期限経過は削除候補の読取確認と管理者の対応完了確認から始め、初回削除前に実装・テスト・復元/バックアップ/監査手順を確認する。配信事業者・メールボックス・バックアップの保持は別途整理。期限は現状強制されないため「自動削除済み」とは記載しない。
- D1管理者を限定し、本文をログ・チャット・Gitに出さない。保全データは非公開・暗号化して必要期間に限定。既存Flamingo履歴・QA履歴は無断移行/削除しない。プライバシーポリシーに受付項目、利用するサービス、保存方針、正しい窓口メールを反映する。メールボックス・配信事業者・バックアップの個別保存条件や法令との適合性は別途確認し、D1の方針だけで全コピーの削除を保証しない。

参考（2026-12-10確認）:
- https://developers.cloudflare.com/workers/configuration/routing/custom-domains/
- https://developers.cloudflare.com/dns/manage-dns-records/how-to/import-and-export/
- https://developers.cloudflare.com/workers/configuration/cron-triggers/
- https://developers.cloudflare.com/workers/versions-and-deployments/rollbacks/
