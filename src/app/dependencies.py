"""FastAPI 依赖注入。

所有 service 都在这里组装，路由函数只声明「我需要哪个 service」，
不关心 session / repository 怎么来的——方便测试时整体替换。
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from .db.session import get_sessionmaker
from .repositories import GameLinkRepository, GameRepository, LookupRepository, QuoteRepository
from .services import (
    AssetService,
    BoardService,
    CrawlService,
    ImportService,
    LinkService,
    RefreshService,
)


async def get_session() -> AsyncIterator[AsyncSession]:
    """每个请求一个会话；异常时回滚，退出时自动关闭。"""
    async with get_sessionmaker()() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


def get_asset_service(session: AsyncSession = Depends(get_session)) -> AssetService:
    """资产写操作服务。"""
    return AssetService(
        session, GameRepository(session), QuoteRepository(session), GameLinkRepository(session)
    )


def get_link_service(session: AsyncSession = Depends(get_session)) -> LinkService:
    """商品链接绑定服务。"""
    return LinkService(session, GameRepository(session), GameLinkRepository(session))


def get_board_service(session: AsyncSession = Depends(get_session)) -> BoardService:
    """看板只读服务。"""
    return BoardService(GameRepository(session), QuoteRepository(session))


def get_crawl_service(session: AsyncSession = Depends(get_session)) -> CrawlService:
    """采集编排服务。"""
    return CrawlService(
        session,
        GameRepository(session),
        QuoteRepository(session),
        None,
        GameLinkRepository(session),
    )


def get_refresh_service(session: AsyncSession = Depends(get_session)) -> RefreshService:
    """「打开页面就查一轮」的执行器（带冷却与单飞）。"""
    return RefreshService(
        session,
        GameRepository(session),
        QuoteRepository(session),
        None,
        GameLinkRepository(session),
    )


def get_import_service(session: AsyncSession = Depends(get_session)) -> ImportService:
    """截图导入服务（识别 + 名称补全 + 落库）。"""
    return ImportService(session, GameRepository(session), LookupRepository(session))
