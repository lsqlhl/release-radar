<p align="center">
  <b>简体中文</b> ·
  <a href="README_EN.md">English</a> ·
  <a href="README_JA.md">日本語</a> ·
  <a href="README_KO.md">한국어</a> ·
  <a href="README_ES.md">Español</a> ·
  <a href="README_RU.md">Русский</a>
</p>

# 🛰 release-radar

**GitHub 星标仓库 Release 监控 + 微信 / Telegram 推送**。自动跟踪你 Star 过的所有仓库，一旦发布新版本，立刻把「仓库名 + 版本号 + 发布时间 + 更新日志摘要 + Release 链接」推送到你的微信或 Telegram。

> English: A self-hosted watcher that monitors **all your GitHub starred repos** for new releases and pushes version, release notes and links to WeCom (personal WeChat), ServerChan, PushPlus or Telegram — with a built-in web UI to toggle per-repo subscriptions.

## ✨ 特性

- 🔄 **自动同步星标列表**：定时拉取你 GitHub 账号的全部 Star，新 Star 的仓库自动纳入监控，取消 Star 自动移出
- 📦 **默认监控全部，支持自由勾选**：每个仓库独立开关，可搜索、批量开/关、⭐标记「重点」、隐藏不关心的仓库
- 🔔 **推送内容完整**：版本号、发布时间（本地时区）、更新日志摘要（可配置截断行数）、Release 直链
- ⚡ **两种推送节奏**：实时逐条 / 定时汇总（如每天 8:00、20:00 合并成一条日报），重点仓库在汇总模式下仍实时提醒
- 📮 **多通道并行**：企业微信自建应用（直达个人微信）/ 企微群机器人 / Server酱 / PushPlus / Telegram，任意组合
- 🔧 **全可视化配置**：GitHub Token、全部渠道凭据与启停开关、推送模式/间隔/汇总时间都在 Web 设置页填写，密钥遮蔽显示、逐渠道一键测试，保存即时生效
- 💰 **省配额设计**：ETag 条件请求，GitHub 返回 304 时不计入每小时限额；配额低于阈值自动暂停本轮（阈值可配）
- 🖥 **自带 Web 管理页**：仓库开关、推送历史、通道测试、间隔/模式调整，改完即时生效
- 🐳 **单容器部署**：一条 `docker compose up -d --build` 跑起来，数据全部落在 `data/` 卷，备份即拷贝

## 🚀 快速开始（Docker，推荐）

```bash
# 1. 拿到代码（git clone 你的仓库 / 解压源码包均可），进入项目目录
cd release-radar

# 2. 生成配置（唯一必填项是面板访问令牌）
cp .env.example .env
sed -i "s/^ADMIN_TOKEN=.*/ADMIN_TOKEN=$(openssl rand -hex 16)/" .env   # 或手动 vim 修改

# 3. 启动
docker compose up -d --build

# 4. 打开管理面板 http://你的服务器IP:8620（端口可用 RR_PORT 修改），输入 ADMIN_TOKEN
# 5. 在「设置」页可视化完成一切：GitHub Token → 保存并同步星标；
#    通知渠道（企业微信 / Server酱 / PushPlus / TG）→ 填写凭据 → 保存 → 发送测试
#    所有配置保存即时生效，无需重启
```

常用运维命令：

```bash
docker compose logs -f release-radar   # 看运行日志
docker compose restart                 # 修改 .env 后重启生效
docker compose up -d --build           # 更新代码后重建
# 备份：直接打包 data/ 目录即可（SQLite + 全部状态）
```

> 没有服务器？任何能跑 Docker 的地方都可以：NAS、树莓派、家宽小主机、VPS。只需保证它能访问 `api.github.com` 和所选通知通道的 API。

## ⚙️ 配置参考

### .env（仅此几项）

| 变量 | 必填 | 说明 |
|---|---|---|
| `ADMIN_TOKEN` | ✅ | Web 面板与 API 的访问令牌，务必使用长随机串（`openssl rand -hex 16`） |
| `RR_PORT` | — | 宿主机映射端口，默认 8620 |
| `TIMEZONE` | — | 默认 Asia/Shanghai，影响汇总定时与时间显示 |
| `QUOTA_GUARD_MIN` | — | GitHub 剩余配额低于该值时跳过本轮检查（默认 50，0 = 关闭） |
| `GITHUB_API` | — | 进阶：GitHub 企业版可改 API 地址 |

> 除此之外的一切 —— GitHub Token、五个渠道的凭据与启停开关、推送模式（实时/汇总）、检查与星标同步间隔、汇总时间点、Pre-release 过滤、日志截断行数、首日基线推送 —— 全部在 **Web 设置页**可视化配置，保存即时生效。
> 旧版本写在 `.env` 里的渠道凭据（`GITHUB_TOKEN` / `WECOM_*` / `SERVERCHAN_SENDKEY` / `PUSHPLUS_TOKEN` / `TG_*`）会在首次启动时自动导入，无需手动迁移。

## 🔑 GitHub Token 配置

1. 打开 <https://github.com/settings/tokens> → **Generate new token (classic)**
2. 不勾选任何权限即可（只读取公开星标与 Release）；如需监控私有仓库的星标，勾选 `repo`
3. 打开面板 → 设置 → GitHub Token → 粘贴保存（即时生效，无需重启）；再点「保存并同步星标」即可拉取全部星标仓库

**配额账本**（GitHub REST core）：

| 模式 | 限额 | 说明 |
|---|---|---|
| 无 token | 60 次/小时 | 只够 ~15 个仓库 × 15 分钟一轮，仅够试用 |
| 有 token | 5000 次/小时 | 1000 个仓库 ≈ 12 分钟一轮完全够用 |
| ETag 304 命中 | **0 消耗** | 绝大多数轮询是 304，实际配额消耗趋近于 0 |

