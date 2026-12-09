"""release-radar Web 服务与 API。

除 ADMIN_TOKEN（在 .env）外，所有凭据与行为设置均存于 SQLite，
通过 /api/settings 可视化配置；敏感值在响应中遮蔽，保存后热更新生效。

安全设计：
- /api/* 一律要求鉴权（令牌头/查询串 或 登录后的服务端会话 Cookie）
- /login 按 IP 限速，防暴力破解（10 分钟窗口内最多 8 次失败）
- Cookie 只保存随机会话 ID，不保存真实令牌；重启后失效需重新登录
- 全站安全响应头（防点击劫持/嗅探），API 响应禁缓存
"""
import asyncio
import logging
import secrets
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse

from . import db, github, notify, scheduler, translate
from .config import ENV
from .db import DEFAULT_SETTINGS, SECRET_KEYS

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("release-radar")

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

state = {"gh": None, "notifier": None, "sched": None, "tasks": {}, "tasks_info": {}}

# ---------- 会话与防爆破 ----------
SESSIONS: set[str] = set()                     # 有效的会话 ID（重启即失效）
_LOGIN_FAILS: dict[str, list[float]] = {}      # ip -> 最近失败时间戳列表
LOGIN_WINDOW = 600                             # 10 分钟
LOGIN_MAX_FAILS = 8


async def _run_job(name: str, job):
    """后台任务包装：记录完成状态与结果摘要，供前端轮询提示。"""
    state["tasks_info"][name] = {"done": False}
    try:
        res = await job(state)
        if not isinstance(res, dict):
            res = {"ok": True, "msg": "完成"}
    except Exception as e:
        res = {"ok": False, "msg": f"{type(e).__name__}: {e}"}
    res["done"] = True
    state["tasks_info"][name] = res

BOOL_KEYS = {
    "include_prerelease",
    "baseline_notify",
    "translate_enabled",
    "digest_as_file",
    "channel_wecom",
    "channel_wecom_webhook",
    "channel_serverchan",
    "channel_pushplus",
    "channel_telegram",
}
INT_KEYS = {"check_interval_min", "changelog_max_lines", "star_sync_interval_min"}
STR_KEYS = {
    "mode",
    "digest_times",
    "github_token",
    "wecom_corp_id",
    "wecom_agent_id",
    "wecom_touser",
    "wecom_webhook_url",
    "wecom_cb_token",
    "wecom_cb_aeskey",
    "wecom_msg_style",
    "translate_provider",
    "baidu_appid",
    "serverchan_sendkey",
    "pushplus_token",
    "tg_chat_id",
}
ALLOWED_KEYS = set(DEFAULT_SETTINGS.keys())


def _mask_settings(s: dict) -> dict:
    """敏感键只返回遮蔽提示 + *_set 标记；其余原样返回。"""
    out = {}
    for k, v in s.items():
        if k in SECRET_KEYS:
            v = str(v or "")
            if v:
                hint = (v[:4] + "…") if len(v) > 8 else "****"
                out[k] = hint
                out[k + "_set"] = True
            else:
                out[k] = ""
                out[k + "_set"] = False
        else:
            out[k] = v
    return out


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init()
    s = db.get_settings()
    gh = github.GithubClient(s["github_token"], ENV.github_api)
    await gh.start()
    state["gh"] = gh
    state["notifier"] = notify.Notifier(s)
    state["sched"] = scheduler.build_scheduler(state)
    state["sched"].start()
    log.info(
        "release-radar 启动完成：模式=%s 间隔=%s分钟 生效通道=%s token=%s",
        s["mode"], s["check_interval_min"], state["notifier"].configured or "无", gh.has_token,
    )
    yield
    state["sched"].shutdown(wait=False)
    await gh.stop()


app = FastAPI(title="release-radar", lifespan=lifespan)


