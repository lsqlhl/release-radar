<p align="center">
  <a href="README.md">简体中文</a> ·
  <a href="README_EN.md">English</a> ·
  <b>日本語</b> ·
  <a href="README_KO.md">한국어</a> ·
  <a href="README_ES.md">Español</a> ·
  <a href="README_RU.md">Русский</a>
</p>

# 🛰 release-radar

**GitHub スター付きリポジトリのリリース監視 + WeChat / Telegram への通知**。Star したすべてのリポジトリを自動追跡し、新しいリリースが公開されると「リポジトリ名 + バージョン + 公開時刻 + 変更ログ + Release リンク」をすぐに WeChat や Telegram へPush します。

> English: A self-hosted watcher that monitors all your GitHub starred repos for new releases and pushes version, release notes and links to WeCom (personal WeChat), ServerChan, PushPlus or Telegram.

## ✨ 特徴

- 🔄 **スター自動同期** — GitHub の全スターを定期的に取得。新しく Star したリポジトリは自動で監視対象に追加、外れたら自動削除
- 📦 **デフォルト全監視・自由に ON/OFF** — リポジトリごとの通知スイッチ、検索、一括操作、⭐優先マーク、非表示
- 🔔 **リッチな通知** — バージョン、公開時刻（ローカルタイムゾーン）、変更ログ（行数制限可）、Release 直リンク、`v1.4.296 → v1.4.297` のようなバージョン遷移
- ⚡ **2 つの通知モード** — リアルタイム即時配信 / 定時ダイジェスト（例：毎日 8:00・20:00 に 1 通へ統合）。優先マーク付きリポジトリはダイジェスト中でも即時通知
- 🌐 **内蔵翻訳** — 英語の変更ログを中国語へ自動翻訳（MyMemory 無料 API / Baidu Translate API、キャッシュ付き）
- 📄 **ダイジェストをファイル化** — 明細を 1 つの `.md` ファイル（WeCom ファイルメッセージ）+ 1 件のサマリーテキストに圧縮し、チャットの乱雑化を防止
- 📮 **マルチチャンネル** — 企業微信アプリ（個人 WeChat へ直配）/ 企業微信グループロボット / ServerChan / PushPlus / Telegram。Web UI で自由に組み合わせ・切替
- 🔧 **完全ビジュアル設定** — GitHub トークン、全チャンネルの認証情報、モード・間隔・ダイジェスト時刻はすべて Web 設定画面で入力。保存した瞬間に反映、鍵はマスキング表示
- 🔍 **高機能リポジトリ一覧** — 即時検索（名前/説明/URL）、スター数・更新時刻・最終チェックでの並び替え、行ごとの最新ログ折りたたみ表示、一括選択モード
- 💰 **API 配額に優しい** — ETag 条件付きリクエストで 304 は消費ゼロ。配額低下時は自動で一時停止
- 🛡 **セキュリティ** — ログイン試行制限（総当たり防止）、サーバー側セッション Cookie（HttpOnly、実トークンはブラウザに保存しない）、セキュリティヘッダ
- 🐳 **シングルコンテナ導入** — `docker compose up -d --build` 一発。データはすべて `data/` ボリューム、バックアップはフォルダコピー

## 🚀 クイックスタート（Docker 推奨）

```bash
# 1. コード取得（git clone / zip 解凍）、プロジェクトディレクトリへ
cd release-radar

# 2. 設定ファイル作成（必須項目はパネルトークンのみ）
cp .env.example .env
sed -i "s/^ADMIN_TOKEN=.*/ADMIN_TOKEN=$(openssl rand -hex 16)/" .env

# 3. 起動
docker compose up -d --build

# 4. 管理画面を開く
#    http://<サーバーIP>:8620 （ポートは RR_PORT で変更可）
#    初回アクセス時に ADMIN_TOKEN を入力
# 5. 以降はすべて設定画面でビジュアル設定：
#    GitHub トークン → 保存してスター同期
#    チャンネル（WeCom / ServerChan / PushPlus / Telegram）→ 認証情報入力 → 保存 → テスト送信
```

**ワンショットインストーラー**（ソース同梱、追加ダウンロード不要）：Release 添付の `install.sh` をサーバーへ置いて `bash install.sh` で、ソース展開 → ランダムな `ADMIN_TOKEN` 生成 → コンテナ構築・起動 → パネル URL とトークン表示まで自動実行。

運用コマンド：

```bash
docker compose logs -f release-radar   # ログ
docker compose restart                 # .env 変更を反映
docker compose up -d --build           # コード更新後に再構築
# バックアップ：data/ ディレクトリを丸ごとコピーするだけ
```

