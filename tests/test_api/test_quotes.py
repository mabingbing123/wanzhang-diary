"""报价录入与「价格没变」接口测试。"""

from __future__ import annotations

from httpx import AsyncClient


async def _create_game(client: AsyncClient, cost: int = 32800) -> int:
    """建一件资产，返回 id。"""
    resp = await client.post(
        "/api/v1/games", json={"name": "塞尔达传说 王国之泪", "platform": "NS", "cost_price": cost}
    )
    return resp.json()["id"]


async def test_add_quote_returns_created_quote(client: AsyncClient) -> None:
    """录入报价后应返回完整记录，金额单位保持为分。"""
    game_id = await _create_game(client)
    resp = await client.post(
        f"/api/v1/games/{game_id}/quotes", json={"merchant": "闪金电玩", "price": 29000}
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["merchant"] == "闪金电玩"
    assert body["price"] == 29000
    assert body["source"] == "manual"
    assert len(body["quote_date"]) == 10


async def test_zero_price_rejected(client: AsyncClient) -> None:
    """回收价必须为正数，0 或负数都要被拒。"""
    game_id = await _create_game(client)
    resp = await client.post(
        f"/api/v1/games/{game_id}/quotes", json={"merchant": "老猎人", "price": 0}
    )
    assert resp.status_code == 422


async def test_quote_on_missing_asset_returns_404(client: AsyncClient) -> None:
    """给不存在的资产录价应 404。"""
    resp = await client.post(
        "/api/v1/games/999/quotes", json={"merchant": "老猎人", "price": 10000}
    )
    assert resp.status_code == 404


async def test_confirm_unchanged_refreshes_without_retyping(client: AsyncClient) -> None:
    """「价格没变」：价格不变，但会新增一条同样价格的记录来刷新时间戳。"""
    game_id = await _create_game(client)
    for merchant, price in (("淘宝", 28500), ("闲鱼", 29000)):
        await client.post(
            f"/api/v1/games/{game_id}/quotes", json={"merchant": merchant, "price": price}
        )

    resp = await client.post(f"/api/v1/games/{game_id}/confirm")
    assert resp.status_code == 200
    assert resp.json()["refreshed"] == 2

    board = (await client.get("/api/v1/board")).json()
    row = board["rows"][0]
    # 价格没变，两个平台的均价仍是 28750（28500 与 29000 的平均）
    assert row["avg_price"] == 28750
    assert row["quotes"]["闲鱼"]["price"] == 29000
    # 因为刚刷新过，时效一定是 fresh
    assert row["quotes"]["闲鱼"]["freshness"] == "fresh"


async def test_confirm_on_asset_without_quotes(client: AsyncClient) -> None:
    """没有任何报价时，「价格没变」应返回 refreshed=0 而不是报错。"""
    game_id = await _create_game(client)
    resp = await client.post(f"/api/v1/games/{game_id}/confirm")
    assert resp.status_code == 200
    assert resp.json()["refreshed"] == 0