@app.middleware("http")
async def auth_middleware(request: Request, call_next):
    path = request.url.path
    # 安全响应头（所有响应）
    resp = await call_next(request)
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    if path.startswith("/api/") or path in ("/login", "/ping"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "?"


def _login_blocked(ip: str) -> bool:
    now = time.time()
    fails = [t for t in _LOGIN_FAILS.get(ip, []) if now - t < LOGIN_WINDOW]
    _LOGIN_FAILS[ip] = fails
    return len(fails) >= LOGIN_MAX_FAILS


def _login_fail(ip: str):
    now = time.time()
    fails = [t for t in _LOGIN_FAILS.get(ip, []) if now - t < LOGIN_WINDOW]
    fails.append(now)
    _LOGIN_FAILS[ip] = fails[:LOGIN_MAX_FAILS * 2]


@app.middleware("http")
async def auth_guard(request: Request, call_next):
    path = request.url.path
    if path.startswith("/api/"):
        key = request.headers.get("x-api-key") or request.query_params.get("key")
        session = request.cookies.get("rr_session", "")
        ok = (key == ENV.admin_token and ENV.admin_token) or (session and session in SESSIONS)
        if not ok:
            return JSONResponse({"error": "unauthorized"}, status_code=401)
    return await call_next(request)


@app.get("/ping")
async def ping():
    """免鉴权探针：用于登录页自诊断（区分网络不通 vs 令牌错误）。"""
    return {"ok": True, "service": "release-radar", "version": "1.1.0"}


# ---------- 企业微信回调（接收消息服务器URL 验证） ----------

def _wecom_echo_decrypt(aes_key43: str, echostr_b64: str) -> str:
    """按企业微信协议解密 URL 验证 echostr，返回明文消息。"""
    import base64
    import hashlib
    import struct

    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    key = base64.b64decode(aes_key43 + "=")
    cipher_text = base64.b64decode(echostr_b64)
    dec = Cipher(algorithms.AES(key), modes.CBC(key[:16])).decryptor()
    plain = dec.update(cipher_text) + dec.finalize()
    # 明文结构：16字节随机 + 4字节网络序消息长度 + 消息 + receiveid
    msg_len = struct.unpack(">I", plain[16:20])[0]
    return plain[20 : 20 + msg_len].decode("utf-8", "ignore")


@app.get("/wecom_callback")
async def wecom_callback(request: Request):
    """企业微信「接收消息服务器URL」验证：验签 + 解密 echostr 后原样返回明文。"""
    p = request.query_params
    s = db.get_settings()
    token, aes_key = s.get("wecom_cb_token", ""), s.get("wecom_cb_aeskey", "")
    if not (token and aes_key):
        raise HTTPException(400, "请先在设置页填写「回调 Token」与「回调 EncodingAESKey」并保存，再回到企业微信保存 URL")
    import hashlib

    calc = hashlib.sha1("".join(sorted([token, p.get("timestamp", ""), p.get("nonce", ""), p.get("echostr", "")])).encode()).hexdigest()
    if calc != p.get("msg_signature", ""):
        raise HTTPException(400, "签名校验失败：请确认面板中的 Token 与企业微信对话框中填写的完全一致")
    try:
        msg = _wecom_echo_decrypt(aes_key, p.get("echostr", ""))
    except Exception as e:
        raise HTTPException(400, f"echostr 解密失败：请确认 EncodingAESKey 与对话框中生成的一致（{e}）")
    from fastapi.responses import PlainTextResponse

    return PlainTextResponse(msg)


@app.post("/wecom_callback")
async def wecom_callback_post():
    """企业微信后续消息推送：本服务不需要下行消息，直接确认。"""
    from fastapi.responses import PlainTextResponse

    return PlainTextResponse("success")


@app.post("/login")
async def login(request: Request):
    """校验令牌：成功种下服务端会话 Cookie（随机会话 ID，不含真实令牌）。"""
    ip = _client_ip(request)
    if _login_blocked(ip):
        raise HTTPException(429, "尝试次数过多，请 10 分钟后再试")
    try:
        body = await request.json()
    except Exception:
        body = {}
    key = str(body.get("key") or "").strip()
    if not ENV.admin_token or key != ENV.admin_token:
        _login_fail(ip)
        raise HTTPException(401, "令牌错误")
    _LOGIN_FAILS.pop(ip, None)
    session = secrets.token_hex(32)
    SESSIONS.add(session)
    # 会话数量上限：超出时清理最早的（简化 FIFO）
    if len(SESSIONS) > 100:
        for s in list(SESSIONS)[: len(SESSIONS) - 100]:
            SESSIONS.discard(s)
    resp = JSONResponse({"ok": True})
    resp.set_cookie("rr_session", session, max_age=365 * 86400, samesite="lax", httponly=True)
    return resp


@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-store"})


def _require(cond, msg, code=400):
    if not cond:
        raise HTTPException(code, msg)


def _apply_runtime(state_dict):
    """设置变更后的热更新：GitHub Token / 通道装配 / 调度器间隔。"""
    s = db.get_settings()
    state_dict["gh"].set_token(s["github_token"])
    state_dict["notifier"].reload(s)
    scheduler.reschedule(state_dict)
    return s


# ---------- 状态 ----------

@app.get("/api/status")
async def status():
    s = db.get_settings()
    next_runs = {}
    for job in state["sched"].get_jobs():
        next_runs[job.id] = job.next_run_time.isoformat(timespec="seconds") if job.next_run_time else None
    c = db.counts()
    gh = state["gh"]
    return {
        "mode": s["mode"],
        "check_interval_min": int(s["check_interval_min"]),
        "star_sync_interval_min": int(s["star_sync_interval_min"]),
        "digest_times": s["digest_times"],
        "include_prerelease": s["include_prerelease"],
        "changelog_max_lines": int(s["changelog_max_lines"]),
        "baseline_notify": s["baseline_notify"],
        "translate_enabled": s["translate_enabled"],
        "digest_as_file": s["digest_as_file"],
        "repos_total": c["total"],
        "repos_notify_on": c["notify_on"],
        "channels": notify.channel_status(s),
        "channel_labels": notify.CHANNEL_LABELS,
        "github_token_set": bool(s["github_token"]),
        "github_remaining": gh.remaining,
        "github_limit": gh.limit,
        "last_star_sync": db.get_meta("last_star_sync"),
        "last_star_sync_error": db.get_meta("last_star_sync_error"),
        "last_full_check": db.get_meta("last_full_check"),
        "last_digest": db.get_meta("last_digest"),
        "last_digest_count": db.get_meta("last_digest_count"),
        "next_runs": next_runs,
    }


# ---------- 设置 ----------

@app.get("/api/settings")
async def get_settings():
    return _mask_settings(db.get_settings())


@app.post("/api/settings")
async def post_settings(body: dict):
    patch = {}
    for k, v in (body or {}).items():
        if k not in ALLOWED_KEYS:
            continue
        if k in SECRET_KEYS:
            if v == "__CLEAR__":
                patch[k] = ""
            elif v:
                patch[k] = str(v).strip()  # 提交空串 = 保持已存值不变
            continue
        if k in BOOL_KEYS:
            patch[k] = "1" if v in (True, 1, "1", "true", "on") else "0"
            continue
        if k in INT_KEYS:
            try:
                patch[k] = int(v)
            except (TypeError, ValueError):
                raise HTTPException(400, f"{k} 必须是整数")
            continue
        patch[k] = str(v).strip()
    if "mode" in patch:
        _require(patch["mode"] in ("realtime", "digest"), "mode 只能是 realtime 或 digest")
    if "check_interval_min" in patch:
        _require(1 <= patch["check_interval_min"] <= 1440, "检查间隔需在 1~1440 分钟之间")
    if "star_sync_interval_min" in patch:
        _require(5 <= patch["star_sync_interval_min"] <= 1440, "星标同步间隔需在 5~1440 分钟之间")
    if "changelog_max_lines" in patch:
        _require(0 <= patch["changelog_max_lines"] <= 100, "日志截断行数需在 0~100（0 表示不截断）")
    if "digest_times" in patch:
        scheduler.parse_digest_times(patch["digest_times"])
        patch["digest_times"] = patch["digest_times"] or "08:00,20:00"
    if "wecom_msg_style" in patch:
        _require(patch["wecom_msg_style"] in ("text", "markdown"), "消息样式只能是 text 或 markdown")
    if "translate_provider" in patch:
        _require(patch["translate_provider"] in ("mymemory", "baidu"), "翻译渠道只能是 mymemory 或 baidu")
    db.set_settings(patch)
    return _mask_settings(_apply_runtime(state))


# ---------- 仓库管理 ----------

@app.get("/api/repos")
async def list_repos(q: str = "", offset: int = 0, limit: int = 100, hidden: int = 0, sort: str = "name"):
    limit = min(max(limit, 1), 500)
    _require(sort in ("name", "starred", "checked", "pushed"), "sort 只支持 name/starred/checked/pushed")
    items, total = db.list_repos(q, offset, limit, 1 if hidden else 0, sort)
    brief = db.latest_release_brief([r["id"] for r in items])
    for r in items:
        r.update(brief.get(r["id"], {}))
    return {"total": total, "items": items}


@app.post("/api/repos/batch")
async def repos_batch(body: dict):
    ids = [int(i) for i in (body.get("ids") or []) if str(i).isdigit()]
    action = body.get("action")
    _require(ids, "未选择任何仓库")
    _require(action in ("enable", "disable", "hide"), "action 只支持 enable/disable/hide")
    if action == "enable":
        db.batch_notify(ids, True)
    elif action == "disable":
        db.batch_notify(ids, False)
    else:
        db.batch_hide(ids)
    return {"ok": True, "count": len(ids)}


@app.post("/api/repos")
async def add_repo(body: dict):
    full = (body.get("full_name") or "").strip().strip("/")
    _require(full and full.count("/") == 1, "格式应为 owner/repo，例如 cli/cli")
    st, info = await state["gh"].get_repo(full)
    _require(st == "ok", f"仓库不可访问（{st}），请确认名称是否正确")
    created = db.add_manual_repo(info)
    return {"ok": True, "created": created, "repo": info}


@app.post("/api/repos/toggle_all")
async def toggle_all(body: dict):
    db.toggle_all(bool(body.get("enabled", True)))
    return {"ok": True}


@app.post("/api/repos/{repo_id}/toggle")
async def toggle_repo(repo_id: int, body: dict):
    db.toggle_repo(repo_id, body.get("enabled"))
    return {"ok": True}


@app.post("/api/repos/{repo_id}/pin")
async def pin_repo(repo_id: int, body: dict):
    db.pin_repo(repo_id, body.get("pinned"))
    return {"ok": True}


@app.post("/api/repos/{repo_id}/hide")
async def hide_repo(repo_id: int):
    db.hide_repo(repo_id)
    return {"ok": True}


@app.post("/api/repos/{repo_id}/unhide")
async def unhide_repo(repo_id: int):
    db.unhide_repo(repo_id)
    return {"ok": True}


# ---------- 历史与触发 ----------

@app.get("/api/history")
async def history(limit: int = 100):
    return {"items": db.list_history(min(max(limit, 1), 500))}


@app.post("/api/translate")
async def translate_body(body: dict):
    """把某仓库最新 Release 日志翻译为中文（带缓存；失败回退原文并说明原因）。"""
    try:
        rid = int(body.get("repo_id") or 0)
    except (TypeError, ValueError):
        raise HTTPException(400, "repo_id 必须是整数")
    b = db.latest_release_brief([rid]).get(rid) or {}
    raw = b.get("rel_body") or ""
    _require(raw, "该仓库没有已存储的更新日志")
    cleaned = notify.md_to_text(raw)
    s = db.get_settings()
    if str(s.get("translate_enabled", "1")) != "1":
        return {"text": cleaned, "translated": False, "reason": "翻译开关已关闭（设置页可开启）"}
    if translate.is_mostly_cjk(cleaned):
        return {"text": cleaned, "translated": False, "reason": "日志已是中文"}
    try:
        out = await translate.translate_text(cleaned)
        return {"text": out, "translated": True}
    except Exception as e:
        return {"text": cleaned, "translated": False, "reason": f"翻译失败（已显示原文）: {e}"[:200]}


@app.get("/api/task_status")
async def task_status():
    """手动任务的实时状态：{name: {done, ok, msg}}，前端据此弹完成提示并刷新。"""
    return {k: dict(v) for k, v in state["tasks_info"].items()}


@app.post("/api/check_now")
async def check_now():
    t = state["tasks"].get("check")
    if t and not t.done():
        return {"ok": True, "msg": "上一轮检查仍在进行中", "running": True}
    state["tasks"]["check"] = asyncio.create_task(_run_job("check", scheduler.check_releases_job))
    return {"ok": True, "msg": "已开始检查全部仓库"}


@app.post("/api/sync_now")
async def sync_now():
    _require(state["gh"].has_token, "请先在设置页配置并保存 GitHub Token")
    t = state["tasks"].get("sync")
    if t and not t.done():
        return {"ok": True, "msg": "星标同步仍在进行中", "running": True}
    state["tasks"]["sync"] = asyncio.create_task(_run_job("sync", scheduler.sync_starred_job))
    return {"ok": True, "msg": "已开始同步星标列表"}


@app.post("/api/digest_now")
async def digest_now():
    t = state["tasks"].get("digest")
    if t and not t.done():
        return {"ok": True, "msg": "汇总推送仍在进行中", "running": True}
    state["tasks"]["digest"] = asyncio.create_task(_run_job("digest", scheduler.digest_job))
    return {"ok": True, "msg": "已开始执行汇总推送"}


@app.post("/api/test_channel")
async def test_channel(body: dict):
    ch = body.get("channel")
    # 测试前用最新设置热更新通道装配
    state["notifier"].reload(db.get_settings())
    notifier: notify.Notifier = state["notifier"]
    _require(ch in notifier.channels, f"通道 {notify.CHANNEL_LABELS.get(ch, ch)} 未生效（请检查凭据是否填写完整且开关已打开）")
    label = notify.CHANNEL_LABELS.get(ch, ch)
    msg = notify.build_test_message(label)
    try:
        await notifier.send_one(ch, msg)
    except Exception as e:
        db.add_history("[测试]", "-", ch, "fail", f"{type(e).__name__}: {e}"[:300])
        raise HTTPException(400, f"发送失败: {type(e).__name__}: {e}")
    db.add_history("[测试]", "-", ch, "sent", "")
    return {"ok": True}
