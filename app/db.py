"""SQLite 存储层。

全部状态都在 data 目录下：备份 = 拷贝该目录。
设置（含 GitHub Token 与各通知通道凭据）存于 settings 表，支持 Web 页面可视化配置；
敏感键在 API 输出中只返回遮蔽提示。
"""
import sqlite3
import threading

from .config import ENV

_lock = threading.Lock()
_conn = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS repos (
  id             INTEGER PRIMARY KEY AUTOINCREMENT,
  full_name      TEXT UNIQUE NOT NULL,
  description    TEXT DEFAULT '',
  html_url       TEXT DEFAULT '',
  source         TEXT DEFAULT 'starred',   -- starred | manual
  notify_enabled INTEGER DEFAULT 1,
  pinned         INTEGER DEFAULT 0,        -- 重点仓库：汇总模式下仍实时推送
  hidden         INTEGER DEFAULT 0,        -- 用户手动隐藏
  active         INTEGER DEFAULT 1,        -- 是否仍在星标列表中
  stars          INTEGER DEFAULT 0,        -- 仓库星标数
  pushed_at      TEXT,                     -- 仓库最近一次代码推送时间
  starred_at     TEXT,                     -- 收录（星标）时间
  latest_tag     TEXT,
  etag           TEXT,
  last_checked   TEXT,
  created_at     TEXT,
  updated_at     TEXT
);
CREATE TABLE IF NOT EXISTS releases (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  repo_id      INTEGER NOT NULL,
  tag_name     TEXT NOT NULL,
  name         TEXT DEFAULT '',
  published_at TEXT,
  html_url     TEXT DEFAULT '',
  body         TEXT DEFAULT '',
  notified     INTEGER DEFAULT 0,          -- 0 待通知 / 1 已通知 / 2 失败不重试 / 3 基线跳过
  notified_at  TEXT,
  UNIQUE (repo_id, tag_name)
);
CREATE TABLE IF NOT EXISTS history (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  repo       TEXT DEFAULT '',
  tag        TEXT DEFAULT '',
  channel    TEXT DEFAULT '',
  status     TEXT DEFAULT '',              -- sent | fail
  detail     TEXT DEFAULT '',
  created_at TEXT
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS meta     (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS translations (key TEXT PRIMARY KEY, value TEXT);
"""

DEFAULT_SETTINGS = {
    # 行为
    "mode": "realtime",               # realtime 实时逐条 | digest 定时汇总
    "check_interval_min": "15",
    "star_sync_interval_min": "60",
    "digest_times": "08:00,20:00",
    "include_prerelease": "0",
    "changelog_max_lines": "12",
    "baseline_notify": "0",
    # 英文更新日志自动翻译为中文（MyMemory 免密钥，带缓存）
    "translate_enabled": "1",
    # 汇总推送形式：file=明细写入 .md 文件发送 + 总览文本；text=全部文本分页发送
    "digest_as_file": "1",
    # 翻译渠道：mymemory（免密钥）| baidu（百度翻译 API，填 appid+secret）
    "translate_provider": "mymemory",
    "baidu_appid": "",
    "baidu_secret": "",
    # GitHub
    "github_token": "",
    # 企业微信自建应用
    "wecom_corp_id": "",
    "wecom_agent_id": "",
    "wecom_secret": "",
    "wecom_touser": "@all",
    # 企微应用消息样式：text=纯文本（个人微信/微工作台可见），markdown=仅企业微信 App 渲染
    "wecom_msg_style": "text",
    # 企微群机器人
    "wecom_webhook_url": "",
    # 企业微信回调（接收消息服务器URL 验证用，解锁可信IP配置）
    "wecom_cb_token": "",
    "wecom_cb_aeskey": "",
    # Server酱 / PushPlus / Telegram
    "serverchan_sendkey": "",
    "pushplus_token": "",
    "tg_bot_token": "",
    "tg_chat_id": "",
    # 渠道启用开关（1 开 0 停）
    "channel_wecom": "1",
    "channel_wecom_webhook": "1",
    "channel_serverchan": "1",
    "channel_pushplus": "1",
    "channel_telegram": "1",
}

# API 输出中需要遮蔽的敏感键
SECRET_KEYS = {
    "github_token",
    "wecom_secret",
    "wecom_webhook_url",
    "wecom_cb_aeskey",
    "wecom_cb_token",
    "serverchan_sendkey",
    "pushplus_token",
    "tg_bot_token",
    "baidu_secret",
}

# 旧版 .env 凭据自动导入：首次启动时，若对应设置仍为默认空值则写入（一次性迁移）
_ENV_SEED = {
    "github_token": ENV.github_token,
    "wecom_corp_id": ENV.wecom_corp_id,
    "wecom_agent_id": ENV.wecom_agent_id,
    "wecom_secret": ENV.wecom_secret,
    "wecom_webhook_url": ENV.wecom_webhook_url,
    "serverchan_sendkey": ENV.serverchan_sendkey,
    "pushplus_token": ENV.pushplus_token,
    "tg_bot_token": ENV.tg_bot_token,
    "tg_chat_id": ENV.tg_chat_id,
    "baseline_notify": "1" if ENV.baseline_notify else "",
    "star_sync_interval_min": str(ENV.star_sync_interval_min) if ENV.star_sync_interval_min != 60 else "",
}


def _now():
    from .tzutil import now_iso

    return now_iso()


def init():
    global _conn
    ENV.data_dir.mkdir(parents=True, exist_ok=True)
    _conn = sqlite3.connect(str(ENV.data_dir / "db.sqlite"), check_same_thread=False, timeout=15)
    _conn.row_factory = sqlite3.Row
    # 必须在开启任何隐式事务前设置 WAL；并设置并发等待
    _conn.execute("PRAGMA journal_mode=WAL")
    _conn.execute("PRAGMA busy_timeout=5000")
    _conn.executescript(SCHEMA)
    # 旧库迁移：补 starred_at（星标时间）列
    cols = {r[1] for r in _conn.execute("PRAGMA table_info(repos)")}
    if "starred_at" not in cols:
        _conn.execute("ALTER TABLE repos ADD COLUMN starred_at TEXT")
    if "stars" not in cols:
        _conn.execute("ALTER TABLE repos ADD COLUMN stars INTEGER DEFAULT 0")
    if "pushed_at" not in cols:
        _conn.execute("ALTER TABLE repos ADD COLUMN pushed_at TEXT")
    _conn.commit()
    for k, v in DEFAULT_SETTINGS.items():
        _conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)", (k, v))
    # 旧 .env 凭据迁移：仅当 DB 中仍是默认值时导入
    for k, v in _ENV_SEED.items():
        if v and q1("SELECT value FROM settings WHERE key=?", (k,))["value"] == DEFAULT_SETTINGS.get(k, ""):
            _conn.execute("UPDATE settings SET value=? WHERE key=?", (v, k))
    _conn.commit()


def q(sql, params=()):
    with _lock:
        return _conn.execute(sql, params).fetchall()


def q1(sql, params=()):
    rows = q(sql, params)
    return rows[0] if rows else None


def ex(sql, params=()):
    with _lock:
        cur = _conn.execute(sql, params)
        _conn.commit()
        return cur


# ---------- repos ----------

def upsert_starred_repo(item):
    ex(
        """INSERT INTO repos(full_name, description, html_url, source, active, stars, pushed_at, starred_at, created_at, updated_at)
           VALUES (?, ?, ?, 'starred', 1, ?, ?, ?, ?, ?)
           ON CONFLICT(full_name) DO UPDATE SET
             description=excluded.description, html_url=excluded.html_url,
             stars=excluded.stars, pushed_at=excluded.pushed_at,
             starred_at=CASE WHEN excluded.starred_at<>'' THEN excluded.starred_at ELSE repos.starred_at END,
             active=1, updated_at=excluded.updated_at""",
        (
            item["full_name"], item.get("description", ""), item.get("html_url", ""),
            int(item.get("stars") or 0), item.get("pushed_at", "") or "",
            item.get("starred_at", "") or "", _now(), _now(),
        ),
    )


def add_manual_repo(item) -> bool:
    cur = ex(
        """INSERT INTO repos(full_name, description, html_url, source, active, stars, pushed_at, created_at, updated_at)
           VALUES (?, ?, ?, 'manual', 1, ?, ?, ?, ?)
           ON CONFLICT(full_name) DO UPDATE SET active=1, stars=excluded.stars,
             pushed_at=excluded.pushed_at, updated_at=excluded.updated_at""",
        (
            item["full_name"], item.get("description", ""), item.get("html_url", ""),
            int(item.get("stars") or 0), item.get("pushed_at", "") or "", _now(), _now(),
        ),
    )
    return cur.rowcount > 0


def list_repos(query="", offset=0, limit=100, hidden=0, sort="name"):
    like = f"%{query}%"
    if sort == "starred":
        order = "ORDER BY (starred_at IS NULL OR starred_at=''), starred_at DESC, full_name"
    elif sort == "pushed":
        order = "ORDER BY (pushed_at IS NULL OR pushed_at=''), pushed_at DESC, full_name"
    elif sort == "checked":
        order = "ORDER BY (last_checked IS NULL), last_checked DESC, full_name"
    else:
        order = "ORDER BY notify_enabled DESC, full_name"
    cond = "(full_name LIKE ? OR description LIKE ? OR html_url LIKE ?)"
    rows = q(
        f"SELECT * FROM repos WHERE hidden=? AND {cond} {order} LIMIT ? OFFSET ?",
        (hidden, like, like, like, limit, offset),
    )
    total = q1(
        f"SELECT COUNT(*) AS c FROM repos WHERE hidden=? AND {cond}",
        (hidden, like, like, like),
    )
    return [dict(r) for r in rows], total["c"]


def latest_release_brief(ids):
    """每个仓库最新一条 Release 的摘要：rel_tag / rel_body / rel_url / rel_pub。"""
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    rows = q(
        f"""SELECT v.repo_id, v.tag_name, v.body, v.html_url, v.published_at
            FROM releases v
            JOIN (SELECT repo_id, MAX(COALESCE(published_at,'')) AS mp
                  FROM releases GROUP BY repo_id) m
              ON m.repo_id = v.repo_id AND COALESCE(v.published_at,'') = m.mp
            WHERE v.repo_id IN ({marks})
            ORDER BY v.id DESC""",
        ids,
    )
    out = {}
    for r in rows:
        d = dict(r)
        rid = d.pop("repo_id")
        if rid in out:
            continue
        out[rid] = {
            "rel_tag": d.get("tag_name") or "",
            "rel_body": d.get("body") or "",
            "rel_url": d.get("html_url") or "",
            "rel_pub": d.get("published_at") or "",
        }
    return out


def batch_notify(ids, enabled):
    if not ids:
        return
    marks = ",".join("?" * len(ids))
    ex(f"UPDATE repos SET notify_enabled=?, updated_at=? WHERE id IN ({marks})", (1 if enabled else 0, _now(), *ids))


def batch_hide(ids):
    if not ids:
        return
    marks = ",".join("?" * len(ids))
    ex(f"UPDATE repos SET hidden=1, notify_enabled=0, updated_at=? WHERE id IN ({marks})", (_now(), *ids))


def counts():
    r = q1(
        "SELECT COUNT(*) AS total, "
        "SUM(CASE WHEN notify_enabled=1 THEN 1 ELSE 0 END) AS on_count "
        "FROM repos WHERE active=1 AND hidden=0"
    )
    return {"total": r["total"] or 0, "notify_on": r["on_count"] or 0}


def check_repos():
    return [dict(r) for r in q("SELECT * FROM repos WHERE active=1 AND hidden=0 AND notify_enabled=1")]


def toggle_repo(repo_id, enabled):
    ex("UPDATE repos SET notify_enabled=?, updated_at=? WHERE id=?", (1 if enabled else 0, _now(), repo_id))


def pin_repo(repo_id, pinned):
    ex("UPDATE repos SET pinned=?, updated_at=? WHERE id=?", (1 if pinned else 0, _now(), repo_id))


def hide_repo(repo_id):
    ex("UPDATE repos SET hidden=1, notify_enabled=0, updated_at=? WHERE id=?", (_now(), repo_id))


def unhide_repo(repo_id):
    ex("UPDATE repos SET hidden=0, updated_at=? WHERE id=?", (_now(), repo_id))


def toggle_all(enabled):
    ex("UPDATE repos SET notify_enabled=?, updated_at=? WHERE hidden=0", (1 if enabled else 0, _now()))


# ---------- releases ----------

def insert_release(repo_row, rel, state) -> bool:
    """state: 0 待通知 / 1 已通知 / 2 失败不重试 / 3 基线跳过。返回是否新插入。"""
    cur = ex(
        """INSERT OR IGNORE INTO releases(repo_id, tag_name, name, published_at, html_url, body, notified)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (
            repo_row["id"],
            rel["tag_name"],
            rel.get("name") or "",
            rel.get("published_at"),
            rel.get("html_url") or "",
            rel.get("body") or "",
            state,
        ),
    )
    return cur.rowcount > 0


def update_check_state(repo_id, latest_tag, etag):
    ex(
        "UPDATE repos SET latest_tag=?, etag=?, last_checked=?, updated_at=? WHERE id=?",
        (latest_tag, etag, _now(), _now(), repo_id),
    )


def pending_releases(repo_id):
    return [
        dict(r)
        for r in q(
            "SELECT * FROM releases WHERE repo_id=? AND notified=0 ORDER BY published_at ASC LIMIT 5",
            (repo_id,),
        )
    ]


def digest_pending():
    """待推送队列：每个仓库只保留最新一条（历史积压的旧版本自动作废）。"""
    sql = """SELECT r.id, r.repo_id, r.tag_name, r.published_at, r.html_url, r.body, p.full_name
             FROM releases r JOIN repos p ON p.id = r.repo_id
             WHERE r.notified=0 AND p.notify_enabled=1 AND p.hidden=0
               AND r.id = (
                 SELECT MAX(r2.id) FROM releases r2
                 WHERE r2.repo_id = r.repo_id AND r2.notified=0
               )
             ORDER BY p.full_name, r.published_at ASC LIMIT 200"""
    return [dict(r) for r in q(sql)]


def prev_tags(repo_ids):
    """每个仓库最近一个已处理（已通知/基线）的版本号，用于展示 v旧→v新 变更。"""
    out = {}
    for rid in set(repo_ids):
        row = q1(
            "SELECT tag_name FROM releases WHERE repo_id=? AND notified<>0 "
            "ORDER BY COALESCE(published_at,'') DESC, id DESC LIMIT 1",
            (rid,),
        )
        if row and row["tag_name"]:
            out[rid] = row["tag_name"]
    return out


def mark_notified(ids, state):
    if not ids:
        return
    marks = ",".join("?" * len(ids))
    ex(f"UPDATE releases SET notified=?, notified_at=? WHERE id IN ({marks})", (state, _now(), *ids))


# ---------- history ----------

def add_history(repo, tag, channel, status, detail=""):
    ex(
        "INSERT INTO history(repo, tag, channel, status, detail, created_at) VALUES (?,?,?,?,?,?)",
        (repo, tag, channel, status, (detail or "")[:2000], _now()),
    )


def list_history(limit=100):
    return [dict(r) for r in q("SELECT * FROM history ORDER BY id DESC LIMIT ?", (limit,))]


# ---------- settings / meta ----------

def get_settings():
    rows = q("SELECT key, value FROM settings")
    d = dict(DEFAULT_SETTINGS)
    d.update({r["key"]: r["value"] for r in rows})
    return d


def set_settings(patch: dict):
    for k, v in patch.items():
        ex(
            "INSERT INTO settings(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (k, str(v)),
        )


def set_meta(k, v):
    ex("INSERT INTO meta(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (k, str(v)))


def get_meta(k):
    r = q1("SELECT value FROM meta WHERE key=?", (k,))
    return r["value"] if r else None
