"""看板接口测试：盈亏计算、最高价归属、汇总、动态商家列。"""

from __future__ import annotations

from httpx import AsyncClient


async def _seed(client: AsyncClient) -> int:
    """灌一份与 README 截图一致的样本数据，返回第一件资产 id。"""
    zelda = (
        await client.post(
            "/api/v1/games",
            json={"name": "塞尔达传说 王国之泪", "platform": "NS", "cost_price": 32800},
        )
    ).json()["id"]
    for merchant, price in (("老猎人", 28500), ("闪金电玩", 29000), ("海螺电玩", 27500)):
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


async def test_board_calculates_profit_and_best_merchant(client: AsyncClient) -> None:
    """最高价、盈亏、收益率都要算对（成本 328 元、最高回收 290 元 → -38 元 / -11.6%）。"""
    await _seed(client)
    board = (await client.get("/api/v1/board")).json()

    zelda = next(row for row in board["rows"] if row["name"] == "塞尔达传说 王国之泪")
    assert zelda["best_price"] == 29000
    assert zelda["best_merchant"] == "闪金电玩"
    assert zelda["profit"] == -3800
    assert zelda["profit_rate"] == -11.6


async def test_board_summary_totals(client: AsyncClient) -> None:
    """汇总：总投入 827 元，最高回收 650 元，总盈亏 -177 元。"""
    await _seed(client)
    summary = (await client.get("/api/v1/board")).json()["summary"]

    assert summary["count"] == 2
    assert summary["total_cost"] == 82700
    assert summary["total_best"] == 65000
    assert summary["total_profit"] == -17700
    assert summary["total_profit_rate"] == -21.4
    assert summary["stale_count"] == 0


async def test_merchants_column_follows_preset_order(client: AsyncClient) -> None:
    """商家列按预置顺序排列（老猎人→闪金→海螺→闲鱼），不受录入先后影响。"""
    await _seed(client)
    board = (await client.get("/api/v1/board")).json()
    assert board["merchants"] == ["老猎人", "闪金电玩", "海螺电玩", "闲鱼"]


async def test_asset_without_quotes_has_no_profit(client: AsyncClient) -> None:
    """没有报价的资产：profit / profit_rate 为 None，且不计入 total_best。"""
    await client.post("/api/v1/games", json={"name": "还没查价", "cost_price": 10000})
    board = (await client.get("/api/v1/board")).json()

    row = board["rows"][0]
    assert row["best_price"] is None
    assert row["profit"] is None
    assert row["profit_rate"] is None
    assert row["freshness"] == "stale"
    assert board["summary"]["total_cost"] == 10000
    assert board["summary"]["total_best"] == 0


async def test_page_renders_with_board_data(client: AsyncClient) -> None:
    """首页要能正常渲染，且把资产名与金额带上。"""
    await _seed(client)
    resp = await client.get("/")
    assert resp.status_code == 200
    assert "塞尔达传说 王国之泪" in resp.text
    assert "玩账日记" in resp.text
