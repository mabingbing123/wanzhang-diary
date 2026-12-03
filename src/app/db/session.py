"""异步数据库引擎与会话工厂。

引擎与会话工厂都是进程级单例，懒加载创建；``dispose_engine`` 供测试与
应用关闭时清理，避免多次运行 pytest 时复用已绑定的连接池。
"""

from __future__ import annotations

from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from ..config import settings
from .base import Base

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def _set_sqlite_pragma(dbapi_connection: object, _record: object) -> None:
    """SQLite 默认不开外键约束，这里显式打开，保证级联删除生效。"""
    cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def get_engine() -> AsyncEngine:
    """返回异步引擎单例。"""
    global _engine
    if _engine is None:
        _engine = create_async_engine(
            settings.database_url,
            echo=settings.debug,
            pool_pre_ping=True,
        )
        if settings.is_sqlite:
            event.listen(_engine.sync_engine, "connect", _set_sqlite_pragma)
    return _engine


def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    """返回会话工厂单例（``expire_on_commit=False`` 便于提交后继续读取属性）。"""
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(get_engine(), expire_on_commit=False)
    return _session_factory


async def init_db() -> None:
    """建表（幂等）。已存在的表不会被重建，因此旧数据安全。"""
    from .. import models  # noqa: F401  导入以注册元数据

    async with get_engine().begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def dispose_engine() -> None:
    """释放连接池并重置单例（应用关闭 / 测试隔离）。"""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
    _engine = None
    _session_factory = None