> サーバーがなくても、Docker が動く環境（NAS、Raspberry Pi、自宅サーバー、VPS）ならどこでも可。`api.github.com` と通知先 API に到達できれば OK です。

## ⚙️ 設定リファレンス

### `.env`（この 8 項目のみ）

| 変数 | 必須 | 説明 |
|---|---|---|
| `ADMIN_TOKEN` | ✅ | パネル/API のアクセストークン。長いランダム文字列を推奨（`openssl rand -hex 16`） |
| `RR_PORT` | — | ホスト側ポート、既定 8620 |
| `TIMEZONE` | — | 既定 Asia/Shanghai。ダイジェスト時刻や表示時刻に影響 |
| `QUOTA_GUARD_MIN` | — | GitHub 残り配額がこの値未満ならチェックを一時停止（既定 50、0 = 無効） |
| `MYMEMORY_EMAIL` | — | MyMemory のアカウントメール。1 日あたりの翻訳上限が約 5k → 50k 文字に拡大 |
| `BASE_IMAGE` | — | Docker ベースイメージ。Docker Hub に繋がらない場合はミラーを指定 |
| `PIP_INDEX_URL` | — | pip ミラー（例：清華大学）。pypi.org が遅い/不通のときに指定 |
| `GITHUB_API` | — | 上級者向け：GitHub Enterprise Server で変更 |

> それ以外 — GitHub トークン、5 チャンネルの認証情報と ON/OFF、通知モード（リアルタイム/ダイジェスト）、チェック間隔・スター同期間隔、ダイジェスト時刻、プレリリース扱い、ログ行数上限、初回ベースライン通知、ダイジェストのファイル化、翻訳プロバイダ — はすべて **Web 設定画面**で設定し、即時反映されます。
> 旧バージョンで `.env` に書いていた認証情報（`GITHUB_TOKEN` / `WECOM_*` / `SERVERCHAN_SENDKEY` / `PUSHPLUS_TOKEN` / `TG_*`）は初回起動時に自動取り込みます。

## 🔑 GitHub トークン

1. <https://github.com/settings/tokens> → **Generate new token (classic)**
2. 公開リポジトリのみ監視するなら権限チェックは**不要**。プライベートリポジトリのスターも監視する場合のみ `repo` にチェック
3. 発行された `ghp_…` を設定画面 → GitHub トークンへ貼り付け → 保存（即時反映）。続けて「保存してスター同期」を押すと全スターが取得されます

**配額の目安**：

| モード | 上限 | 備考 |
|---|---|---|
| トークンなし | 60 req/h | お試し用 |
| トークンあり | 5000 req/h | 1000 リポジトリでも 12 分で 1 周可能 |
| ETag 304 ヒット | **0 消費** | 大半のポーリングは 304。実消費はほぼゼロ |

残り配額が `QUOTA_GUARD_MIN` 未満になると自動で 1 周スキップ。パネル上部に現在の配額を常時表示します。

## 📮 チャンネル設定ガイド

### ① 企業微信（WeCom）自建アプリ（推奨：無料・件数無制限・個人 WeChat に直接届く）

1. <https://work.weixin.qq.com> で WeCom を登録（個人登録可、営業許可証不要）
2. 管理画面 → **アプリ管理** → **アプリ作成**（名前は自由）→ `AgentId` と `Secret` を控える
3. **我的企業（自社情報）** → **企業情報** → `企業ID（CorpID）` を控える
4. **信頼済み IP**：アプリページ → Enterprise Trusted IP → サーバー IP を追加。「信頼ドメインまたは受信メッセージ URL を先に設定してください」と出たら：**平文モード**を選び、Token + EncodingAESKey を生成してパネルの WeCom カード（コールバック欄）に入力、URL は `http://<サーバーIP>:8620/wecom_callback`、保存すると即検証通過 → 信頼済み IP の設定が受け付けられます
5. **重要**：管理画面 → 自社情報 → **微信プラグイン** の QR コードを個人 WeChat でスキャンし「微工作台」をフォロー — これでメッセージが**個人 WeChat に直接届く**ようになります
6. パネルに CorpID / AgentId / Secret を入力（宛先は既定 `@all`）→ 保存 → **テスト送信**

メッセージ形式は選択可能：**テキスト**（個人 WeChat でも閲覧可・推奨）/ Markdown カード（WeCom アプリ専用。個人 WeChat では「未対応のメッセージタイプ」と表示）。

### ② WeCom グループロボット

グループチャット → … → グループロボット → 追加 → Webhook URL をパネルへ。※グループメッセージは個人 WeChat には表示されません。

### ③ ServerChan

