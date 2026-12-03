"""看板接口测试：平台均价、盈亏、汇总、平台白名单。

看板只认电商平台（淘宝 / 京东 / 拼多多 / 闲鱼），第三方回收商（老猎人、闪金电玩）
即使库里有报价也不进表格——这里要盯住这条边界不被改回去。
"""

from __future__ import annotations

from httpx import AsyncClient

from app.db.session import get_sessionmaker
from app.repositories import QuoteRepository


async def _seed(client: AsyncClient) -> int:
    """灌一份样本数据，返回第一件资产 id。

    塞尔达：淘宝 300 / 京东 310 / 闲鱼 320，外加一条老猎人 285（应被隐藏）
    手柄：闲鱼 360
    """
    zelda = (
        await client.post(
            "/api/v1/games",
            json={"name": "塞尔达传说 王国之泪", "platform": "NS", "cost_price": 32800},
        )
    ).json()["id"]
    for merchant, price in (
        ("淘宝", 30000),
        ("京东", 31000),
        ("闲鱼", 32000),
        ("老猎人", 28500),
    ):
        await client.post(
            f"/api/v1/games/{zelda}/quotes", json={"merchant": merchant, "price": price}
        )

    pad = (
        await client.post(
            "/api/v1/games",
            json={
                "name": "PS5 DualSense 手柄",
                "platform": "PS5",
                "category": "device",
                "cost_price": 49900,
            },
        )
    ).json()["id"]
    await client.post(f"/api/v1/games/{pad}/quotes", json={"merchant": "闲鱼", "price": 36000})
    return zelda


async def test_board_uses_platform_average_for_profit(client: AsyncClient) -> None:
    """盈亏按平台均价算：成本 328 元、均价 310 元 → -18 元 / -5.5%。"""
    await _seed(client)
    board = (await client.get("/api/v1/board")).json()

    zelda = next(row for row in board["rows"] if row["name"] == "塞尔达传说 王国之泪")
    assert zelda["avg_price"] == 31000
    assert zelda["profit"] == -1800
    assert zelda["profit_rate"] == -5.5
    # 均价最高的平台单独标出来，方便一眼看出「哪个平台卖得贵」
    assert zelda["best_price"] == 32000
    assert zelda["best_merchant"] == "闲鱼"


async def test_third_party_recyclers_are_hidden(client: AsyncClient) -> None:
    """老猎人的报价不进表格，但记录本身还在（不该被删）。"""
    zelda_id = await _seed(client)
    board = (await client.get("/api/v1/board")).json()
    zelda = next(row for row in board["rows"] if row["name"] == "塞尔达传说 王国之泪")

    assert "老猎人" not in zelda["quotes"]
    assert set(zelda["quotes"]) == {"淘宝", "京东", "闲鱼"}
    assert board["merchants"] == ["淘宝", "京东", "拼多多", "闲鱼"]

    # 数据没删：库里仍留着老猎人那条
    async with get_sessionmaker()() as session:
        history = await QuoteRepository(session).history(zelda_id)
    assert "老猎人" in {quote.merchant for quote in history}


async def test_same_platform_merchants_are_averaged(client: AsyncClient) -> None:
    """同一平台录了两家店，该格取两者平均。"""
    game_id = (
        await client.post("/api/v1/games", json={"name": "两家店", "cost_price": 30000})
    ).json()["id"]
    for merchant, price in (("京东", 30000), ("京东-自营", 31000)):
        await client.post(
            f"/api/v1/games/{game_id}/quotes", json={"merchant": merchant, "price": price}
        )

    board = (await client.get("/api/v1/board")).json()
    row = board["rows"][0]
    assert row["quotes"]["京东"]["price"] == 30500
    assert row["avg_price"] == 30500  # 只有京东一个有报价，均价就是它


async def test_board_summary_totals(client: AsyncClient) -> None:
    """汇总：总投入 827 元，均价总值 670 元（310 + 360），总盈亏 -157 元。"""
    await _seed(client)
    summary = (await client.get("/api/v1/board")).json()["summary"]

    assert summary["count"] == 2
    assert summary["priced_count"] == 2
    assert summary["total_cost"] == 82700
    assert summary["total_value"] == 67000
    assert summary["total_profit"] == -15700
    assert summary["total_profit_rate"] == -19.0
    assert summary["stale_count"] == 0


async def test_asset_without_quotes_has_no_profit(client: AsyncClient) -> None:
    """没有报价的资产：avg_price / profit 为 None，且不计入均价总值与盈亏分母。"""
    await client.post("/api/v1/games", json={"name": "还没查价", "cost_price": 10000})
    board = (await client.get("/api/v1/board")).json()

    row = board["rows"][0]
    assert row["avg_price"] is None
    assert row["best_price"] is None
    assert row["profit"] is None
    assert row["profit_rate"] is None
    assert row["freshness"] == "stale"
    assert board["summary"]["total_cost"] == 10000
    assert board["summary"]["total_value"] == 0
    assert board["summary"]["priced_count"] == 0
    # 一件有报价的都没有，收益率不能拿 0 当分母算出 -100%
    assert board["summary"]["total_profit_rate"] is None


async def test_profit_ignores_assets_without_quotes(client: AsyncClient) -> None:
    """没报价的资产不能拖累收益率：只拿有报价的那部分成本做分母。"""
    await _seed(client)  # 两件都有报价：成本 827 元、均价 670 元
    await client.post("/api/v1/games", json={"name": "还没查价", "cost_price": 100000})

    summary = (await client.get("/api/v1/board")).json()["summary"]
    assert summary["count"] == 3
    assert summary["priced_count"] == 2
    assert summary["total_cost"] == 182700  # 总投入含没报价的
    assert summary["total_value"] == 67000
    # 盈亏只看两件有报价的：670 - 827 = -157 元，不是 -1157
    assert summary["total_profit"] == -15700
    assert summary["total_profit_rate"] == -19.0


async def test_page_renders_with_board_data(client: AsyncClient) -> None:
    """首页要能正常渲染，且把资产名与金额带上。"""
    await _seed(client)
    resp = await client.get("/")
    assert resp.status_code == 200
    assert "塞尔达传说 王国之泪" in resp.text
    assert "玩账日记" in resp.text
    # 第三方回收商不该出现在页面任何位置
    assert "老猎人" not in resp.text
