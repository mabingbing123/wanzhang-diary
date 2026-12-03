"""资产 CRUD 接口测试。"""

from __future__ import annotations

from httpx import AsyncClient


async def test_create_and_list_asset(client: AsyncClient) -> None:
    """新增后能在列表里查到，默认值也要正确落地。"""
    resp = await client.post(
        "/api/v1/games",
        json={"name": "塞尔达传说 王国之泪", "platform": "NS", "cost_price": 32800},
    )
    assert resp.status_code == 201
    created = resp.json()
    assert created["id"] > 0
    assert created["cost_price"] == 32800
    assert created["category"] == "cartridge"
    assert created["watch"] == 1
    assert created["created_at"]

    listed = await client.get("/api/v1/games")
    assert listed.status_code == 200
    assert [item["name"] for item in listed.json()] == ["塞尔达传说 王国之泪"]


async def test_get_missing_asset_returns_404(client: AsyncClient) -> None:
    """不存在的 id 要返回 404，而不是 500 或空对象。"""
    resp = await client.get("/api/v1/games/999")
    assert resp.status_code == 404
    assert "不存在" in resp.json()["detail"]


async def test_negative_cost_rejected(client: AsyncClient) -> None:
    """成本为负属于非法输入，由 Pydantic 拦住（422）。"""
    resp = await client.post("/api/v1/games", json={"name": "非法", "cost_price": -1})
    assert resp.status_code == 422


async def test_patch_updates_only_given_fields(client: AsyncClient) -> None:
    """局部更新：没传的字段必须保持原值。"""
    created = (
        await client.post("/api/v1/games", json={"name": "马力欧赛车", "cost_price": 39900})
    ).json()

    resp = await client.patch(f"/api/v1/games/{created['id']}", json={"cost_price": 29900})
    assert resp.status_code == 200
    updated = resp.json()
    assert updated["cost_price"] == 29900
    assert updated["name"] == "马力欧赛车"


async def test_delete_removes_asset_and_quotes(client: AsyncClient) -> None:
    """删除资产时，其报价必须一并清掉，不能留孤儿数据。"""
    created = (
        await client.post("/api/v1/games", json={"name": "战神 诸神黄昏", "cost_price": 46800})
    ).json()
    game_id = created["id"]
    await client.post(
        f"/api/v1/games/{game_id}/quotes", json={"merchant": "老猎人", "price": 30000}
    )

    resp = await client.delete(f"/api/v1/games/{game_id}")
    assert resp.status_code == 204

    assert (await client.get("/api/v1/games")).json() == []
    board = (await client.get("/api/v1/board")).json()
    assert board["rows"] == []


async def test_legacy_api_prefix_still_works(client: AsyncClient) -> None:
    """v0.1 的 /api/* 旧路径要保持可用，避免旧脚本失效。"""
    resp = await client.get("/api/merchants")
    assert resp.status_code == 200
    assert "老猎人" in resp.json()


async def test_health(client: AsyncClient) -> None:
    """健康检查供容器与监控探活。"""
    resp = await client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
