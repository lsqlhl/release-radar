"""通知通道与消息组装。

通道凭据与启用开关来自 settings（Web 页面可视化配置），保存后由 Notifier.reload() 热更新。
"""
import re
import time

import httpx

from .tzutil import fmt_time, now_iso as _now_iso

CHANNEL_LABELS = {
    "wecom": "企业微信应用",
    "wecom_webhook": "企微群机器人",
    "serverchan": "Server酱",
    "pushplus": "PushPlus",
    "telegram": "Telegram",
}


# ---------- 消息组装 ----------

def md_to_text(md: str) -> str:
    """把 release body（Markdown/HTML 混合）压成可读纯文本。"""
    if not md:
        return ""
    t = md
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", t)            # 图片
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)         # 链接取文字
    t = re.sub(r"</?[a-zA-Z][^>]*>", "", t)                # 内嵌 HTML 标签
    t = re.sub(r"```[a-zA-Z0-9_-]*\n?", "", t)             # 代码围栏
    t = t.replace("**", "").replace("__", "")
    lines, blank = [], 0
    for line in t.splitlines():
        s = line.strip()
        if not s:
            blank += 1
            if blank <= 1:
                lines.append("")
        else:
            blank = 0
            lines.append(s)
    return "\n".join(lines).strip()


def truncate_lines(text: str, max_lines: int) -> str:
    lines = text.splitlines()
    if max_lines <= 0 or len(lines) <= max_lines:
        return text
    head = "\n".join(lines[:max_lines])
    return f"{head}\n…（共 {len(lines)} 行，点击链接查看完整日志）"


def build_release_message(repo, rel, settings) -> dict:
    full = repo["full_name"]
    tag = rel["tag_name"]
    url = rel.get("html_url") or f"https://github.com/{full}/releases/tag/{tag}"
    pub = fmt_time(rel.get("published_at"))
    body = truncate_lines(md_to_text(rel.get("body") or ""), int(settings.get("changelog_max_lines", 12)))
    title = f"🚀 {full} 发布新版本 {tag}"
    markdown = (
        f"### 🚀 [{full}]({url}) 发布新版本\n"
        f"> 🏷 **{tag}**　🕐 {pub}\n\n"
        f"{body or '（无更新日志）'}\n\n"
        f"🔗 [查看 Release]({url})"
    )
    html = (
        f"<b>🚀 {full} 发布新版本</b>\n"
        f"🏷 {tag}　🕐 {pub}\n"
        f"📝 {body or '（无更新日志）'}\n"
        f"🔗 {url}"
    )
    text = f"{title}\n🕐 {pub}\n\n{body or '（无更新日志）'}\n\n🔗 {url}"
    return {"title": title, "markdown": markdown, "html": html, "text": text, "kind": "release"}


def _paginate(strings, budget=3000):
    """按字节预算把条目切成多页，返回每页的索引列表。"""
    pages, cur, cur_len = [], [], 0
    for i, s in enumerate(strings):
        L = len(s.encode("utf-8")) + 2
        if cur and cur_len + L > budget:
            pages.append(cur)
            cur, cur_len = [], 0
        cur.append(i)
        cur_len += L
    if cur:
        pages.append(cur)
    return pages


