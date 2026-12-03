"""pytest 全局配置。

关键点：先把 ``GPT_DB_PATH`` 指向临时目录，再 import 应用模块——
``settings`` 是模块级单例，只在首次 import 时读取环境变量。
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import AsyncIterator
from pathlib import Path

_TMP_DIR = Path(tempfile.mkdtemp(prefix="wanzhang-test-"))
os.environ["GPT_DB_PATH"] = str(_TMP_DIR / "test.db")
os.environ["GPT_ENABLE_SCHEDULER"] = "false"
# 测试默认离线：名称补全走本地别名表，不访问任何外部接口
os.environ["GPT_LOOKUP_ENABLED"] = "false"
# 测试不拉真浏览器：浏览器采集器要 GUI 和登录态，用例里用假采集器替身
os.environ["GPT_BROWSER_COLLECT"] = "false"
# 站点之间的礼貌等待在测试里没意义，设 0 免得每个用例白等 1.2 秒
os.environ["GPT_BROWSER_SITE_DELAY"] = "0"
# 用例要覆盖四家平台的聚合 / 绑定逻辑，所以测试环境把白名单全开。
# 线上默认只开淘宝（这条默认值由 tests/test_collectors/test_enabled_platforms.py 钉住）。
os.environ["GPT_ENABLED_PLATFORMS"] = '["淘宝", "京东", "拼多多", "闲鱼"]'

import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.db.base import Base  # noqa: E402
from app.db.session import get_engine, get_sessionmaker  # noqa: E402
from app.main import create_app  # noqa: E402
from app.repositories import GameRepository, QuoteRepository  # noqa: E402
from app.services import AssetService, BoardService  # noqa: E402


@pytest_asyncio.fixture(autouse=True)
async def clean_db() -> AsyncIterator[None]:
    """每个用例前后重建表，保证用例之间互不影响。"""
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield


@pytest_asyncio.fixture
async def client() -> AsyncIterator[AsyncClient]:
    """直连 ASGI 的测试客户端（不启动 lifespan，因此不会起定时任务）。"""
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client


@pytest_asyncio.fixture
async def asset_service() -> AsyncIterator[AssetService]:
    """service 层测试用：直接拿 session，不经 HTTP。"""
    async with get_sessionmaker()() as session:
        yield AssetService(session, GameRepository(session), QuoteRepository(session))


@pytest_asyncio.fixture
async def board_service() -> AsyncIterator[BoardService]:
    """看板计算测试用。"""
    async with get_sessionmaker()() as session:
        yield BoardService(GameRepository(session), QuoteRepository(session))
