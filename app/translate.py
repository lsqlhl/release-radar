"""更新日志翻译：支持多渠道（MyMemory 免密钥 / 百度翻译 API），带缓存与失败回退。"""
import asyncio
import hashlib

import httpx

from . import db
from .config import ENV

MYMEMORY_API = "https://api.mymemory.translated.net/get"
BAIDU_API = "https://fanyi-api.baidu.com/api/trans/vip/translate"

CHUNK = 400          # MyMemory 单请求上限 500 字节，留余量
BAIDU_CHUNK = 3000   # 百度 q 上限 6000 字节，中文按 3 字节算，留余量
MAX_CHARS = 6000     # 单条日志最多翻译的字符数


def is_mostly_cjk(t: str) -> bool:
    if not t:
        return True
    sample = t[:800]
    cjk = sum(1 for c in sample if "\u4e00" <= c <= "\u9fff")
    return cjk / max(len(sample), 1) > 0.25


def _chunks(text: str, size: int):
    buf = ""
    for ln in text.split("\n"):
        if len(buf.encode("utf-8")) + len(ln.encode("utf-8")) + 1 > size:
            if buf:
                yield buf
            while len(ln.encode("utf-8")) > size:   # 超长单行硬切
                b = ln.encode("utf-8")[:size].decode("utf-8", "ignore")
                yield b
                ln = ln[len(b):]
            buf = ln
        else:
            buf = buf + "\n" + ln if buf else ln
    if buf:
        yield buf


def _cache_key(provider: str, text: str) -> str:
    return hashlib.sha256((provider + "\x00" + text).encode("utf-8")).hexdigest()[:32]


async def _call_mymemory(text: str) -> str:
    params = {"q": text, "langpair": "Autodetect|zh-CN"}
    if ENV.mymemory_email:
        params["de"] = ENV.mymemory_email   # 注册邮箱可把每日额度提升到 50k 字符
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.get(MYMEMORY_API, params=params)
        d = r.json()
    if d.get("responseStatus") != 200 or not d.get("responseData"):
        raise RuntimeError(d.get("responseDetails") or "MyMemory 响应异常")
    return d["responseData"]["translatedText"] or ""


async def _call_baidu(text: str, appid: str, secret: str) -> str:
    """百度通用翻译 API：sign = MD5(appid + q + salt + 密钥)。"""
    import time as _time

    salt = str(_time.time())[:10]
    sign = hashlib.md5(f"{appid}{text}{salt}{secret}".encode("utf-8")).hexdigest()
    params = {
        "q": text,
        "from": "auto",
        "to": "zh",
        "appid": appid,
        "salt": salt,
        "sign": sign,
    }
    async with httpx.AsyncClient(timeout=25) as c:
        r = await c.post(BAIDU_API, data=params,
                         headers={"Content-Type": "application/x-www-form-urlencoded"})
        d = r.json()
    if "error_code" in d:
        msgs = {
            "52001": "请求过于频繁（标准版 QPS=1，请稍后再试）",
            "52002": "服务鉴权失败，请检查 APPID/密钥",
            "52003": "未经授权的请求（APPID 或签名错误）",
            "54001": "签名错误（密钥不正确）",
            "58003": "请求字符数超限",
        }
        raise RuntimeError(f"百度翻译错误 {d['error_code']}: {msgs.get(d['error_code'], d.get('error_msg', ''))}")
    if not d.get("trans_result"):
        raise RuntimeError(f"百度翻译响应异常: {str(d)[:120]}")
    return "\n".join(item.get("dst", "") for item in d["trans_result"])


async def _translate_chunk(provider: str, text: str) -> str:
    if provider == "baidu":
        s = db.get_settings()
        appid, secret = s.get("baidu_appid", ""), s.get("baidu_secret", "")
        if not (appid and secret):
            raise RuntimeError("百度翻译未配置 APPID/密钥（设置页→翻译服务）")
        return (await _call_baidu(text, appid, secret)) or text
    try:
        out = await _call_mymemory(text)
        return out or text
    except Exception as e:
        # 内容本身已是中文（或自动检测与目标语言相同）时直接保留原文
        if "DISTINCT LANGUAGES" in str(e).upper() or "SAME LANGUAGE" in str(e).upper():
            return text
        raise


async def translate_text(text: str, provider: str | None = None) -> str:
    """翻译纯文本。命中缓存直接返回；逐段翻译；失败抛异常（调用方回退原文）。"""
    s = db.get_settings()
    provider = provider or s.get("translate_provider", "mymemory") or "mymemory"
    if provider not in ("mymemory", "baidu"):
        provider = "mymemory"
    key = _cache_key(provider, text)
    row = db.q1("SELECT value FROM translations WHERE key=?", (key,))
    if row:
        return row["value"]
    chunk_size = BAIDU_CHUNK if provider == "baidu" else CHUNK
    out_parts = []
    if provider == "baidu":
        for ch in _chunks(text[:MAX_CHARS], chunk_size):
            if is_mostly_cjk(ch):
                out_parts.append(ch)
                continue
            out_parts.append(await _translate_chunk(provider, ch))
            await asyncio.sleep(1.1)   # 百度标准版 QPS=1，串行限速
    else:
        async with asyncio.Semaphore(3):
            for ch in _chunks(text[:MAX_CHARS], chunk_size):
                if is_mostly_cjk(ch):
                    out_parts.append(ch)
                    continue
                out_parts.append(await _translate_chunk(provider, ch))
                await asyncio.sleep(0.3)   # 温和限速，避开匿名配额限流
    out = "\n".join(out_parts)
    db.ex("INSERT OR REPLACE INTO translations(key, value) VALUES (?, ?)", (key, out))
    return out
