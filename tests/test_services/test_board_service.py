"""service 层单元测试：脱离 HTTP，直接验证业务计算。"""

from __future__ import annotations

from app.schemas import GameCreate, QuoteCreate
from app.services import AssetService, BoardService


async def test_board_rows_are_sorted_by_created_desc(
    board_service: BoardService, asset_service: AssetService
) -> None:
    """新加的资产要排在最前面（和列表页顺序一致）。"""
    await asset_service.create(GameCreate(name="先买的", cost_price=1000))
    await asset_service.create(GameCreate(name="后买的", cost_price=2000))

    board = await board_service.build()
    assert [row.name for row in board.rows] == ["后买的", "先买的"]


async def test_zero_cost_asset_has_no_profit_rate(
    board_service: BoardService, asset_service: AssetService
) -> None:
    """成本为 0 时收益率无意义，应给 None 而不是 ZeroDivisionError。"""
    game = await asset_service.create(GameCreate(name="朋友送的", cost_price=0))
    await asset_service.add_quote(game.id, QuoteCreate(merchant="淘宝", price=5000))

    board = await board_service.build()
    row = board.rows[0]
    assert row.avg_price == 5000
    assert row.profit == 5000
    assert row.profit_rate is None


async def test_latest_quote_wins_same_day(
    board_service: BoardService, asset_service: AssetService
) -> None:
    """同一天录两次价，应以最后录入的为准（用自增 id 定位最新，不依赖时间戳精度）。"""
    game = await asset_service.create(GameCreate(name="同天两次", cost_price=10000))
    await asset_service.add_quote(game.id, QuoteCreate(merchant="淘宝", price=8000))
    await asset_service.add_quote(game.id, QuoteCreate(merchant="淘宝", price=9000))

    board = await board_service.build()
    assert board.rows[0].quotes["淘宝"].price == 9000
    assert board.rows[0].avg_price == 9000


async def test_profit_rate_rounding(
    board_service: BoardService, asset_service: AssetService
) -> None:
    """收益率保留一位小数（290/328 → -11.6%）。"""
    game = await asset_service.create(GameCreate(name="取整", cost_price=32800))
    await asset_service.add_quote(game.id, QuoteCreate(merchant="闲鱼", price=29000))

    board = await board_service.build()
    assert board.rows[0].profit_rate == -11.6


async def test_recycler_quotes_do_not_count(
    board_service: BoardService, asset_service: AssetService
) -> None:
    """只有回收商报价时，看板当作「没有行情」，不能拿去算盈亏。"""
    game = await asset_service.create(GameCreate(name="只有回收商", cost_price=30000))
    await asset_service.add_quote(game.id, QuoteCreate(merchant="老猎人", price=29000))

    board = await board_service.build()
    row = board.rows[0]
    assert row.quotes == {}
    assert row.avg_price is None
    assert row.profit is None
