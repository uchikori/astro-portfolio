# ロリポップ解約前の既存ホスト棚卸し（2026-12-10）

## 判定

**解約可能とは判定できない。** 公開中の別サイト、アクセス拒否状態の開発用ホスト、ワイルドカード、メール用MX、移行前の旧CMSが存在する。今回の確認は公開DNSと各既知ホストのルートHTTP(S)応答に限る。利用頻度、契約上の帰属、管理者、データの内容、非公開用途、廃止の可否を証明するものではない。

## 根拠・確認範囲

- 2026-12-10取得のCloudflare公式BINDエクスポート（22レコード、Git除外の `backups/local-cms-ops/dns-rollback-20261210.txt`）を再確認。SHA-256は移行計画記載値と一致した。IP・メールポリシーの値は本書に転載しない。
- 同日のGoogle Public DNS over HTTPSで、既知のホストのA、メール用2ホストのA/AAAA/MX、リテラルのワイルドカードAを照会。DNS応答はすべてNOERROR。対象のAはバックアップ中の旧CMSと同じ値だった。
- HTTP(S)は下表の明示名5ホストのルート `/` のみ、各方式1回のGET。ステータス、リダイレクト先（クエリ・フラグメント除外）、HTML titleのみを確認した。自動リダイレクト追跡、認証、ディレクトリ探索、任意のサブドメインの列挙、フォーム送信、SMTP接続、設定変更は実施していない。ワイルドカード自体は個別のHTTPホストではないため、未知の名前を生成してアクセスしていない。
- プロジェクトの `migration-plan-20261209.md`（初期調査、DNS保全、解約条件）、`worker/README.md`（本番切替・ロールバック）、`astro.config.mjs`（従来CMSの画像配信元）、静的CMS監査・変換スクリプトを参照した。

## 既存ホスト

| ホスト | バックアップと現行公開DNS | HTTP / HTTPS（ルート） | 判定と解約前の扱い |
|---|---|---|---|
| `nakamura-dev.uchiwa-design.net` | 非proxy A、旧CMSと同一の接続先。現行A 1件、バックアップ一致 | 403 / 403。title: `403 Error - Forbidden` | サーバーは応答。実際の用途、保護されたコンテンツ、保全要否は不明。403を廃止可能と解釈しない。 |
| `unitygame.uchiwa-design.net` | 非proxy A、旧CMSと同一の接続先。現行A 1件、バックアップ一致 | 200 / 200。title: `Unity WebGL Player \| RollBallUnityChan` | **公開ページの稼働確認済み**。WebGL資産・設定等の保全と代替ホストでの実動作確認、または明示の廃止承認が必要。ゲームのロード・プレイは未検証。 |
| `*.uchiwa-design.net` | 非proxy A、旧CMSと同一の接続先。現行のリテラルA 1件、バックアップ一致 | 対象外（個別のホスト名ではない） | ワイルドカードDNSの存在を確認。対象の実ホスト・仮想ホスト・証明書・用途は不明。未使用とは判断しない。 |
| `ml.uchiwa-design.net` | ロリポップ向けMXとTXT。現行MX 1件もロリポップ向け。A/AAAA応答なし（NOERROR） | HTTP/HTTPSとも名前解決できず。ステータス・title取得不可 | メール用DNS依存あり。実際のメーリングリスト・メール配送・管理者・利用者・履歴は未確認。Web応答がないことはメールの不使用を示さない。 |
| `mm.uchiwa-design.net` | ロリポップ向けMXとTXT。現行MX 1件もロリポップ向け。A/AAAA応答なし（NOERROR） | HTTP/HTTPSとも名前解決できず。ステータス・title取得不可 | メール用DNS依存あり。実際のメールマガジン等の運用・配信履歴は未確認。Web応答がないことはメールの不使用を示さない。 |
| `shin-pf.uchiwa-design.net` | 非proxy A。現行A 1件、バックアップ一致 | HTTP 301 → 同ホストのHTTPSルート。HTTPS 200。titleの判読可能部分: `UCHIWA Creative Studio.`（日本語部分は文字コードの不一致で判読不可） | **旧CMSの公開ルート応答確認済み**。既存公開サイト・ロールバック用の依存を維持する。移行後の静的成果物で旧CMS参照0という検査結果は、旧環境の全利用者の依存解消を意味しない。 |

