"""看板组装：把资产 + 最新报价算成「成本 / 各平台均价 / 均价 / 盈亏 / 时效」。

这里刻意只认「电商平台」维度（淘宝 / 京东 / 拼多多 / 闲鱼），不认回收商：
平台价是行情，回收商报价是另一套口径，混在一张表里容易误判。

同一平台可能录了多家店的价（"淘宝-A店"、"淘宝-B店"），所以每格取的是**均价**。
"""

from __future__ import annotations

from collections.abc import Sequence

from ..config import settings
from ..repositories import GameRepository, QuoteRepository
from ..schemas import BoardData, BoardRow, BoardSummary, QuoteCell
from ..utils import days_since, freshness_of


def _platform_of(merchant: str, platforms: Sequence[str]) -> str | None:
    """把商家名归到展示平台上。

    Args:
        merchant: 录入时的商家名，可能是「淘宝」「淘宝-XX店」。
        platforms: 白名单，按展示顺序。

    Returns:
        命中的平台名；不在白名单里（老猎人、闪金电玩等）返回 ``None``。
    """
    name = merchant.strip()
    for platform in platforms:
        if name == platform:
            return platform
    # 允许「淘宝-XX店」「闲鱼自营」这类带后缀的写法
    for platform in platforms:
        if name.startswith(platform):
            return platform
    return None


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
            ``BoardData``：行数据、汇总、平台列。
        """
        games = await self._games.list_all()
        latest = await self._quotes.latest_by_game()
        platforms = list(settings.board_platforms)

        rows: list[BoardRow] = []
        total_cost = 0
        total_value = 0
        priced_cost = 0
        priced_count = 0

        for game in games:
            quotes_of_game = latest.get(game.id, {})

            # 先按平台归堆：同一平台的多家店算一个均价
            buckets: dict[str, list] = {}
            for merchant, quote in quotes_of_game.items():
                platform = _platform_of(merchant, platforms)
                if platform is None:
                    continue  # 第三方回收商：不展示，库里记录照旧保留
                buckets.setdefault(platform, []).append(quote)

            cells: dict[str, QuoteCell] = {}
            for platform, quotes in buckets.items():
                avg = round(sum(q.price for q in quotes) / len(quotes))
                # 时效按这一堆里最新的一条算，别让老报价把整格拖成「过时」
                newest = max(quotes, key=lambda q: (q.created_at, q.id))
                days = days_since(newest.created_at)
                cells[platform] = QuoteCell(
                    price=avg,
                    quote_date=newest.quote_date,
                    source=newest.source,
                    days=days,
                    freshness=freshness_of(days),
                )

            # 有报价的平台取平均 = 这件东西现在大概值多少
            avg_price: int | None = None
            avg_days = 999
            best_merchant: str | None = None
            best_price: int | None = None
            if cells:
                avg_price = round(sum(cell.price for cell in cells.values()) / len(cells))
                avg_days = min(cell.days for cell in cells.values())
                best_merchant, best_cell = max(cells.items(), key=lambda item: item[1].price)
                best_price = best_cell.price

            profit: int | None = None
            profit_rate: float | None = None
            if avg_price is not None:
                profit = avg_price - game.cost_price
                # 成本为 0 时收益率无意义，给 None 让前端显示占位符
                profit_rate = round(profit / game.cost_price * 100, 1) if game.cost_price else None

            total_cost += game.cost_price
            if avg_price is not None:
                total_value += avg_price
                # 盈亏只跟「有报价的资产」比：拿全部成本去减部分价值，
                # 一旦有几件没录价，收益率会被算成 -80% 这种失真数字
                priced_cost += game.cost_price
                priced_count += 1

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
                    avg_price=avg_price,
                    best_merchant=best_merchant,
                    best_price=best_price,
                    profit=profit,
                    profit_rate=profit_rate,
                    days=avg_days,
                    freshness=freshness_of(avg_days),
                )
            )

        total_profit = total_value - priced_cost
        summary = BoardSummary(
            count=len(rows),
            priced_count=priced_count,
            total_cost=total_cost,
            total_value=total_value,
            total_profit=total_profit,
            total_profit_rate=(round(total_profit / priced_cost * 100, 1) if priced_cost else None),
            stale_count=sum(1 for row in rows if row.freshness == "stale"),
        )

        return BoardData(rows=rows, summary=summary, merchants=platforms)