def build_digest_message(rows, settings) -> dict:
    """汇总消息（增强版）：先发「明细」，最后发「总览」（仓库名+版本号+发布时间）。

    - 明细：每仓含发布时间、更新日志（截断）、Release 链接
    - 总览：仅仓库名、版本变更(v旧→v新)、发布时间 —— 置于末尾，方便消息多时一眼定位
    按字节预算自动分页（企业微信 markdown 上限 4096 字节）。
    rows: [{full_name, tag_name, prev_tag, published_at, html_url, body}]
    返回 {"parts": [msg...], "count": total}，parts 顺序即发送顺序。
    """
    total = len(rows)
    max_lines = int(settings.get("changelog_max_lines", 12) or 12)
    max_lines = max(3, min(8, max_lines))

    ov_md, ov_tx, det_md, det_tx = [], [], [], []
    for i, r in enumerate(rows, 1):
        full = r["full_name"]
        tag = r["tag_name"]
        prev = (r.get("prev_tag") or "").strip()
        ver = f"{prev} → {tag}" if prev and prev != tag else tag
        url = r.get("html_url") or f"https://github.com/{full}/releases/tag/{tag}"
        t = fmt_time(r.get("published_at"))
        log_txt = truncate_lines(md_to_text(r.get("body") or ""), max_lines) or "（无更新日志）"
        ov_md.append(f"{i}. **{full}**  `{ver}`  ·  🕐 {t}")
        ov_tx.append(f"{i}. {full}  {ver}  ·  {t}")
        det_md.append(
            f"**{i}. {full}**  `{ver}`\n"
            f"🕐 发布 {t}\n"
            f"📝 {log_txt}\n"
            f"🔗 [打开 Release]({url})"
        )
        det_tx.append(
            f"{i}. {full}  {ver}\n"
            f"   发布 {t}\n"
            f"{log_txt}\n"
            f"   {url}"
        )

    parts = []

    def add_pages(strings_md, strings_tx, label):
        pages = _paginate(strings_md)
        np = len(pages)
        for pi, idxs in enumerate(pages, 1):
            pos = f" {pi}/{np}" if np > 1 else ""
            head_md = f"### 📊 GitHub 更新汇总 · {label}{pos}（共 {total} 个新版本）"
            head_tx = f"📊 GitHub 更新汇总 · {label}{pos}（共 {total} 个新版本）"
            markdown = head_md + "\n\n" + "\n".join(strings_md[i] for i in idxs)
            text = head_tx + "\n\n" + "\n".join(strings_tx[i] for i in idxs)
            html = f"<b>{head_tx}</b>\n\n" + "\n".join(strings_tx[i] for i in idxs)
            parts.append({
                "title": f"📊 GitHub 更新汇总 · {label}{pos}",
                "label": f"{label}{pos}",
                "markdown": markdown,
                "html": html,
                "text": text,
                "kind": "digest",
            })

    add_pages(det_md, det_tx, "明细")
    add_pages(ov_md, ov_tx, "总览")
    return {"parts": parts, "count": total}


def build_test_message(channel: str) -> dict:
    title = f"✅ release-radar 通道测试（{channel}）"
    markdown = f"### ✅ 通道测试成功\n\n通道 **{channel}** 配置正常，此消息由 release-radar 手动触发。"
    html = f"<b>✅ 通道测试成功</b>\n通道 {channel} 配置正常，此消息由 release-radar 手动触发。"
    text = f"✅ 通道测试成功：{channel}"
    return {"title": title, "markdown": markdown, "html": html, "text": text, "kind": "test"}


# ---------- 通道实现 ----------

def build_digest_file(rows, settings, batch_label="") -> dict:
    """把全部明细写成一份完整 Markdown 文档（供文件消息发送）。

    返回 {"filename": str, "content": str, "overview_lines": [...]}
    """
    total = len(rows)
    stamp = fmt_time(None) if False else ""
    lines = [
        f"# 📊 GitHub 更新汇总 · {total} 个新版本",
        "",
        f"> 生成时间：{fmt_time(_now_iso())}　　{batch_label}",
        "",
        "## 总览",
        "",
        "| # | 仓库 | 版本变更 | 发布时间 |",
        "|---|---|---|---|",
    ]
    for i, r in enumerate(rows, 1):
        full = r["full_name"]
        tag = r["tag_name"]
        prev = (r.get("prev_tag") or "").strip()
        ver = f"{prev} → {tag}" if prev and prev != tag else tag
        lines.append(f"| {i} | [{full}]({r.get('html_url') or f'https://github.com/{full}'}) | `{ver}` | {fmt_time(r.get('published_at'))} |")
    lines += ["", "## 更新明细", ""]
    for i, r in enumerate(rows, 1):
        full = r["full_name"]
        tag = r["tag_name"]
        prev = (r.get("prev_tag") or "").strip()
        ver = f"{prev} → {tag}" if prev and prev != tag else tag
        url = r.get("html_url") or f"https://github.com/{full}/releases/tag/{tag}"
        body = md_to_text(r.get("body") or "") or "（无更新日志）"
        lines += [
            f"### {i}. {full} — `{ver}`",
            "",
            f"- **发布时间**：{fmt_time(r.get('published_at'))}",
            f"- **Release**：{url}",
            "",
            body,
            "",
            "---",
            "",
        ]
    fname = f"github-updates-{_now_iso()[:10]}.md"
    return {"filename": fname, "content": "\n".join(lines), "count": total}