補足: バックアップではapexのAは上記旧CMS群とは異なる接続先、wwwのCNAMEはVercel、apexのMXはCloudflare。apexメールの受信移行とml/mmの別名メール用MXは独立した依存関係であり、apexの受信確認だけで後者の廃止は認められない。SMTP2GO用CNAME等もバックアップに存在するが、今回は変更や送信試験を行っていない。

## ロリポップ契約内の全量棚卸し

既存のローカル移行資料には、契約内ドメイン・サブドメイン・DB・FTP・メールボックス全量は未確認との記載がある（移行計画の初期調査および解約条件）。プロジェクト内の既存資料とバックアップのファイル名を調べたが、これらの完全な管理画面エクスポートや既存の全量棚卸し表は確認できなかった。DNSバックアップはゾーン内のレコード保全であって、ロリポップ契約全体の資産一覧ではない。今回は管理画面へログインせず、別契約・別ドメイン・DNSに現れないデータの不存在は未確認とする。

## 解約判定までに残る確認

1. 契約内の独自ドメイン・サブドメイン・公開フォルダ、FTP/SFTPアカウント、データベース、メールアカウント、ml/mm設定、定期実行・その他サービスを管理画面の既存情報から全量照合する。秘密や個人情報を含む原本はGit外の安全な場所に保管する。
2. `unitygame` の成果物・設定を保全し、必要なら代替配信で実動作確認。 `nakamura-dev` とワイルドカードの用途および各ホストの管理・利用実態を確認し、移行先または廃止の明示承認を得る。アクセスログの有無だけで不要と断定しない。
3. ml/mmに対応する契約内設定・利用実態・配送経路・必要な履歴を確認し、必要な移行・受信/配信検証または廃止承認を得る。apex、SMTP2GO等の既存メールレコードは別途維持する。
4. 旧CMS、既存Vercel、本番URL、メディア、フォーム、メール、必要な別サービスのバックアップと切り戻し手順を確認し、本番切替後の安定運用・旧環境停止試験・依存解消を確認してから契約解約を個別承認する。

本書は2026-12-10の観測結果。DNSやサービス状態は将来変わり得るため、切替・解約直前に再照合する。今回はDNS、本番Worker、ロリポップ契約・管理画面、旧CMS、メール設定、Gitの履歴を変更していない。

## 2026-12-11 再確認・解約前の次工程

- wwwは新Cloudflare本番（HTTPS 200、production markerあり）。apexのHTTP/HTTPSは旧Apacheの301でwwwへ転送。実記事パスとクエリも保持されることを確認。apexは依然として旧転送基盤依存であり、wwwの移行だけで廃止可能とはならない。
- unitygameのHTTPSルート200（Unity WebGL Player | RollBallUnityChan）、nakamura-devは403、旧CMS shin-pfは今回403（前日200）。403はデータ消失・利用終了の証明ではない。旧CMSはバックアップとロールバック依存を引き続き保護する。
- apex移行案（未実行・個別承認待ち）：公式Cloudflare Single Redirectsのroot-to-www例に従い、完全一致条件 `http.host eq "uchiwa-design.net"`、転送先 `concat("https://www.uchiwa-design.net", http.request.uri.path)`、クエリ保持、最終301。旧apex A/TTL/proxyとルール順序、TLS、無料枠を確認・保存し、apexのみに適用する。公式仕様上、対象DNSのproxyが必要。既存apexのWeb以外への依存（メールのMX先・FTP等）を確認してから、テスト時302、HTTP/HTTPSと複数パス/クエリ確認後301にする。異常時は当該ルールのみ無効化し、旧apexのA/TTL/proxyを復元。www・MX/TXT・他サブドメインは変更しない。参考 https://developers.cloudflare.com/rules/url-forwarding/examples/redirect-root-to-www/ および https://developers.cloudflare.com/rules/url-forwarding/single-redirects/settings/ 。
- 契約全量棚卸しを先行する。公式ユーザー専用ページ https://user.lolipop.jp/ を開いたがログイン画面のため管理画面未確認。ユーザー自身によるログインが必要。閲覧のみで契約の更新日・解約期限・ドメイン維持費への影響、独自ドメイン/サブドメイン/公開フォルダ、DB、FTP、メールボックス/転送/メーリングリスト/メールマガジン、Cronとバックアップを確認する。個別のパスワードや秘密値は取得・表示・記録しない。公式メニュー https://lolipop.jp/manual/user/menu/ 。

