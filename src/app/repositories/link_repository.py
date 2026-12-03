"""商品链接表的数据访问。"""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import delete as sql_delete
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import GameLink


class GameLinkRepository:
    """``game_links`` 表的读写操作。"""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_for_game(self, game_id: int) -> Sequence[GameLink]:
        """某件资产绑的全部链接（按平台名排序，展示稳定）。"""
        stmt = select(GameLink).where(GameLink.game_id == game_id).order_by(GameLink.platform)
        return (await self._session.scalars(stmt)).all()

    async def get(self, game_id: int, platform: str) -> GameLink | None:
        """取某件资产在某个平台的链接。"""
        stmt = select(GameLink).where(GameLink.game_id == game_id, GameLink.platform == platform)
        return (await self._session.scalars(stmt)).first()

    async def links_by_game(self) -> dict[int, dict[str, str]]:
        """全量链接，按 ``{game_id: {platform: url}}`` 返回。

        采集一轮要看所有资产的链接，一次 SQL 拿全，别在循环里 N 次查询。
        """
        stmt = select(GameLink)
        grouped: dict[int, dict[str, str]] = {}
        for link in (await self._session.scalars(stmt)).all():
            grouped.setdefault(link.game_id, {})[link.platform] = link.url
        return grouped

    async def upsert(self, game_id: int, platform: str, url: str, title: str | None) -> GameLink:
        """绑定链接：同平台已有就覆盖，没有就新建。

        覆盖而不是报错——用户重新粘一条，通常就是想换成那件。
        """
        existing = await self.get(game_id, platform)
        if existing is not None:
            existing.url = url
            existing.title = title
            await self._session.flush()
            await self._session.refresh(existing)
            return existing

        link = GameLink(game_id=game_id, platform=platform, url=url, title=title)
        self._session.add(link)
        await self._session.flush()
        await self._session.refresh(link)
        return link

    async def delete(self, game_id: int, platform: str) -> bool:
        """解绑；返回是否真的删掉了一条。"""
        stmt = sql_delete(GameLink).where(
            GameLink.game_id == game_id, GameLink.platform == platform
        )
        result = await self._session.execute(stmt)
        await self._session.flush()
        return bool(result.rowcount)

    async def delete_by_game(self, game_id: int) -> None:
        """删掉某件资产的全部链接（删资产时显式清理，不依赖外键 PRAGMA）。"""
        await self._session.execute(sql_delete(GameLink).where(GameLink.game_id == game_id))
        await self._session.flush()