def build_digest_overview(rows, settings) -> dict:
    """总览文本消息（文件模式下随文件一起发送）。"""
    total = len(rows)
    lines_md, lines_tx = [], []
    for i, r in enumerate(rows, 1):
        full = r["full_name"]
        tag = r["tag_name"]
        prev = (r.get("prev_tag") or "").strip()
        ver = f"{prev} → {tag}" if prev and prev != tag else tag
        t = fmt_time(r.get("published_at"))
        lines_md.append(f"{i}. **{full}**  `{ver}`  ·  🕐 {t}")
        lines_tx.append(f"{i}. {full}  {ver}  ·  {t}")
    pages = _paginate(lines_md, 3000)
    parts = []
    np = len(pages)
    for pi, idxs in enumerate(pages, 1):
        pos = f" {pi}/{np}" if np > 1 else ""
        head = f"📊 GitHub 更新汇总 · 总览{pos}（共 {total} 个新版本）"
        md = f"### {head}\n\n" + "\n".join(lines_md[i] for i in idxs)
        tx = head + "\n\n" + "\n".join(lines_tx[i] for i in idxs)
        parts.append({
            "title": f"📊 GitHub 更新汇总 · 总览{pos}",
            "label": f"总览{pos}",
            "markdown": md, "text": tx, "html": f"<b>{head}</b>\n\n" + "\n".join(lines_tx[i] for i in idxs),
            "kind": "digest",
        })
    return {"parts": parts, "count": total}


class WeComApp:
    """企业微信自建应用。

    消息样式：
    - text（默认）：纯文本，企业微信 App 与个人微信「微工作台」均可查看
    - markdown：卡片美观，但个人微信会提示「暂不支持此消息类型」
    - file：汇总模式下把明细写成 .md 文件发送（文件消息，个人微信可打开）
    """

    BASE = "https://qyapi.weixin.qq.com/cgi-bin"

    def __init__(self, corp_id, agent_id, secret, touser="@all", msg_style="text"):
        self.corp_id = corp_id
        self.agent_id = agent_id
        self.secret = secret
        self.touser = touser
        self.msg_style = msg_style if msg_style in ("text", "markdown", "file") else "text"
        self._token = None
        self._expire = 0.0

    async def _fetch_token(self):
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.get(f"{self.BASE}/gettoken", params={"corpid": self.corp_id, "corpsecret": self.secret})
            d = r.json()
        if d.get("errcode") != 0:
            raise RuntimeError(f"企业微信 token 获取失败: {d}")
        self._token = d["access_token"]
        self._expire = time.time() + int(d.get("expires_in", 7200)) - 120
        return self._token

    async def _upload_file(self, token, filename, content) -> str:
        """上传临时素材（文件），返回 media_id（有效期 3 天）。"""
        async with httpx.AsyncClient(timeout=60) as c:
            r = await c.post(
                f"{self.BASE}/media/upload?access_token={token}&type=file",
                files={"media": (filename, content.encode("utf-8"), "text/markdown")},
            )
            d = r.json()
        if d.get("errcode") != 0 or not d.get("media_id"):
            raise RuntimeError(f"企业微信文件上传失败: {d}")
        return d["media_id"]

    async def send_file(self, msg):
        """发送文件消息（msg["filename"] / msg["content"]）。"""
        token = self._token if (self._token and time.time() < self._expire) else await self._fetch_token()
        media_id = await self._upload_file(token, msg["filename"], msg["content"])
        payload = {
            "touser": self.touser,
            "agentid": int(self.agent_id),
            "msgtype": "file",
            "file": {"media_id": media_id},
            "enable_duplicate_check": 1,
            "duplicate_check_interval": 60,
        }
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.post(f"{self.BASE}/message/send?access_token={token}", json=payload)
            d = r.json()
        if d.get("errcode") != 0:
            raise RuntimeError(f"企业微信文件消息发送失败: {d}")

    async def send(self, msg):
        token = self._token if (self._token and time.time() < self._expire) else await self._fetch_token()
        if self.msg_style == "markdown":
            content = msg["markdown"].encode("utf-8")[:4000].decode("utf-8", "ignore")
            body = {"msgtype": "markdown", "markdown": {"content": content}}
        else:
            content = msg["text"].encode("utf-8")[:1900].decode("utf-8", "ignore")
            body = {"msgtype": "text", "text": {"content": content}}
        payload = {
            "touser": self.touser,
            "agentid": int(self.agent_id),
            **body,
            # 重复消息检查：窗口设为 60 秒（默认 1800 秒会把内容碰巧相同的
            # 相邻两次汇总静默吞掉，接口仍返回成功）
            "enable_duplicate_check": 1,
            "duplicate_check_interval": 60,
        }
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.post(f"{self.BASE}/message/send?access_token={token}", json=payload)
            d = r.json()
        if d.get("errcode") != 0:
            raise RuntimeError(f"企业微信发送失败: {d}")