## 2026-12-11 ログイン後の管理画面棚卸し

ユーザーがログイン。公式管理画面とFTPの一覧を閲覧のみで確認した。契約、更新、DNS、ファイル、DB、メールの設定変更・削除は実行していない。

| 項目 | 確認結果・保全要件 |
|---|---|
| 契約 | ライト、月額605円。2026-12-11〜2027-01-10分は入金確認済み。クレジットカード自動更新有効、次回決済2027-01-08、解除期限2027-01-07。自動更新解除・解約は未実施。独自ドメインのレジストラ契約・更新費への影響は別途確認。 |
| 独自ドメイン | uchiwa-design.net 1件、公開フォルダ root。 |
| サブドメイン | www、nakamura-dev、shin-pf、unitygame の4件。wwwの公開フォルダ欄は一覧上空欄、他3件は各同名。 |
| FTP最上位 | nakamura-dev、root、shin-pf、unitygame の4フォルダと welcome.html。nakamura-devの一覧は空、rootには .htaccess 1ファイル（347 bytes）。空フォルダの用途/将来利用はユーザー確認。 |
| MySQL | 8.4、DB 1件、166MB。WP移行バックアップは存在するが独立した全SQLエクスポート/復元検証と旧サーバー全ファイルの保全は未完。DB識別子は本書へ転載しない。 |
| ディスク | ファイル・フォルダ22,507、Web 2746.664MB、Mail 52.348MB、DB 166MB、合計2965.012MB。バックアップ有料オプション未契約。 |
| メール | info@uchiwa-design.net 1,579件/52.35MB。初期ドメインのinfoは受信無効、0件。過去メールのThunderbirdローカルフォルダまたは独立アーカイブとの完全照合・保全が必要。IMAPキャッシュのみをバックアップとみなさない。 |
| ML/MM | メーリングリスト未作成、メールマガジン未作成。対応するDNSは旧設定残存と判断できるが、削除は別途承認。 |
| Cron | 設定可能5件中残5件、旧サーバーCron登録0。WP内部Cronの不存在を意味しない。 |

Unity公開ファイルはFTP一覧の既知19ファイル（index.html、default_page.png、Build 6、TemplateData 11）をHTTPSで取得、各FTP表示バイト数と19/19一致、総15,350,724 bytes、各SHA-256とContent-Type/Encodingを記録。private ops `unitygame-public-backup-20261211T010000Z/manifest.json` と `public/`。最大ファイル8,640,837 bytes。旧サーバーの .user.ini（3986 bytes）は公開取得対象外で、FTP経由の全ファイル保全・Unityゲーム実プレイ検証・代替ホスト公開は未実施。公開継続または廃止を確認し、必要なら別の静的配信環境へ移す。ソースプロジェクトの保全とは区別する。

解約前優先順位: (1) 旧メール1,579件の独立アーカイブ照合・必要に応じてコピー、(2) 旧Webファイル/DBの完全保全と復元確認、(3) apex転送の独立化、Unity/nakamura-dev等の継続・廃止判断、(4) PC完全停止試験、メール/Thunderbird経路・ドメイン更新契約の最終確認、(5) 2027-01-07までに自動更新停止の明示承認を得る。解約はデータ消失や停止に関わるので別途明示承認を必要とする。期限までに安全条件を満たさない場合は契約維持を優先。

### 最新方針（2026-12-11、上記の追加保全要件に優先）

ユーザー指示「今ロリポップ上にあるサイトデータやメールデータは基本無視して良いです」。旧Web/DB/メールの追加全量取得・過去メール照合・個別復元試験を原則省略し、旧資産の移行そのものを解約前の必須条件としない。既に保全したWP/Unity/DNS等のバックアップと現行Local CMS・新本番D1・現行メールを維持する。未取得の旧データが失われ得ることは明記する。指示は旧データの追加保全省略であり、現役の公開URL・メール送受信への影響容認、DNS変更や契約解除・データ削除の明示承認とは区別する。

