"""资产表的数据访问。"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Game


class GameRepository:
    """``games`` 表的读写操作。"""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_all(self) -> Sequence[Game]:
        """按创建时间倒序返回全部资产。"""
        stmt = select(Game).order_by(Game.created_at.desc(), Game.id.desc())
        return (await self._session.scalars(stmt)).all()

    async def list_watched(self) -> Sequence[Game]:
        """只返回 ``watch=1``（关注中）的资产，供定时采集使用。"""
        stmt = select(Game).where(Game.watch == 1).order_by(Game.created_at.desc(), Game.id.desc())
        return (await self._session.scalars(stmt)).all()

    async def get(self, game_id: int) -> Game | None:
        """按主键查询，不存在返回 None。"""
        return await self._session.get(Game, game_id)

    async def get_by_name(self, name: str) -> Game | None:
        """按名称精确匹配（CSV 导入用），返回最早创建的一条。"""
        stmt = select(Game).where(Game.name == name).order_by(Game.id).limit(1)
        return (await self._session.scalars(stmt)).first()

    async def create(self, **fields: Any) -> Game:
        """插入一条资产并回读自动生成字段（id / created_at）。"""
        game = Game(**fields)
        self._session.add(game)
        await self._session.flush()
        await self._session.refresh(game)
        return game

    async def update(self, game: Game, fields: Mapping[str, Any]) -> Game:
        """按字段字典更新（字段白名单由 schema 层保证）。"""
        for key, value in fields.items():
            setattr(game, key, value)
        await self._session.flush()
        await self._session.refresh(game)
        return game

    async def delete(self, game: Game) -> None:
        """删除资产（其报价由表级外键 ON DELETE CASCADE 一并删除）。"""
        await self._session.delete(game)
        await self._session.flush()
