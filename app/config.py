"""应用配置。

所有配置项均可通过环境变量覆盖，方便本地调整而不用改代码。
金额统一以「分」为单位存储，避免浮点误差。
"""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

# 若项目根目录存在 .env，自动加载（需要 python-dotenv，可选依赖）
try:
    from dotenv import load_dotenv

    load_dotenv(BASE_DIR / ".env")
except ImportError:  # 没装 dotenv 时退化为纯环境变量
    pass

DB_PATH = Path(os.getenv("GPT_DB_PATH", str(DATA_DIR / "tracker.db")))

APP_NAME = "玩账日记 · 游戏资产回收价看板"
HOST = os.getenv("GPT_HOST", "127.0.0.1")
PORT = int(os.getenv("GPT_PORT", "8000"))

# 每日采集时间（24 小时制，本地时区）
DAILY_HOUR = int(os.getenv("GPT_DAILY_HOUR", "9"))
DAILY_MINUTE = int(os.getenv("GPT_DAILY_MINUTE", "0"))

# 预置回收商；页面里可以自由增删，这里只做下拉默认值
DEFAULT_MERCHANTS: list[str] = [
    "老猎人",
    "闪金电玩",
    "海螺电玩",
    "闲鱼",
    "淘宝",
]

# 公开页面采集限速：每次请求之间随机停顿，降低打扰他人服务器的概率
CRAWL_MIN_DELAY = float(os.getenv("GPT_CRAWL_MIN_DELAY", "3.0"))
CRAWL_MAX_DELAY = float(os.getenv("GPT_CRAWL_MAX_DELAY", "8.0"))

# 时效阈值（天）
FRESH_DAYS = 3
STALE_DAYS = 14