優先順を (1) apex転送の独立化と切り戻し準備、(2) 現行メール受信・SMTP/Thunderbird経路とドメイン更新契約の独立性確認、(3) 旧サブドメインの必要性・リンク依存の確認と扱い決定、(4) PC停止試験（延期中）と最終確認、(5) 自動更新解除・解約の個別承認へ変更する。自動更新解除期限2027-01-07は維持。旧ファイル・メールの新規取得、削除、契約変更は本指示を理由に実行しない。


## 2026-12-11: apex の Cloudflare 転送への移行

- 旧ロリポップ Apache に依存していた www なしの apex 転送を Cloudflare Single Redirects に移行。ルール `Apex to www - UCHIWA`、ID `9312bd2c101541d58ad04dbebf988598`、条件 `(http.host eq "uchiwa-design.net")`、転送先式 `concat("https://www.uchiwa-design.net", http.request.uri.path)`、クエリ保持。302試験後に301へ確定。
- apex A はプロキシ有効、TTL自動、オリジン不要の予約アドレス 192.0.2.0。HTTP/HTTPS各6パス、302・301とも12/12合格、Location完全一致。www主要5URL HTTP200、production marker確認。apex robots.txt は Cloudflare Managed robots のHTTP200、cdn-cgiも管理側例外。Workerはwww-only。
- 変更前BIND export `dns-before-apex-20261211T010759Z.txt` SHA-256 `50aa6dc89345cc5370160e11dc6bf74df37762719c75303bb2bd3493a25c4b7a`。変更後 `dns-after-apex-20261211.txt` SHA-256 `ab4de217fe6568949a35d4aa5c1c2002dab5fec99ffa73d62a6f983c3cec6214`。SOA除外で削除1・追加1・不変19、apex Aのみ変更。証跡 `apex-redirect-verification-20261211.json`。

## 2026-12-11: 現行メールと旧DNSの確認

- Thunderbirdの設定を読み取り確認。Gmail IMAP imap.gmail.com:993 OAuth2、Gmail identity smtp.gmail.com:465、info identity mail.smtp2go.com:587 STARTTLS。Local Folders以外に旧ロリポップIMAP/SMTP設定なし。パスワードや本文は取得していない。新規実送信未実施。
- Cloudflare Email Routing有効、info@uchiwa-design.net をGmailへ転送する有効ルール1件、検証済み転送先1件、catch-all無効。Activity logで外部実メール・問い合わせ管理者通知・監視QAの転送を確認。Gmail側で2026-12-08以降の対象受信18件を確認。D1本番問い合わせ1件の両配送leg submitted、管理者受信確認済み、自動返信の個別受信箱到着未確認。
- MX3件はCloudflare、NSはbrit.ns.cloudflare.com / david.ns.cloudflare.com、SMTP2GO return/tracking/DKIM CNAME3件も一致。apex SPF旧ロリポップincludeを整理候補とし、Cloudflare include、SMTP2GOの委任、DMARC、Cloudflare DKIMは維持。
- 廃止候補はnakamura-dev、shin-pf、unitygame、ワイルドカードのA4件、ml/mmのMX/TXT計4件、apex SPF旧include。旧Unity公開中、取得済みバックアップあり。現行distの旧ホスト文字列参照0件、外部参照未確認。旧公開停止は明示承認後とする。

## 2026-12-11: 独自ドメインの契約確認

- Verisign RDAP: 登録2020-07-14、満了2027-07-14T13:21:13Z、registrar GMO Internet Group d/b/a Onamae.com (IANA49)、Cloudflare NS。2026-06-14 JSTのムームードメイン更新支払メールも照合。
- ユーザーログイン後、ムームードメイン管理画面のドメイン一覧・詳細・自動更新一覧を確認。uchiwa-design.net取得済み、2027-07-14まで、クレジットカード自動更新有効。取得792円、以降各年1,628円、1,628円、1,944円、2,035円、2,258円、2,327円（2026-07-15〜2027-07-14）、全件支払済み。次回料金未確定。公式価格一覧 https://muumuu-domain.com/domain/price の基本更新料金に変動するサービス維持調整費が加わるため直近実績を参考とする。
- NS設定は弊社サービス以外、Cloudflareの2件。ロリポップはライトプラン月605円、2027-01-10満了、当初次回決済2027-01-08、解除期限2027-01-07。無料ドメイン特典対象外。独自ドメインは独立契約・別決済で移管不要。二要素認証未設定は任意の安全強化として推奨するが変更なし。
- 公式解約案内 https://support.lolipop.jp/hc/ja/articles/11663589117843 。支払済み期間満了まで利用可能。旧データの追加保全はユーザー指示により省略、取得済みバックアップは維持。PC完全停止試験は延期。

