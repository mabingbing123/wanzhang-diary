"""商品链接接口测试。

重点是三件事：能不能绑上、粘错了会不会被拦、删资产会不会留下孤儿链接。
"""

from __future__ import annotations

from httpx import AsyncClient


async def _create(client: AsyncClient, name: str = "塞尔达传说 王国之泪") -> int:
    resp = await client.post("/api/v1/games", json={"name": name, "cost_price": 32800})
    assert resp.status_code == 201
    return int(resp.json()["id"])


async def test_bind_link_detects_platform(client: AsyncClient) -> None:
    """不指定平台时按域名自动识别。"""
    game_id = await _create(client)
    resp = await client.put(
        f"/api/v1/games/{game_id}/links",
        json={"url": "https://item.jd.com/100012043978.html"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["platform"] == "京东"
    assert data["url"].endswith("100012043978.html")

    listed = await client.get(f"/api/v1/games/{game_id}/links")
    assert listed.status_code == 200
    body = listed.json()
    assert body["game_id"] == game_id
    assert [link["platform"] for link in body["links"]] == ["京东"]


async def test_bind_same_platform_overwrites(client: AsyncClient) -> None:
    """同平台再绑一条就是改绑，不该报错也不该出现两条。"""
    game_id = await _create(client)
    first = "https://item.jd.com/100000000001.html"
    second = "https://item.jd.com/100000000002.html"
    await client.put(f"/api/v1/games/{game_id}/links", json={"url": first})
    await client.put(f"/api/v1/games/{game_id}/links", json={"url": second})

    links = (await client.get(f"/api/v1/games/{game_id}/links")).json()["links"]
    assert len(links) == 1
    assert links[0]["url"] == second


async def test_bind_accepts_share_text(client: AsyncClient) -> None:
    """手机分享出来的一整段文案也能直接粘。"""
    game_id = await _create(client)
    resp = await client.put(
        f"/api/v1/games/{game_id}/links",
        json={"url": "【闲鱼】塞尔达 卡带 https://www.goofish.com/item?id=999 点击链接直接打开"},
    )
    assert resp.status_code == 200
    assert resp.json()["platform"] == "闲鱼"
    assert resp.json()["url"] == "https://www.goofish.com/item?id=999"


async def test_search_page_rejected_with_reason(client: AsyncClient) -> None:
    """粘搜索页要 422，且理由写清楚——否则用户以为绑好了。"""
    game_id = await _create(client)
    resp = await client.put(
        f"/api/v1/games/{game_id}/links",
        json={"url": "https://s.taobao.com/search?q=塞尔达传说"},
    )
    assert resp.status_code == 422
    assert "搜索结果页" in resp.json()["detail"]


async def test_unknown_site_rejected(client: AsyncClient) -> None:
    game_id = await _create(client)
    resp = await client.put(
        f"/api/v1/games/{game_id}/links",
        json={"url": "https://www.bilibili.com/video/BV1xx"},
    )
    assert resp.status_code == 422
    assert "认不出平台" in resp.json()["detail"]


async def test_bind_missing_game_returns_404(client: AsyncClient) -> None:
    resp = await client.put(
        "/api/v1/games/9999/links", json={"url": "https://item.jd.com/100012043978.html"}
    )
    assert resp.status_code == 404


async def test_unbind(client: AsyncClient) -> None:
    game_id = await _create(client)
    await client.put(
        f"/api/v1/games/{game_id}/links", json={"url": "https://item.jd.com/100012043978.html"}
    )
    resp = await client.delete(f"/api/v1/games/{game_id}/links/京东")
    assert resp.status_code == 204
    assert (await client.get(f"/api/v1/games/{game_id}/links")).json()["links"] == []


async def test_unbind_missing_returns_404(client: AsyncClient) -> None:
    game_id = await _create(client)
    resp = await client.delete(f"/api/v1/games/{game_id}/links/京东")
    assert resp.status_code == 404


async def test_deleting_game_removes_links(client: AsyncClient) -> None:
    """删资产要把链接一起带走，不然会留下指向不存在资产的孤儿记录。"""
    from sqlalchemy import func, select

    from app.db.session import get_sessionmaker
    from app.models import GameLink

    game_id = await _create(client)
    await client.put(
        f"/api/v1/games/{game_id}/links", json={"url": "https://item.jd.com/100012043978.html"}
    )
    assert (await client.delete(f"/api/v1/games/{game_id}")).status_code == 204

    async with get_sessionmaker()() as session:
        left = await session.scalar(select(func.count()).select_from(GameLink))
    assert left == 0