服务还内置自我保护：剩余配额 < 50 时自动跳过本轮，面板顶部实时显示剩余配额。

## 📮 通知通道配置指南

### ① 企业微信自建应用（推荐：免费、无条数限制、直达个人微信）

1. 注册企业微信（个人即可，<https://work.weixin.qq.com>）
2. 管理后台 → **应用管理** → **创建应用**（名字随意，如 release-radar）→ 记下 `AgentId` 和 `Secret`
3. **我的企业** → **企业信息** → 记下 `企业ID`
4. 手机微信 → 关注「**微工作台**」（我的企业 → 微信插件，扫码关注）——这一步完成后消息才会出现在个人微信
5. 面板 → 设置 → 通知渠道 → 企业微信自建应用：填入 CorpID / AgentId / Secret（接收人默认 @all）→ 保存 → 点「发送测试」

### ② 企微群机器人

群聊 → 右上角 → 群机器人 → 添加 → 复制 Webhook 地址，填入设置页对应渠道并保存。

### ③ Server酱

<https://sct.ftqq.com> → 微信扫码登录 → 复制 SendKey 填入设置页。免费 5 条/天，建议配合**定时汇总**模式。

### ④ PushPlus

<https://pushplus.plus> → 微信登录 → 复制 token 填入设置页。

### ⑤ Telegram

@BotFather 创建 Bot 拿 token；给 Bot 发一条消息后访问 `https://api.telegram.org/bot<TOKEN>/getUpdates` 拿到 `chat_id`，两项填入设置页对应渠道。
⚠️ 部署机必须能访问 `api.telegram.org`（国内服务器默认不通）。

## 🖥 Web 管理界面

- **仓库页**：全部监控仓库一览；开关 = 是否接收该仓库通知；⭐ = 重点（汇总模式下仍实时）；支持手动添加未 Star 的仓库；「同步星标」「立即检查」手动触发
- **历史页**：每条推送的通道、状态、失败原因；失败消息若仍处于待通知状态会随下次汇总补发
- **设置页**：推送节奏（实时/汇总、检查与星标同步间隔、汇总时间、Pre-release、日志截断、首日基线推送）、GitHub Token、五个渠道的凭据填写 / 启停 / 一键测试，全部保存即时生效

## 🔁 推送模式说明

| | 实时逐条（默认） | 定时汇总 |
|---|---|---|
| 触发 | 检查发现新 Release 立即推送 | 每天固定时间点合并推送一条 |
| 适合 | 星标少、关心时效 | 星标多、不想被轰炸 / 免费额度低的通道 |
| 混用 | ⭐重点仓库永远实时 | 全局切汇总后，普通仓库进日报 |

消息效果（企业微信）：

```
### 🚀 cli/cli 发布新版本
> 🏷 v2.106.1　🕐 2026-12-04 08:16
✨ Features: …
🐛 Fixes: …
🔗 查看 Release
```

## ❓ FAQ

- **没收到消息？** 先看「历史」页：有记录=发送环节问题（点设置页「发送测试」定位）；无记录=还没检查到新版本（点「立即检查」）。
- **只打 tag 不发 Release 的仓库能监控吗？** 当前版本基于 GitHub Releases（覆盖绝大多数项目）；仅打 tag 的仓库检测不到，后续版本会加 `tags.atom` 兜底。
- **凭据存在哪？改完要重启吗？** 全部存在 `data/db.sqlite`（设置页写入），保存即时生效无需重启；只有 `ADMIN_TOKEN` 在 `.env`，修改它才需要重启。API 返回的凭据永远是遮蔽提示。
- **面板提示「GitHub 配额不足」？** 无 token 时每小时仅 60 次（按出口 IP 计），共享出口 IP 更容易触底；配置 Token 即解决（5000 次/小时）。特殊网络环境可用 `.env` 的 `QUOTA_GUARD_MIN` 调整阈值（0 = 关闭）。
- **数据在哪？怎么备份/迁移？** 全部在 `data/` 目录（SQLite），拷走即备份，放到新机器同路径即迁移。
- **安全吗？** API 与面板由 `ADMIN_TOKEN` 保护：登录接口按 IP 限速防暴力破解（10 分钟 8 次），登录后仅下发随机会话 Cookie（HttpOnly，不保存真实令牌），全站带防劫持/防嗅探响应头。公网部署建议：使用长随机令牌 + 反代套 HTTPS（Nginx/Caddy）+ 安全组限制 8620 来源 IP。
- **国内拉不动 `python:3.12-slim` 镜像？** 在 `.env` 里加一行 `BASE_IMAGE=docker.m.daocloud.io/library/python:3.12-slim`（或任一可用镜像源）再 `docker compose up -d --build` 即可，默认值仍为官方镜像。

## 🛠 本地开发（无 Docker）

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # 编辑
uvicorn app.main:app --host 127.0.0.1 --port 8620
```

Python ≥ 3.10。代码结构：`app/main.py`（Web/API）· `scheduler.py`（同步/检查/汇总任务）· `github.py`（API 客户端与 ETag 缓存）· `notify.py`（通道与消息组装）· `db.py`（SQLite）· `static/index.html`（单文件前端）。

## 🗺 Roadmap

- [ ] 仅打 tag 仓库的监控兜底（tags.atom）
- [ ] GitHub Actions 无服务器模式
- [ ] 多用户 / 多账号
- [ ] 每周统计报告

## 📄 License

[MIT](LICENSE)