## 2026-12-11: 承認済み旧DNS整理完了

ユーザーが旧Unityゲーム・旧WordPress等の公開停止を含むDNS整理、ロリポップ自動更新解除・解約を「OKです」と承認。
- 直前BIND export `dns-before-legacy-cleanup-20261211.txt` SHA-256 `9850f6795230b1ab6c7372fef15c31b98bf789c057b8a3288738113b60bf5809`。apex移行後とSOA以外20レコード完全一致。
- Cloudflare公式UIで旧A4件（nakamura-dev、shin-pf、unitygame、ワイルドカード）、ml/mmのMX/TXT各2件を削除。apex SPFから `include:_spf.lolipop.jp` のみ除去、`v=spf1 include:_spf.mx.cloudflare.net ~all` に変更。
- 変更後BIND export `dns-after-legacy-cleanup-20261211.txt` SHA-256 `0567081bfbe212e62fa1564a2d0fa5fe69c976f0f673c12cdb2f3397010fc940`。SOA除外20→12レコード、削除9・追加1・不変11。承認範囲に完全一致。NS、apex A、現行MX、SMTP2GO CNAME、DKIM、DMARC維持。
- www主要5URL HTTP200、production marker確認、apex HTTP/HTTPS各1件301・Location完全一致。権威DNS MX3、SPF1、SMTP2GO CNAME3照合合格。追加メール送信なし。
- この時点でロリポップログインが切れたため解約は再ログイン後に続行。本番Worker、旧Vercel、Local、取得済みバックアップは変更なし。

## 2026-12-11: ロリポップ解約受付・自動更新解除・最終検証完了

- 再ログイン後、公式ユーザー専用ページのユーザー設定→アカウント情報→解約フォームを使用。終了日2027-01-10、終了日まで有効、残期間返金なしを照合。理由は「他社のレンタルサーバーやサービスへ乗り換える」を選択し、承認済み解約を確定。
- 完了画面（mode=upd_end&exec=2）で「解約手続きは正常に終了しました。」、アカウント情報（mode=account）で「解約済み （2027/01/10までご利用いただけます）」を確認。
- 契約・お支払い（mode=contract）で自動更新未設定の決済方法選択画面を確認。自動更新設定中・次回決済日2027-01-08の表示は消失。カード情報削除、契約再開等の操作なし。
- ムームードメインの独自ドメイン契約・自動更新・Cloudflare NSは維持。旧サーバーの実際の終了は契約満了後で未到来。取得済みバックアップ保持。
- 解約受付後の実検証: sitemap掲載77/77 URL HTTP200・Cloudflare・production marker、主要5/5 HTTP200 Cloudflare、apex HTTP/HTTPS各6パス計12/12 HTTP301・Location完全一致・Cloudflare。権威DNS MX3、SPF1、SMTP2GO CNAME3も合格。証跡 `backups/local-cms-ops/final-cancellation-verification-20261211.json`（リポジトリルート基準）。
- 年間削減見込み7,260円（月605円×12）。ドメイン前回支払2,327円、将来料金と無料枠利用状況に依存。PC完全停止試験はユーザー指示で延期。Thunderbird新規実送信、本番自動返信の個別受信箱到着、広告実表示は未確認。旧Vercel・候補/QA環境削除、master統合、pushはこの時点で未実施。
- 承認済みの公開移行、DNS整理、解約受付は完了。今後の本番更新は正式live configとworker/README.mdの手順を利用。契約満了後の実停止確認は別工程。

## 移行記録の文字コード修復

上記5節はPowerShell経由の文字コード変換により日本語が疑問符へ置換されていたため、作業時の確認結果・承認内容・保存済み証跡から再構成した。原文の逐語復元ではない。旧版はGit履歴と非公開バックアップに保持。
