"""报价表的数据访问。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Quote


class QuoteRepository:
    """``quotes`` 表的读写操作。"""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(
        self,
        *,
        game_id: int,
        merchant: str,
        price: int,
        source: str = "manual",
        quote_date: str | None = None,
    ) -> Quote:
        """追加一条报价（不覆盖历史，历史用于日后画价格曲线）。"""
        quote = Quote(
            game_id=game_id,
            merchant=merchant,
            price=price,
            source=source,
            quote_date=quote_date or date.today().isoformat(),
        )
        self._session.add(quote)
        await self._session.flush()
        await self._session.refresh(quote)
        return quote

    async def latest_by_game(self) -> dict[int, dict[str, Quote]]:
        """一次性取出所有资产的最新报价。

        用 ``MAX(id)`` 而不是 ``MAX(created_at)`` 定位最新一条：
        同一天录入多条时 created_at 可能完全相同，用自增主键才不会漏或重。

        Returns:
            ``{game_id: {merchant: Quote}}``
        """
        newest_ids = (
            select(
                Quote.game_id.label("game_id"),
                Quote.merchant.label("merchant"),
                func.max(Quote.id).label("max_id"),
            )
            .group_by(Quote.game_id, Quote.merchant)
            .subquery()
        )
        stmt = select(Quote).join(newest_ids, Quote.id == newest_ids.c.max_id)

        result: dict[int, dict[str, Quote]] = {}
        for quote in (await self._session.scalars(stmt)).all():
            result.setdefault(quote.game_id, {})[quote.merchant] = quote
        return result

    async def latest_for_game(self, game_id: int) -> dict[str, Quote]:
        """单个资产的最新报价（"价格没变"刷新时用）。"""
        all_latest = await self.latest_by_game()
        return all_latest.get(game_id, {})

    async def history(self, game_id: int, *, limit: int = 200) -> Sequence[Quote]:
        """某个资产的历史报价，按时间倒序（为后续价格曲线预留）。"""
        stmt = (
            select(Quote)
            .where(Quote.game_id == game_id)
            .order_by(Quote.created_at.desc(), Quote.id.desc())
            .limit(limit)
        )
        return (await self._session.scalars(stmt)).all()

    async def delete_by_game(self, game_id: int) -> int:
        """删除某资产的全部报价，返回删除条数。"""
        result = await self._session.execute(delete(Quote).where(Quote.game_id == game_id))
        return result.rowcount or 0

    async def bulk_add(self, rows: Sequence[dict[str, Any]]) -> int:
        """批量追加报价（CSV 导入用），返回写入条数。"""
        if not rows:
            return 0
        self._session.add_all([Quote(**row) for row in rows])
        await self._session.flush()
        return len(rows)
