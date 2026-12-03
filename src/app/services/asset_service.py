"""资产与报价的业务操作。

这里承载「一次操作要么全成功、要么全回滚」的事务语义，
以及"资产不存在要报错"之类的规则判断。
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from ..collectors.manual import parse_quotes_csv
from ..exceptions import NotFoundError
from ..models import Game, Quote
from ..repositories import GameLinkRepository, GameRepository, QuoteRepository
from ..schemas import GameCreate, GameUpdate, QuoteCreate


class AssetService:
    """资产的增删改查 + 报价录入。"""

    def __init__(
        self,
        session: AsyncSession,
        games: GameRepository,
        quotes: QuoteRepository,
        links: GameLinkRepository | None = None,
    ) -> None:
        self._session = session
        self._games = games
        self._quotes = quotes
        self._links = links

    # ---------------- 查询 ----------------
    async def list_assets(self) -> Sequence[Game]:
        """全部资产（创建时间倒序）。"""
        return await self._games.list_all()

    async def get_asset(self, game_id: int) -> Game:
        """按 id 取资产，不存在则抛 ``NotFoundError``。"""
        game = await self._games.get(game_id)
        if game is None:
            raise NotFoundError(f"资产不存在: id={game_id}")
        return game

    # ---------------- 写入 ----------------
    async def create(self, data: GameCreate) -> Game:
        """新增资产。"""
        game = await self._games.create(**data.model_dump())
        await self._session.commit()
        return game

    async def update(self, game_id: int, data: GameUpdate) -> Game:
        """局部更新资产；未传的字段保持原值。"""
        game = await self.get_asset(game_id)
        fields = data.model_dump(exclude_unset=True)
        if not fields:
            return game
        updated = await self._games.update(game, fields)
        await self._session.commit()
        return updated

    async def delete(self, game_id: int) -> None:
        """删除资产及其全部报价。"""
        game = await self.get_asset(game_id)
        # 显式删子表：不依赖 SQLite 的 PRAGMA 是否生效，行为更可预期
        if self._links is not None:
            await self._links.delete_by_game(game_id)
        await self._quotes.delete_by_game(game_id)
        await self._games.delete(game)
        await self._session.commit()

    # ---------------- 报价 ----------------
    async def add_quote(self, game_id: int, data: QuoteCreate) -> Quote:
        """给指定资产录入一条报价。"""
        await self.get_asset(game_id)
        quote = await self._quotes.add(
            game_id=game_id,
            merchant=data.merchant,
            price=data.price,
            source="manual",
            quote_date=data.quote_date,
        )
        await self._session.commit()
        return quote

    async def confirm_unchanged(self, game_id: int) -> int:
        """「价格没变」：按原价重录一遍，只刷新时间戳。

        这是把「每天刷新价格」的成本从"重填数字"降到"点一下"的关键操作。

        Returns:
            刷新的商家数量；没有任何历史报价时返回 0。
        """
        await self.get_asset(game_id)
        latest = await self._quotes.latest_for_game(game_id)
        for merchant, quote in latest.items():
            await self._quotes.add(
                game_id=game_id,
                merchant=merchant,
                price=quote.price,
                source="manual",
            )
        if latest:
            await self._session.commit()
        return len(latest)

    async def import_quotes_csv(self, path: str | Path) -> dict[str, object]:
        """从 CSV 批量导入报价。

        按**游戏名精确匹配**已有资产，匹配不上的行跳过并记录下来
        （宁可报错也不猜，避免把价格记到别的卡上）。

        Returns:
            ``{"imported": int, "skipped": int, "errors": list[str]}``
        """
        parsed = parse_quotes_csv(path)
        errors = list(parsed.errors)
        imported = 0
        skipped = parsed.skipped

        for row in parsed.rows:
            game = await self._games.get_by_name(row.game_name)
            if game is None:
                skipped += 1
                errors.append(f"资产不存在，已跳过: {row.game_name}")
                continue
            await self._quotes.add(
                game_id=game.id,
                merchant=row.merchant,
                price=row.price,
                source="csv",
            )
            imported += 1

        if imported:
            await self._session.commit()
        return {"imported": imported, "skipped": skipped, "errors": errors}
