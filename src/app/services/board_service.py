"""看板组装：把资产 + 最新报价算成「成本 / 各商家回收价 / 最高价 / 盈亏 / 时效」。"""

from __future__ import annotations

from ..config import settings
from ..repositories import GameRepository, QuoteRepository
from ..schemas import BoardData, BoardRow, BoardSummary, QuoteCell
from ..utils import days_since, freshness_of


class BoardService:
    """只读服务：不做任何写操作，纯计算视图。"""

    def __init__(self, games: GameRepository, quotes: QuoteRepository) -> None:
        self._games = games
        self._quotes = quotes

    async def build(self) -> BoardData:
        """组装整张看板。

        采用「一次取全量最新报价 + 内存聚合」而不是按资产 N 次查询，
        几十到上千件资产都只是一次 SQL，避免 N+1。

        Returns:
            ``BoardData``：行数据、汇总、动态商家列。
        """
        games = await self._games.list_all()
        latest = await self._quotes.latest_by_game()

        rows: list[BoardRow] = []
        merchant_set: set[str] = set()
        total_cost = 0
        total_best = 0

        for game in games:
            quotes_of_game = latest.get(game.id, {})
            cells: dict[str, QuoteCell] = {}
            best_merchant: str | None = None
            best_price: int | None = None
            best_days = 999

            for merchant, quote in quotes_of_game.items():
                merchant_set.add(merchant)
                days = days_since(quote.created_at)
                cells[merchant] = QuoteCell(
                    price=quote.price,
                    quote_date=quote.quote_date,
                    source=quote.source,
                    days=days,
                    freshness=freshness_of(days),
                )
                if best_price is None or quote.price > best_price:
                    best_price = quote.price
                    best_merchant = merchant
                    best_days = days

            profit: int | None = None
            profit_rate: float | None = None
            if best_price is not None:
                profit = best_price - game.cost_price
                # 成本为 0 时收益率无意义，给 None 让前端显示占位符
                profit_rate = round(profit / game.cost_price * 100, 1) if game.cost_price else None

            total_cost += game.cost_price
            if best_price is not None:
                total_best += best_price

            rows.append(
                BoardRow(
                    id=game.id,
                    name=game.name,
                    platform=game.platform,
                    category=game.category,
                    cost_price=game.cost_price,
                    purchase_date=game.purchase_date,
                    note=game.note,
                    watch=game.watch,
                    quotes=cells,
                    best_merchant=best_merchant,
                    best_price=best_price,
                    profit=profit,
                    profit_rate=profit_rate,
                    days=best_days,
                    freshness=freshness_of(best_days),
                )
            )

        total_profit = total_best - total_cost
        summary = BoardSummary(
            count=len(rows),
            total_cost=total_cost,
            total_best=total_best,
            total_profit=total_profit,
            total_profit_rate=(round(total_profit / total_cost * 100, 1) if total_cost else None),
            stale_count=sum(1 for row in rows if row.freshness == "stale"),
        )

        return BoardData(rows=rows, summary=summary, merchants=self._order_merchants(merchant_set))

    @staticmethod
    def _order_merchants(merchant_set: set[str]) -> list[str]:
        """商家列排序：先按预置顺序，剩下的按名字追加在后。"""
        ordered = [m for m in settings.default_merchants if m in merchant_set]
        ordered += [m for m in sorted(merchant_set) if m not in ordered]
        return ordered
