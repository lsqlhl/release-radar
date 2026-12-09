<p align="center">
  <b>简体中文</b> ·
  <a href="README_EN.md">English</a> ·
  <a href="README_JA.md">日本語</a> ·
  <a href="README_KO.md">한국어</a> ·
  <a href="README_ES.md">Español</a> ·
  <a href="README_RU.md">Русский</a>
</p>

# 🛰 release-radar

**GitHub Star 监控，包含 Release 通知**。自动跟踪你 Star 过的所有 GitHub 仓库，一旦有新版本发布，立刻将「仓库名 + 版本号 + 发布时间 + 更新日志摘要 + Release 链接」推送到你的微信或 Telegram。

> English: A self-hosted watcher that monitors **all your GitHub starred repos** for new releases and pushes version, release notes and links to WeCom (personal WeChat), ServerChan, PushPlus or Telegram — with a built-in web UI to toggle per-repo subscriptions.

## ✨ Features

- 🔄 **Auto-sync starred repos** — periodically fetches all your GitHub stars. Newly starred repos are tracked automatically; un-starred ones are removed
- 📦 **Monitor all by default, toggle freely** — per-repo notification switches, search, batch enable/disable, ⭐ pin "priority" repos, hide unwanted ones
- 🔔 **Rich notifications** — version number, publish time (local timezone), changelog digest (line limit configurable), direct Release link, version transition like `v1.4.296 → v1.4.297`
- ⚡ **Two push modes** — realtime per-release, or scheduled digest (e.g. daily 08:00 / 20:00 merged into one message); pinned repos stay realtime even in digest mode
- 🌐 **Built-in translation** — English changelogs auto-translated to Chinese via MyMemory (keyless) or Baidu Translate API (your own APPID/key), with caching and graceful fallback
- 📄 **Digest as file** — digest details packed into one `.md` document (WeCom file message) + one overview text message; no more chat flooding
- 📮 **Multi-channel** — WeCom self-built app (straight to personal WeChat) / WeCom group robot / ServerChan / PushPlus / Telegram; enable any combination, switch on the web UI
- 🔧 **Fully visual config** — GitHub token, all channel credentials, mode/interval/digest time are configured in the web Settings page; changes take effect immediately, keys are masked in API responses
- 🔍 **Powerful repo page** — instant search (repo/description/URL), sort by stars/pushed-at/last-checked, per-row latest log preview, batch selection mode
- 💰 **Quota-friendly** — conditional requests with ETag: GitHub 304 responses cost nothing; quota guard pauses rounds when remaining quota is low
- 🛡 **Security** — login rate-limiting (anti brute-force), server-side session cookies (HttpOnly, no real token stored in browser), security headers (anti-clickjacking / nosniff / no-referrer)
- 🐳 **Single-container deploy** — one `docker compose up -d --build`, all data in the `data/` volume, backup = copy the folder

## 🚀 Quick Start (Docker, recommended)

```bash
# 1. Get the code (git clone / unzip the source package), enter the project dir
cd release-radar

# 2. Create config — the only required field is the panel token
cp .env.example .env
sed -i "s/^ADMIN_TOKEN=.*/ADMIN_TOKEN=$(openssl rand -hex 16)/" .env   # or edit manually

# 3. Launch
docker compose up -d --build

# 4. Open the panel
#    http://<your-server-ip>:8620  (port configurable via RR_PORT)
#    Enter ADMIN_TOKEN on first visit
# 5. Everything else is configured visually on the Settings page:
#    GitHub Token → Save & sync stars;
#    Channels (WeCom / ServerChan / PushPlus / Telegram) → fill credentials → Save → Send test
#    All changes take effect immediately, no restart needed.
```

**One-shot installer** (source embedded, no download needed): upload `install.sh` (from the Release assets) to your server and run `bash install.sh` — it restores sources to `/opt/release-radar`, generates a random `ADMIN_TOKEN`, builds and starts the container, and prints the panel URL + token.

