"""应用配置。

用 pydantic-settings 统一管理，优先级：环境变量 > .env > 代码默认值。
环境变量统一带 ``GPT_`` 前缀（如 ``GPT_PORT=9000``），与 .env 文件保持同一套命名。

金额字段一律以「分」为单位存储（int），展示时再转元，避免浮点误差。
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# src/app/config.py -> parents[0]=app, parents[1]=src, parents[2]=项目根
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


class Settings(BaseSettings):
    """全局配置对象。"""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        env_prefix="GPT_",
        extra="ignore",
    )

    # --- 应用信息 ---
    app_name: str = "玩账日记 · 游戏资产回收价看板"
    version: str = "0.8.1"
    debug: bool = False

    # --- 服务监听 ---
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)

    # --- 数据存储 ---
    db_path: Path = DATA_DIR / "tracker.db"

    # --- 定时采集 ---
    enable_scheduler: bool = True
    daily_hour: int = Field(default=9, ge=0, le=23)
    daily_minute: int = Field(default=0, ge=0, le=59)
    crawl_min_delay: float = Field(default=3.0, ge=0.0)
    crawl_max_delay: float = Field(default=8.0, ge=0.0)

    # --- 打开页面自动查一轮行情 ---
    refresh_on_open: bool = Field(
        default=True, description="打开看板就查一轮四平台价（没配采集源时只会空跑并如实提示）"
    )
    refresh_cooldown_sec: int = Field(
        default=600, ge=0, le=86400, description="两轮之间的最小间隔（秒），0=不限制"
    )

    # --- 真实浏览器采集（用你自己的登录态查价）---
    browser_collect: bool = Field(
        default=True,
        description="启用浏览器采集器：用 data/browser-profile 里的登录态查四平台价",
    )
    browser_headless: bool = Field(
        default=False,
        description="无头模式。默认 False——无头更容易被判成机器人，出问题先看窗口里发生了什么",
    )
    browser_max_games: int = Field(
        default=10, ge=1, le=50, description="单轮最多查几件资产（四平台 × N，别一次开太多）"
    )
    browser_site_delay: float = Field(
        default=1.2, ge=0.0, le=30.0, description="同一件资产在四个站点之间的间隔（秒）"
    )
    browser_launch_timeout: float = Field(
        default=30.0, ge=5.0, le=120.0, description="拉起浏览器的超时（秒），超时只让本轮失败"
    )

    # --- 价格时效阈值（天） ---
    fresh_days: int = Field(default=3, ge=0)
    stale_days: int = Field(default=14, ge=0)

    # --- 图片识别（截图导入资产）---
    ocr_enabled: bool = True
    ocr_min_score: float = Field(default=0.5, ge=0.0, le=1.0)
    ocr_max_side: int = Field(default=2000, ge=400, description="识别前把图片长边缩到多少像素")
    ocr_max_upload_mb: int = Field(default=12, ge=1, le=50, description="上传图片大小上限")

    # --- 名称联网补全（把「塞尔...」补成「塞尔达传说 王国之泪」）---
    lookup_enabled: bool = Field(default=True, description="总开关：关掉后完全离线，只靠本地别名表")
    lookup_timeout: float = Field(default=3.5, ge=1.0, le=15.0, description="单源超时（秒）")
    lookup_concurrency: int = Field(
        default=3, ge=1, le=10, description="同时补全几条，别把公开库打疼"
    )

    # --- 预置回收商（仅作前端下拉默认值，不限制实际录入） ---
    default_merchants: list[str] = Field(default_factory=lambda: ["淘宝", "京东", "拼多多", "闲鱼"])

    # --- 看板展示哪些平台 ---
    # 白名单：只有这几个平台会出现在表格列里，老猎人 / 闪金电玩这类第三方回收商
    # 即使库里有报价也不显示（数据不删，改这里就能恢复展示）。
    board_platforms: list[str] = Field(
        default_factory=lambda: ["淘宝", "京东", "拼多多", "闲鱼"],
        description="看板展示的平台（按此顺序成列），其余商家只存不展示",
    )

    @property
    def database_url(self) -> str:
        """异步 SQLite 连接串（aiosqlite 驱动）。"""
        return f"sqlite+aiosqlite:///{self.db_path.as_posix()}"

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """返回配置单例（lru_cache 保证进程内只解析一次环境变量）。"""
    return Settings()


settings = get_settings()
