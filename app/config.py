"""配置加载：环境变量优先，其次本地 .env 文件。"""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv

    # 本地开发时自动读取项目根目录 .env；Docker 里由 compose 注入环境变量
    load_dotenv()
except ImportError:
    pass


def _bool(v, default=False):
    if v is None or str(v).strip() == "":
        return default
    return str(v).strip().lower() in ("1", "true", "yes", "on")


class Env:
    def __init__(self):
        # ---- 基础 ----
        self.github_token = os.getenv("GITHUB_TOKEN", "").strip()
        self.github_api = os.getenv("GITHUB_API", "https://api.github.com").rstrip("/")
        self.admin_token = os.getenv("ADMIN_TOKEN", "").strip()
        self.data_dir = Path(os.getenv("DATA_DIR", "./data"))
        self.port = int(os.getenv("PORT", "8620") or "8620")
        self.timezone = os.getenv("TIMEZONE", "Asia/Shanghai").strip() or "Asia/Shanghai"
        # 配额保护阈值：GitHub 剩余配额低于该值时跳过本轮检查；0 = 关闭保护
        self.quota_guard_min = int(os.getenv("QUOTA_GUARD_MIN", "50") or "50")
        # ---- 行为 ----
        self.baseline_notify = _bool(os.getenv("BASELINE_NOTIFY"), False)
        self.star_sync_interval_min = int(os.getenv("STAR_SYNC_INTERVAL_MIN", "60") or "60")
        # ---- 通知通道凭据（留空即停用该通道）----
        self.wecom_corp_id = os.getenv("WECOM_CORP_ID", "").strip()
        self.wecom_agent_id = os.getenv("WECOM_AGENT_ID", "").strip()
        self.wecom_secret = os.getenv("WECOM_SECRET", "").strip()
        self.wecom_touser = os.getenv("WECOM_TOUSER", "@all").strip() or "@all"
        self.wecom_webhook_url = os.getenv("WECOM_WEBHOOK_URL", "").strip()
        self.serverchan_sendkey = os.getenv("SERVERCHAN_SENDKEY", "").strip()
        self.pushplus_token = os.getenv("PUSHPLUS_TOKEN", "").strip()
        self.tg_bot_token = os.getenv("TG_BOT_TOKEN", "").strip()
        self.tg_chat_id = os.getenv("TG_CHAT_ID", "").strip()
        # MyMemory 翻译接口可选邮箱：填写后每日免费额度从 5k 字符提升到 50k
        self.mymemory_email = os.getenv("MYMEMORY_EMAIL", "").strip()


ENV = Env()