Handy ops commands:

```bash
docker compose logs -f release-radar   # runtime logs
docker compose restart                 # apply .env changes
docker compose up -d --build           # rebuild after code updates
# Backup: just archive the data/ directory (SQLite + all state)
```

> No server? Anything that runs Docker works: NAS, Raspberry Pi, home server, VPS. It only needs access to `api.github.com` and your notification channel APIs.

## ⚙️ Configuration Reference

### `.env` (only these)

| Variable | Required | Description |
|---|---|---|
| `ADMIN_TOKEN` | ✅ | Panel/API access token. Use a long random string (`openssl rand -hex 16`) |
| `RR_PORT` | — | Host port mapping, default 8620 |
| `TIMEZONE` | — | Default Asia/Shanghai; affects digest schedule and displayed times |
| `QUOTA_GUARD_MIN` | — | Skip a check round when remaining GitHub quota is below this (default 50, 0 = off) |
| `MYMEMORY_EMAIL` | — | MyMemory account email: raises daily translation quota from ~5k to 50k chars |
| `BASE_IMAGE` | — | Docker base image; set to a registry mirror if Docker Hub is unreachable |
| `PIP_INDEX_URL` | — | pip index; set to a mirror (e.g. Tsinghua) if pypi.org is slow/blocked |
| `GITHUB_API` | — | Advanced: change for GitHub Enterprise Server |

> Everything else — GitHub token, credentials & on/off switches of all 5 channels, push mode (realtime/digest), check & star-sync intervals, digest times, pre-release filter, changelog line limit, first-day baseline push, digest-as-file toggle, translation provider — is configured on the **web Settings page** and takes effect immediately.
> Credentials previously stored in `.env` (`GITHUB_TOKEN` / `WECOM_*` / `SERVERCHAN_SENDKEY` / `PUSHPLUS_TOKEN` / `TG_*`) are auto-imported on first start.

## 🔑 GitHub Token

1. Open <https://github.com/settings/tokens> → **Generate new token (classic)**
2. No scopes needed for public repos (star list + releases); check `repo` only if you also star private repos
3. Paste the `ghp_…` into Settings → GitHub Token → Save (effective immediately, no restart); then click **Save & sync stars**

**Quota ledger** (GitHub REST core):

| Mode | Limit | Notes |
|---|---|---|
| No token | 60 req/h | Enough for a quick trial only |
| With token | 5000 req/h | 1000 repos ≈ one round in 12 min — plenty |
| ETag 304 hit | **0 cost** | Most polling rounds are 304s; real consumption nears zero |

Built-in self-protection: a round is skipped when remaining quota < `QUOTA_GUARD_MIN`; the panel header shows live quota.

## 📮 Channel Setup Guides

### ① WeCom self-built app (recommended: free, unlimited, straight to personal WeChat)

1. Register WeCom (WeChat Work) at <https://work.weixin.qq.com> — personal registration is fine, no business license needed
2. Admin console → **Apps** → **Create app** (name anything, e.g. release-radar) → note the `AgentId` and `Secret`
3. **My Company** → **Company Info** → note the `Corp ID`
4. **Trusted IP**: app page → Enterprise Trusted IP → add your server IP. If the console asks for a "Trusted domain or receiving-message URL" first: use **plaintext mode**, generate Token + EncodingAESKey, put both into the panel's WeCom card (callback fields), set URL to `http://<server-ip>:8620/wecom_callback`, save — verification passes instantly, then the Trusted IP dialog accepts your IP
5. **Key step**: in the admin console → My Company → **WeChat Plugin**, scan the QR code with your personal WeChat to follow "微工作台" — after this, messages arrive **directly in personal WeChat**
6. Fill CorpID / AgentId / Secret in the panel (recipient defaults to `@all`) → Save → **Send test**

Message style is selectable per channel: **plain text** (visible in personal WeChat, recommended) or Markdown card (WeCom app only — personal WeChat shows "unsupported message type").