<https://sct.ftqq.com> → WeChat ログイン → SendKey をコピー。無料枠 5 件/日。**ダイジェストモード**との併用を推奨。

### ④ PushPlus

<https://pushplus.plus> → WeChat ログイン → トークンをコピー。

### ⑤ Telegram

@BotFather で Bot を作成しトークン取得 → Bot に 1 件メッセージ送信 → `https://api.telegram.org/bot<TOKEN>/getUpdates` で `chat.id` を確認。2 項目をパネルへ。
⚠️ ホストから `api.telegram.org` に到達できる必要があります（中国本土サーバーでは多くの場合ブロックされます）。

## 🖥 Web パネル

- **リポジトリ** — 監視対象一覧。スイッチ＝通知 ON/OFF、⭐＝優先（ダイジェスト中も即時）、名前/説明/URL を横断検索、スター数/更新時刻/最終チェックで並び替え、一括選択（有効化/無効化/非表示）、`owner/repo` 手動追加、「スター同期」「今すぐチェック」ボタン、行ごとに ⭐スター数・最新タグ・コード更新時刻・最終チェック時刻・折りたたみ式の最新ログ（ワンクリック翻訳）
- **履歴** — 全送信記録：チャンネル、結果、失敗理由。未送信メッセージは次回ダイジェストで再送
- **設定** — 通知モード、チェック間隔・スター同期間隔、ダイジェスト時刻、プレリリース扱い、ログ行数、初回ベースライン通知、GitHub トークン、翻訳サービス（MyMemory / Baidu）とガイド、全チャンネルの認証情報・スイッチ・ワンクリックテスト — すべて即時反映

## 🔁 通知モード

| | リアルタイム（既定） | ダイジェスト |
|---|---|---|
| トリガー | 新リリース検知時に即送信 | 指定時刻に 1〜数通へ統合 |
| 向いている場面 | スターが少ない・即時性重視 | スターが多い・通知の洪水を避けたい |
| 混在 | ⭐優先リポジトリは常に即時 | ダイジェスト切替後は通常リポジトリが日次レポートへ |

**ダイジェストの出力**（ファイルモード既定）：明細 → 1 つの `.md` ファイル（サマリーテーブル + 全リポジトリのログ + リンク）を WeCom ファイルメッセージで送信 → 続けてサマリーテキスト 1 通。設定でテキスト分割モードへいつでも戻せます。

## ❓ FAQ

- **メッセージが届かない** — 先に「履歴」を確認：記録あり＝送信段階の問題（設定画面の「テスト送信」で切り分け）、記録なし＝新リリース未検出（「今すぐチェック」を実行）。
- **Release を作らずタグだけ打つリポジトリは？** 現在は GitHub Releases を監視対象としています（大半のプロジェクトをカバー）。タグ専用リポジトリの `tags.atom` フォールバックは Roadmap に記載。
- **認証情報を変えたのに反映されない** — Web 設定は即時反映です。`.env` にあるのは `ADMIN_TOKEN` のみで、これだけ再起動が必要。API は鍵を必ずマスキングして返します。
- **データはどこ？ バックアップ/移行は？** すべて `data/` 内（SQLite）。フォルダコピーがそのままバックアップ、新ホストへ置けば移行完了。
- **パネルに「GitHub 配額不足」と出る** — トークンなしでは出口 IP 共有で 60 req/h。トークンを設定してください（5000 req/h）。特殊なネットワークでは `QUOTA_GUARD_MIN` で調整（0 = 無効）。
- **`python:3.12-slim` が引けない（中国本土など）** — `.env` に `BASE_IMAGE=docker.m.daocloud.io/library/python:3.12-slim` と `PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple` を設定（既定は公式ソースのまま）。

## 🛠 ローカル開発（Docker なし）

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # 編集
uvicorn app.main:app --host 127.0.0.1 --port 8620
```

Python ≥ 3.10。コード構成：`app/main.py`（Web/API、認証とセッション）· `scheduler.py`（同期/チェック/ダイジェスト）· `github.py`（ETag キャッシュ付き API クライアント）· `notify.py`（チャンネルとメッセージ構築）· `translate.py`（MyMemory/Baidu 翻訳＋キャッシュ）· `db.py`（SQLite）· `static/index.html`（単一ファイルフロントエンド）。

## 🗺 Roadmap

- [ ] タグのみのリポジトリ監視フォールバック（tags.atom）
- [ ] GitHub Actions によるサーバーレスモード
- [ ] マルチユーザー / マルチアカウント
- [ ] 週次ダイジェストレポート

## 📄 ライセンス

[MIT](LICENSE)
