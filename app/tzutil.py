"""时区与时间工具：优先系统 tzdata，找不到就解析 UTC 偏移，最后回退 +8。"""
from datetime import datetime, timedelta, timezone

try:
    from zoneinfo import ZoneInfo
except ImportError:  # Python < 3.9
    ZoneInfo = None

from .config import ENV

_FALLBACK = timezone(timedelta(hours=8))


def local_tz():
    name = ENV.timezone
    if ZoneInfo is not None:
        try:
            return ZoneInfo(name)
        except Exception:
            pass
    try:
        s = name.replace("UTC", "").replace("utc", "").strip()
        if s.startswith("+") or s.startswith("-"):
            sign = 1 if s[0] == "+" else -1
            body = s[1:]
            if ":" in body:
                h, m = body.split(":")
                return timezone(sign * timedelta(hours=int(h), minutes=int(m)))
            return timezone(sign * timedelta(hours=int(body)))
    except Exception:
        pass
    return _FALLBACK


def fmt_time(iso) -> str:
    """ISO8601(UTC) -> 本地时区 'YYYY-MM-DD HH:MM'"""
    if not iso:
        return "-"
    try:
        dt = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(local_tz()).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return str(iso)


def now_iso() -> str:
    return datetime.now(local_tz()).isoformat(timespec="seconds")
