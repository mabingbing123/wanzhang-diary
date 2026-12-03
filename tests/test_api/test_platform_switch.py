"""平台开关在接口层的行为。

关平台只关「采集 / 绑定 / 展示」三件事，**不删数据**：
把白名单改回去，历史报价立刻又能看到。
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from app.config import settings


async def _seed(client: AsyncClient) -> int:
    """一件资产，两条报价：淘宝 300 / 京东 310。"""
    game_id = int(
        (
            await client.post(
                "/api/v1/games",
                json={"name": "塞尔达传说 王国之泪", "platform": "NS", "cost_price": 32800},
            )
        ).json()["id"]
    )
    for merchant, price in (("淘宝", 30000), ("京东", 31000)):
        await client.post(
            f"/api/v1/games/{game_id}/quotes", json={"merchant": merchant, "price": price}
        )
    return game_id


async def test_board_only_shows_enabled_platforms(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """只开淘宝时，京东的报价既不成列也不参与最低价/均价。"""
    game_id = await _seed(client)

    monkeypatch.setattr(settings, "enabled_platforms", ["淘宝"])
    board = (await client.get("/api/v1/board")).json()

    assert board["merchants"] == ["淘宝"]
    row = next(row for row in board["rows"] if row["id"] == game_id)
    assert set(row["quotes"]) == {"淘宝"}
    assert row["low_price"] == 30000

    # 数据没丢，只是不展示——白名单加回来京东立刻出现
    monkeypatch.setattr(settings, "enabled_platforms", ["淘宝", "京东"])
    board = (await client.get("/api/v1/board")).json()
    row = next(row for row in board["rows"] if row["id"] == game_id)
    assert set(row["quotes"]) == {"淘宝", "京东"}
    assert board["merchants"] == ["淘宝", "京东"]


async def test_binding_disabled_platform_is_rejected(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """关掉的平台不给绑：绑了也采不到，不如当场说清楚。"""
    game_id = await _seed(client)
    monkeypatch.setattr(settings, "enabled_platforms", ["淘宝"])

    resp = await client.put(
        f"/api/v1/games/{game_id}/links",
        json={"url": "https://item.jd.com/100012043978.html"},
    )
    assert resp.status_code == 422
    assert "关闭" in resp.json()["detail"]

    ok = await client.put(
        f"/api/v1/games/{game_id}/links",
        json={"url": "https://item.taobao.com/item.htm?id=683000000000"},
    )
    assert ok.status_code == 200
    assert ok.json()["platform"] == "淘宝"


async def test_merchant_options_follow_enabled_platforms(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """录价下拉不会冒出已关闭的平台。"""
    monkeypatch.setattr(settings, "enabled_platforms", ["淘宝"])
    resp = await client.get("/api/v1/merchants")
    assert resp.status_code == 200
    assert resp.json() == ["淘宝"]