class WeComWebhook:
    """企业微信群机器人 webhook。"""

    def __init__(self, url):
        self.url = url

    async def send(self, msg):
        content = msg["markdown"].encode("utf-8")[:4000].decode("utf-8", "ignore")
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.post(self.url, json={"msgtype": "markdown", "markdown": {"content": content}})
            d = r.json()
        if d.get("errcode") != 0:
            raise RuntimeError(f"企微群机器人发送失败: {d}")


class ServerChan:
    """Server酱·Turbo：https://sct.ftqq.com（免费额度 5 条/天）。"""

    def __init__(self, sendkey):
        self.key = sendkey

    async def send(self, msg):
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.post(
                f"https://sctapi.ftqq.com/{self.key}.send",
                data={"title": msg["title"][:32], "desp": msg["markdown"]},
            )
        d = r.json()
        if d.get("code") not in (0, 200):
            raise RuntimeError(f"Server酱发送失败: {d}")


class PushPlus:
    """PushPlus：https://pushplus.plus。"""

    def __init__(self, token):
        self.token = token

    async def send(self, msg):
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.post(
                "https://www.pushplus.plus/send",
                json={
                    "token": self.token,
                    "title": msg["title"][:100],
                    "content": msg["markdown"],
                    "template": "markdown",
                },
            )
        d = r.json()
        if d.get("code") != 200:
            raise RuntimeError(f"PushPlus 发送失败: {d}")


class Telegram:
    """Telegram Bot：服务器需能访问 api.telegram.org。"""

    def __init__(self, bot_token, chat_id):
        self.token = bot_token
        self.chat_id = chat_id

    async def send(self, msg):
        text = msg["html"][:4000]
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.post(
                f"https://api.telegram.org/bot{self.token}/sendMessage",
                json={
                    "chat_id": self.chat_id,
                    "text": text,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": False,
                },
            )
        d = r.json()
        if not d.get("ok"):
            raise RuntimeError(f"Telegram 发送失败: {d}")


# ---------- 通道装配 ----------

def _channel_ready(cid: str, s: dict) -> bool:
    if cid == "wecom":
        return bool(s.get("wecom_corp_id") and s.get("wecom_agent_id") and s.get("wecom_secret"))
    if cid == "wecom_webhook":
        return bool(s.get("wecom_webhook_url"))
    if cid == "serverchan":
        return bool(s.get("serverchan_sendkey"))
    if cid == "pushplus":
        return bool(s.get("pushplus_token"))
    if cid == "telegram":
        return bool(s.get("tg_bot_token") and s.get("tg_chat_id"))
    return False


def channel_status(s: dict) -> list:
    """每个通道：是否已配置凭据 / 是否启用 / 是否生效。"""
    out = []
    for cid, label in CHANNEL_LABELS.items():
        enabled = str(s.get(f"channel_{cid}", "1")) == "1"
        configured = _channel_ready(cid, s)
        out.append({"id": cid, "label": label, "enabled": enabled, "configured": configured, "active": enabled and configured})
    return out


def build_channels(s: dict) -> dict:
    chans = {}
    for item in channel_status(s):
        if not item["active"]:
            continue
        cid = item["id"]
        if cid == "wecom":
            chans[cid] = WeComApp(
                s["wecom_corp_id"], s["wecom_agent_id"], s["wecom_secret"],
                s.get("wecom_touser") or "@all", s.get("wecom_msg_style", "text"),
            )
        elif cid == "wecom_webhook":
            chans[cid] = WeComWebhook(s["wecom_webhook_url"])
        elif cid == "serverchan":
            chans[cid] = ServerChan(s["serverchan_sendkey"])
        elif cid == "pushplus":
            chans[cid] = PushPlus(s["pushplus_token"])
        elif cid == "telegram":
            chans[cid] = Telegram(s["tg_bot_token"], s["tg_chat_id"])
    return chans


class Notifier:
    def __init__(self, settings: dict):
        self.reload(settings)

    def reload(self, settings: dict):
        self.channels = build_channels(settings)

    @property
    def configured(self):
        return list(self.channels)

    async def send_one(self, channel, msg):
        await self.channels[channel].send(msg)

    async def send_all(self, msg):
        results = []
        for name, ch in self.channels.items():
            try:
                await ch.send(msg)
                results.append((name, True, "ok"))
            except Exception as e:
                results.append((name, False, f"{type(e).__name__}: {e}"[:300]))
        if not results:
            results = [("(未配置通道)", False, f"没有生效的通知通道，消息仅记录到历史。预览：{msg['text'][:160]}")]
        return results