### ② WeCom group robot

Group chat → … → Group Robot → Add → copy the Webhook URL into the panel. Note: group messages are not visible in personal WeChat.

### ③ ServerChan

<https://sct.ftqq.com> → sign in with WeChat → copy SendKey. Free tier 5/day; pair with **digest mode**.

### ④ PushPlus

<https://pushplus.plus> → WeChat sign-in → copy token.

### ⑤ Telegram

Create a bot via @BotFather to get the token; message your bot once, then open `https://api.telegram.org/bot<TOKEN>/getUpdates` to find `chat.id`. Both fields go into the panel.
⚠️ The host must reach `api.telegram.org` (often blocked on mainland-China servers).

## 🖥 Web Panel

- **Repos page** — all monitored repos; switch = notify on/off; ⭐ = priority (still realtime in digest mode); search across name/description/URL; sort by notify-on/name, pushed-at, starred-at, last-checked; batch selection (enable/disable/hide); manually add any `owner/repo`; "Sync stars" / "Check now" buttons; each row shows ⭐ star count, latest tag, code-pushed time, last-checked time, and an expandable "latest changelog" preview (with one-click translation)
- **History page** — every push: channel, status, failure reason; pending messages are retried with the next digest
- **Settings page** — push mode (realtime/digest), check & star-sync intervals, digest times, pre-release filter, changelog line limit, first-day baseline push; GitHub token; translation service (MyMemory / Baidu) with guides; all 5 channels' credentials / toggles / one-click test — everything takes effect immediately

## 🔁 Push Modes

| | Realtime (default) | Digest |
|---|---|---|
| Trigger | pushed immediately when a new release is found | merged into one (or a few) messages at fixed times |
| Best for | few stars, time-sensitive | many stars, avoid flooding / low-quota channels |
| Mixing | ⭐ pinned repos always realtime | after switching to digest, normal repos go into the daily report |

**Digest output** (file mode, default): details → one `.md` file (overview table + full per-repo changelog + links) sent as a WeCom file message; then one overview text message (repo + version transition + publish time per line). Switch to text-paged mode any time in Settings.

## ❓ FAQ

- **No message received?** Check the History page first: an entry means a send-stage issue (use "Send test" on the Settings page to pinpoint); no entry means nothing new was found yet (use "Check now").
- **Repos that only push tags without releases?** Current version tracks GitHub Releases (covers most projects); tag-only repos aren't detected — a `tags.atom` fallback is on the roadmap.
- **Credentials changed but not effective?** All web-configured values take effect immediately. Only `ADMIN_TOKEN` lives in `.env` and needs a restart. The API never returns raw secrets — masked hints only.
- **Where is data? How to back up / migrate?** Everything is in `data/` (SQLite). Copy the folder = backup; drop it on a new host = migrate.
- **"GitHub quota insufficient" on the panel?** Without a token you share 60 req/h per egress IP. Configure a token (5000 req/h). Special networks can tune `QUOTA_GUARD_MIN` (0 = off).
- **Can't pull `python:3.12-slim` (mainland China)?** Set `BASE_IMAGE=docker.m.daocloud.io/library/python:3.12-slim` and `PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple` in `.env` (defaults remain official sources).

## 🛠 Local Development (without Docker)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # edit
uvicorn app.main:app --host 127.0.0.1 --port 8620
```

Python ≥ 3.10. Code map: `app/main.py` (web/API, auth & sessions) · `scheduler.py` (sync/check/digest jobs) · `github.py` (API client with ETag cache) · `notify.py` (channels & message building) · `translate.py` (MyMemory/Baidu translation with cache) · `db.py` (SQLite) · `static/index.html` (single-file frontend).

## 🗺 Roadmap

- [ ] Fallback monitoring for tag-only repos (tags.atom)
- [ ] Serverless mode via GitHub Actions
- [ ] Multi-user / multi-account
- [ ] Weekly digest report

## 📄 License

[MIT](LICENSE)
